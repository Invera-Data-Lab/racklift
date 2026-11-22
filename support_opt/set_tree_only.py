"""Switch parts to "Orca tree support only": no custom tear-off supports in the viewer or the print 3MF.

Per part:
  - archive print/<part>.3mf, <part>_after_tearoff.stl / _after_residual.stl and the feature registry
    in archive/<part>/<stamp>_tree_only/
  - print/<part>.3mf: drop the tear-off object and any support paint, keep the part mesh, its bed transform and
    per-object settings; switch Orca support ON as tree(auto)
  - metrics tearoff = rejected ("user decision") -> the viewer's Tear-off view shows Orca's tree instead
  - slice the 3MF with Orca to report the real tree-support grams
Usage:  python support_opt/set_tree_only.py P04 P06 ...
"""
import datetime as _dt, json, os, re, shutil, sys, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT, HERE]
import view_compare as vc

SUP = os.path.join(HERE, "meshes", "supports")
TREE = {"enable_support": "1", "support_type": "tree(auto)", "support_on_build_plate_only": "1"}
REASON = "user decision: print with Orca tree support only (no custom tear-offs)"


def _tree_only_3mf(p3, part):
    with zipfile.ZipFile(p3) as z:
        files = {n: z.read(n) for n in z.namelist()}
    model = files["3D/3dmodel.model"].decode()
    objs = re.findall(r'<object id="(\d+)" name="([^"]*)" type="model">', model)
    tear_ids = [i for i, n in objs if "tear-off" in n.lower()]
    comp_ids = re.findall(r'<object id="(\d+)" name="[^"]*" type="model"><components>', model)
    item = re.search(r'<item objectid="(\d+)"([^>]*)/>', model)
    part_id = item.group(1)
    if tear_ids or comp_ids:
        part_id = next(i for i, n in objs if i not in tear_ids and i not in comp_ids)
        for i in tear_ids + comp_ids:
            model = re.sub(r'<object id="%s" .*?</object>\n?' % i, "", model, flags=re.S)
        model = model.replace(item.group(0), f'<item objectid="{part_id}"{item.group(2)}/>')
    model = re.sub(r' paint_supports="[^"]*"', "", model)
    model = re.sub(r'; includes tear-off supports \(print only\)', "", model)
    cfg = files.get("Metadata/model_settings.config", b"").decode()
    keep = []
    o = re.search(r"<object id=\"\d+\">(.*?)(?:<part|</object>)", cfg, re.S)
    for l in (o.group(1).splitlines() if o else []):
        k = re.search(r'key="([^"]+)"', l)
        if k and k.group(1) not in TREE and k.group(1) != "name":
            keep.append(l.strip())
    keep += [f'<metadata key="{k}" value="{v}"/>' for k, v in TREE.items()]
    files["Metadata/model_settings.config"] = ('<?xml version="1.0" encoding="UTF-8"?>\n<config>\n'
        f'  <object id="{part_id}">\n    <metadata key="name" value="{part}"/>\n'
        + "".join(f"    {l}\n" for l in keep) + "  </object>\n</config>\n").encode()
    files["3D/3dmodel.model"] = model.encode()
    tmp = p3 + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for n, b in files.items():
            z.writestr(n, b)
    os.replace(tmp, p3)
    return len(tear_ids)


def set_tree_only(part):
    import tearoff_batch as tb
    p3 = os.path.join(vc.PRINT_DIR, part + ".3mf")
    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    adir = os.path.join(vc.ARCHIVE_DIR, part, stamp + "_tree_only"); os.makedirs(adir, exist_ok=True)
    if os.path.isfile(p3):
        shutil.copy2(p3, os.path.join(adir, part + "_previous_print.3mf"))
    for n in (f"{part}_after_tearoff.stl", f"{part}_after_residual.stl"):
        if os.path.isfile(os.path.join(SUP, n)):
            shutil.move(os.path.join(SUP, n), os.path.join(adir, n))
    reg = vc._features(part)
    json.dump(reg, open(os.path.join(adir, "features.json"), "w"), indent=2)
    reg["removable"] = [e for e in reg.get("removable", []) if "tear" not in e["title"].lower()]
    vc._save_features(part, reg)
    m = vc._load_metrics(); rec = m.setdefault(part, {"name": part})
    json.dump(rec.get("tearoff"), open(os.path.join(adir, "tearoff_record.json"), "w"), indent=2)
    removed = _tree_only_3mf(p3, part) if os.path.isfile(p3) else None
    tot, sg = tb.slice_3mf_supports_on(os.path.abspath(p3)) if os.path.isfile(p3) else (None, None)
    orca = (rec.get("after_orca") or {}).get("tree", {}).get("support_g")
    rec["tearoff"] = {"rejected": REASON, "orca_tree_g": orca, "tear_g": None, "rounds": [], "print_3mf": True,
                      "print_mode": "Orca tree support only", "print_total_g": tot, "orca_adds_when_printing_g": sg,
                      "archive": os.path.relpath(adir, ROOT)}
    m = vc._load_metrics(); m[part]["tearoff"] = rec["tearoff"]; vc._save_metrics(m)
    return {"part": part, "tear_objects_removed": removed, "print_total_g": tot, "orca_tree_g": sg,
            "archive": os.path.relpath(adir, ROOT)}


if __name__ == "__main__":
    for p in sys.argv[1:]:
        print(json.dumps(set_tree_only(p)), flush=True)
