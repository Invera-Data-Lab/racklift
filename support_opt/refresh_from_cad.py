"""Pull a rebuilt CAD model (models/...) back into the support_opt viewer + print package.

The reverse of view_compare.confirm_part: the CAD source is newer than the viewer's After mesh.
  1. archive the current viewer meshes, supports, metrics record and print 3MF in archive/<part>/<stamp>_cad_refresh/
  2. After := new CAD model (in print pose); Before := the previous After, so the viewer shows old vs new
  3. fresh Orca support previews + overhang numbers
  4. regenerate tear-off supports + print/<part>.3mf (keeping the old 3MF's bed transform and per-object settings)
Usage:  python support_opt/refresh_from_cad.py R44-FK [--keep-before]
"""
import argparse, datetime as _dt, json, os, re, shutil, sys, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT, HERE]
import numpy as np, trimesh
import view_compare as vc

MESH = os.path.join(HERE, "meshes"); SUP = os.path.join(MESH, "supports")


def _settings_of(p3):
    """(build-item transform, per-object <metadata> lines beyond name/enable_support) of an existing 3MF."""
    if not os.path.isfile(p3):
        return None, []
    with zipfile.ZipFile(p3) as z:
        model = z.read("3D/3dmodel.model").decode()
        cfg = z.read("Metadata/model_settings.config").decode() if "Metadata/model_settings.config" in z.namelist() else ""
    m = re.search(r'<item objectid="\d+" transform="([^"]+)"', model)
    obj = re.search(r"<object id=\"\d+\">(.*?)(?:<part|</object>)", cfg, re.S)
    extra = [l.strip() for l in (obj.group(1).splitlines() if obj else [])
             if "<metadata" in l and 'key="name"' not in l and 'key="enable_support"' not in l]
    return (m.group(1) if m else None), extra


def _restore_settings(p3, transform, extra):
    with zipfile.ZipFile(p3) as z:
        files = {n: z.read(n) for n in z.namelist()}
    model = files["3D/3dmodel.model"].decode()
    if transform:
        model = re.sub(r'(<item objectid="\d+" transform=")[^"]+(")', lambda m: m.group(1) + transform + m.group(2), model)
    cfg = files["Metadata/model_settings.config"].decode()
    if extra:
        cfg = re.sub(r'(<metadata key="enable_support" value="[^"]*"/>\n)',
                     lambda m: m.group(1) + "".join(f"    {l}\n" for l in extra), cfg, count=1)
    files["3D/3dmodel.model"] = model.encode(); files["Metadata/model_settings.config"] = cfg.encode()
    tmp = p3 + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for n, b in files.items():
            z.writestr(n, b)
    os.replace(tmp, p3)


