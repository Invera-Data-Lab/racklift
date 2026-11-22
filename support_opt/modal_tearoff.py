"""Run the tear-off batch on Modal (one container per part, all in parallel).

    modal run support_opt/modal_tearoff.py                      # all parts in scratch batch list / metrics
    modal run support_opt/modal_tearoff.py --parts "P01 P02"    # some parts
    modal run support_opt/modal_tearoff.py --check              # Orca smoke test only (Linux vs Mac grams)

Local side (stdlib only): bundles code + meshes -> Modal volume, maps tearoff_batch.run over parts,
writes the returned files (tear-off / residual STL, print 3MF, feature registry) back here and merges
each part's metrics entry into support_opt/meshes/metrics.json.
"""
import base64, glob, io, json, os, sys, tarfile

import modal

ORCA_URL = ("https://github.com/SoftFever/OrcaSlicer/releases/download/v2.5.1/"
            "OrcaSlicer_Linux_AppImage_Ubuntu2404_V2.5.1.AppImage")

image = (
    modal.Image.from_registry("ubuntu:24.04", add_python="3.11")
    .apt_install("wget", "file", "libgtk-3-0t64", "libwebkit2gtk-4.1-0", "libgl1", "libegl1", "libglu1-mesa",
                 "libosmesa6", "libgstreamer1.0-0", "libgstreamer-plugins-base1.0-0", "libsecret-1-0",
                 "libsoup-3.0-0", "libfuse2t64", "locales", "xvfb", "libxkbcommon0", "libdbus-1-3")
    .run_commands(f"wget -q -O /opt/orca.AppImage {ORCA_URL}", "chmod +x /opt/orca.AppImage",
                  "cd /opt && ./orca.AppImage --appimage-extract >/dev/null && mv squashfs-root orca",
                  "rm /opt/orca.AppImage")
    .pip_install("numpy==2.4.6", "scipy==1.17.1", "trimesh==5.2.1", "manifold3d", "shapely==2.2.0",
                 "scikit-image==0.26.0", "build123d==0.13.0", "rtree", "networkx", "lxml", "fast-simplification")
    .env({"ORCA_BIN": "/opt/orca/AppRun", "LC_ALL": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen"})
)

app = modal.App("racklift5-tearoff", image=image)
vol = modal.Volume.from_name("racklift5-tearoff", create_if_missing=True)
REPO = "/work/racklift5"


def _unpack():
    import shutil
    if os.path.isdir(REPO):
        shutil.rmtree(REPO)
    os.makedirs(REPO)
    with tarfile.open("/vol/bundle.tgz") as tf:
        tf.extractall(REPO)


@app.function(volumes={"/vol": vol}, cpu=8, memory=32768, timeout=3 * 3600, retries=0)
def run_part(part: str) -> dict:
    import subprocess, traceback
    _unpack()
    os.chdir(REPO)
    sys.path[:0] = [REPO, os.path.join(REPO, "support_opt")]
    out = {"part": part, "files": {}}
    try:
        import tearoff_batch as tb, view_compare as vc
        mm = vc._load_metrics(); rec = mm.setdefault(part, {})
        if rec.get("orca_stale"):                                        # model changed: fresh Orca baseline first
            rec["after_orca"] = vc._reslice_after(part); rec["orca_stale"] = False; vc._save_metrics(mm)
        out["result"] = tb.run(part)
    except Exception as e:
        out["result"] = {"part": part, "error": repr(e), "trace": traceback.format_exc()[-2000:]}
    sup = os.path.join("support_opt", "meshes", "supports")
    for rel in [os.path.join(sup, f"{part}_after_tearoff.stl"), os.path.join(sup, f"{part}_after_residual.stl"),
                os.path.join(sup, f"{part}_after_tree.stl"), os.path.join(sup, f"{part}_after_normal.stl"),
                os.path.join("support_opt", "print", f"{part}.3mf"),
                os.path.join("support_opt", "meshes", "features", f"{part}.json")]:
        if os.path.isfile(rel):
            out["files"][rel] = open(rel, "rb").read()
        else:
            out["files"][rel] = None                                   # absent -> delete locally
    m = json.load(open("support_opt/meshes/metrics.json"))
    out["metrics"] = m.get(part)
    return out


@app.function(volumes={"/vol": vol}, cpu=2, memory=8192, timeout=1800)
def check() -> dict:
    """Slice one part with Linux Orca (supports off + tree on) to compare against the Mac numbers."""
    import subprocess
    _unpack(); os.chdir(REPO); sys.path[:0] = [REPO, os.path.join(REPO, "support_opt")]
    v = subprocess.run(["/opt/orca/AppRun", "--help"], capture_output=True, text=True)
    import tearoff_batch as tb, optimize_parts as op, tempfile
    res = {"help_head": (v.stdout or v.stderr)[:200]}
    for p in ("P02", "P07B"):
        stl = os.path.abspath(f"support_opt/meshes/after/{p}.stl")
        res[p] = {"plain_g": tb.slice_plain(stl),
                  "tree": op._orca_slice(stl, "tree(auto)", tempfile.mktemp(suffix=".stl"), tempfile.mkdtemp())}
    return res


@app.function(volumes={"/vol": vol}, cpu=4, memory=16384, timeout=2 * 3600)
def exec_script(code: str, outputs: list) -> dict:
    """Run a python script inside the repo bundle (cwd = repo root) and return the named output files."""
    import io, contextlib, traceback
    _unpack(); os.chdir(REPO); sys.path[:0] = [REPO, os.path.join(REPO, "support_opt")]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            exec(compile(code, "modal_script", "exec"), {"__name__": "__main__"})
        err = None
    except Exception:
        err = traceback.format_exc()[-3000:]
    files = {r: (open(r, "rb").read() if os.path.isfile(r) else None) for r in outputs}
    return {"stdout": buf.getvalue()[-20000:], "error": err, "files": files}


def _bundle(path):
    import ast
    src = open("support_opt/optimize_parts.py").read()
    parts = []
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "ALL_PARTS":
            parts = ast.literal_eval(n.value)
    files = glob.glob("support_opt/*.py") + glob.glob("cad/*.py") + glob.glob("generator/*.py")
    files += glob.glob("support_opt/meshes/after/*.stl") + glob.glob("support_opt/meshes/before/*.stl")
    files += glob.glob("support_opt/meshes/supports/*_after_tree.stl") + glob.glob("support_opt/meshes/supports/*_after_tearoff.stl")
    files += glob.glob("support_opt/meshes/features/**/*", recursive=True) + ["support_opt/meshes/metrics.json"]
    files += [p[3] for p in parts if os.path.isfile(p[3])]
    with tarfile.open(path, "w:gz") as tf:
        for f in files:
            if os.path.isfile(f):
                tf.add(f)


@app.local_entrypoint()
def main(parts: str = "", check_only: bool = False, script: str = "", outputs: str = ""):
    os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    tmp = os.path.join(os.environ.get("TMPDIR", "/tmp"), "racklift5_bundle.tgz")
    _bundle(tmp)
    with vol.batch_upload(force=True) as b:
        b.put_file(tmp, "/bundle.tgz")
    os.remove(tmp)
    print("bundle uploaded")
    if script:
        res = exec_script.remote(open(script).read(), [o for o in outputs.split(",") if o])
        print(res["stdout"])
        if res["error"]:
            print("SCRIPT ERROR:\n" + res["error"])
        for rel, data in res["files"].items():
            if data is None:
                print("missing output", rel); continue
            os.makedirs(os.path.dirname(rel) or ".", exist_ok=True)
            with open(rel + ".tmp", "wb") as f:
                f.write(data)
            os.replace(rel + ".tmp", rel)
            print("wrote", rel)
        return
    if check_only:
        print(json.dumps(check.remote(), indent=1))
        return
    plist = parts.split() if parts else sorted(json.load(open("support_opt/meshes/metrics.json")).keys())
    print("parts:", " ".join(plist))
    for out in run_part.map(plist, return_exceptions=True, order_outputs=False):
        if isinstance(out, Exception):
            print(json.dumps({"error": repr(out)})); continue
        part = out["part"]
        for rel, data in out["files"].items():
            if data is None:
                if os.path.isfile(rel) and rel.endswith(("_after_tearoff.stl", "_after_residual.stl")):  # never delete Orca baselines
                    os.remove(rel)
                continue
            os.makedirs(os.path.dirname(rel), exist_ok=True)
            with open(rel + ".tmp", "wb") as f:
                f.write(data)
            os.replace(rel + ".tmp", rel)
        if out.get("metrics") is not None:
            mp = "support_opt/meshes/metrics.json"
            m = json.load(open(mp)); m[part] = out["metrics"]
            json.dump(m, open(mp + ".tmp", "w"), indent=2); os.replace(mp + ".tmp", mp)
        r = dict(out["result"]); r.pop("trace", None) if "error" not in r else None
        print(json.dumps(r), flush=True)