def refresh(part, keep_before=False):
    src = vc._source_path(part)
    after = os.path.join(MESH, "after", part + ".stl"); before = os.path.join(MESH, "before", part + ".stl")
    p3 = os.path.join(vc.PRINT_DIR, part + ".3mf")
    new = trimesh.load(src, force="mesh")
    if not new.is_volume:
        raise RuntimeError(f"{src} is not a closed solid - nothing changed")
    # the viewer keeps parts in print pose; confirm_part stored the CAD->print transform of the last round
    _, R, t, fit = vc._fit_to_source(after, src)
    if not fit["ok"]:
        raise RuntimeError(f"cannot place the new model in the viewer's print pose: {fit}")
    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    adir = os.path.join(vc.ARCHIVE_DIR, part, stamp + "_cad_refresh"); os.makedirs(adir)
    for f in [after, before, p3] + [os.path.join(SUP, n) for n in os.listdir(SUP) if n.startswith(part + "_")]:
        if os.path.isfile(f):
            shutil.copy2(f, os.path.join(adir, os.path.relpath(f, HERE).replace(os.sep, "__")))
    m = vc._load_metrics()
    json.dump(m.get(part, {}), open(os.path.join(adir, "metrics_record.json"), "w"), indent=2)
    if os.path.isfile(os.path.join(MESH, "features", part + ".json")):
        shutil.copy2(os.path.join(MESH, "features", part + ".json"), os.path.join(adir, "features.json"))
    transform, extra = _settings_of(p3)

    if not keep_before:
        shutil.copy2(after, before)                                     # Before = previous model
        for k in ("tree", "normal"):
            a = os.path.join(SUP, f"{part}_after_{k}.stl")
            if os.path.isfile(a):
                shutil.copy2(a, os.path.join(SUP, f"{part}_before_{k}.stl"))
    Rinv = R.T                                                          # CAD -> print pose: p = R^T (c - t)
    vc._write_stl(after, (new.vertices - t) @ Rinv.T, new.faces, f"RL5 {part} from CAD rebuild {stamp}")
    for n in (f"{part}_after_tearoff.stl", f"{part}_after_residual.stl"):   # belonged to the old geometry
        if os.path.isfile(os.path.join(SUP, n)):
            os.remove(os.path.join(SUP, n))
    if os.path.isdir(vc._hist_dir(part)):
        shutil.rmtree(vc._hist_dir(part))

    import sculpt
    rec = m.setdefault(part, {"name": part})
    old_after_orca, old_ov = rec.get("after_orca"), rec.get("after_ov_mm2")
    rec["after_orca"] = vc._reslice_after(part)
    ov = round(sculpt.overhang_mm2(trimesh.load(after, force="mesh")), 1)
    if not keep_before:
        rec["before_orca"], rec["before_ov_mm2"] = old_after_orca, old_ov
    rec["after_ov_mm2"] = ov
    b = rec.get("before_ov_mm2") or 0
    rec["reduction_pct"] = round(100 * (b - ov) / b, 1) if b else 0.0
    rec.update({"orca_stale": False, "cad_refresh": stamp})
    rec.pop("tearoff", None); rec.pop("live", None)
    rec.setdefault("rounds", []).append({"cad_refresh": stamp, "archive": os.path.relpath(adir, ROOT), "overhang_mm2": ov,
                                         "tree_support_g": rec["after_orca"]["tree"]["support_g"]})
    vc._save_metrics(m)

    import tearoff_batch as tb
    mt = os.path.getmtime(p3) if os.path.isfile(p3) else 0
    tear = tb.run(part)
    if not os.path.isfile(p3) or os.path.getmtime(p3) == mt:            # no tear-offs written -> plain print package
        vc.write_print_package(part, R, t, hybrid=False)
    elif not tear.get("converged", True):                               # tear-offs miss spots -> Orca trees fill only those
        vc.write_print_package(part, R, t, hybrid=True)
    _restore_settings(p3, transform, extra)
    tot, sg = tb.slice_3mf_supports_on(os.path.abspath(p3))
    m = vc._load_metrics(); to = m[part].setdefault("tearoff", {})
    to.update({"print_total_g": tot, "orca_adds_when_printing_g": sg,
               "print_mode": "hybrid: tear-offs + Orca tree at missed spots" if not tear.get("converged", True) else "tear-offs only"})
    vc._save_metrics(m)
    tear["print_total_g"], tear["orca_adds_when_printing_g"] = tot, sg
    return {"part": part, "archive": os.path.relpath(adir, ROOT), "overhang_mm2": {"before": rec.get("before_ov_mm2"), "after": ov},
            "orca_tree_g": {"before": (rec.get("before_orca") or {}).get("tree", {}).get("support_g"),
                            "after": rec["after_orca"]["tree"]["support_g"]},
            "volume_cm3": round(new.volume / 1000, 1), "tearoff": tear, "print_3mf": os.path.relpath(p3, ROOT)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("parts", nargs="+"); ap.add_argument("--keep-before", action="store_true")
    a = ap.parse_args()
    for p in a.parts:
        print(json.dumps(refresh(p, a.keep_before), indent=2, default=str), flush=True)
