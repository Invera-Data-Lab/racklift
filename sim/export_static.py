"""Static copy of the dashboard (for GitHub Pages): every page, its data and every 3D model as plain files.

What it is: `pixi run dashboard-static` (python sim/export_static.py [--base /racklift] [--out sim/build/static_site]).
It starts the dashboard's own request handler (sim/view_dashboard.py) on a free local port, fetches every page, API
answer, shared JS module, mesh / GLB / drawing / PCB file the pages ask for, and writes them under --out:
  * a page `/pcb/` -> pcb/index.html, an API answer `/api/pcb` -> api/pcb (JSON, no extension), a file keeps its path;
  * root-relative links ("/api/...", "/stage/...", "/web/...", ...) in HTML / JS / JSON get the --base prefix, because a
    GitHub Pages project site lives under /<repo>/;
  * absolute paths of this machine (the repo root) are cut out of the JSON, so nothing local is published;
  * /api/fingerprint answers a fixed value (the live dashboard polls it to reload on a rebuild; the copy never changes).
Publish the --out folder as the site root (it holds a .nojekyll). Rebuild the models first (`pixi run build-all`,
`pixi run light-models`, the PCB tasks) so the copy shows the current design.
"""
import argparse
import http.server
import json
import os
import re
import shutil
import sys
import threading
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import view_dashboard as D  # noqa: E402

PAGES = ["/", "/print-parts/", "/buy-list/", "/circuit/", "/pcb/", "/datasheets/", "/diagnostics/"]
APIS = ["/api/stages", "/api/print-parts", "/api/buy-list", "/api/circuit", "/api/pcb", "/api/datasheets", "/api/diag"]
# top-level routes a page may name root-relatively: they all move under --base
ROUTES = r"(?:api/|stage/|pcb-files/|web/|print-stl/|buy-stl/|docs-drawing/|docs-dxf/|print-parts|buy-list|circuit|pcb|datasheets|diagnostics)"
ASSET = re.compile(r"""["'`](/(?:stage|pcb-files|web|print-stl|buy-stl|docs-drawing|docs-dxf)/[^"'`\s${}]+)""")
# the facility view's mount is the whole build folder: only these sub-folders are models it loads
BUILD_SUBDIRS = ("rig", "light", "full")
MESH_EXT = (".stl", ".glb", ".json")


def serve():
    manifest = D.collect_stage_manifest()
    parts, by_rel, svg, dxf = D.collect_print_parts()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), D.make_handler(manifest, parts, by_rel, svg, dxf))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def mesh_urls():
    """every model file under each viewer's mounts, as the URL the viewer asks for"""
    out = []
    for s in D.STAGES:
        for mount, folder in s["mounts"].items():
            subdirs = BUILD_SUBDIRS if os.path.realpath(folder) == os.path.realpath(D.BUILD_DIR) else ("",)
            for sub in subdirs:
                base = os.path.join(folder, sub)
                for dp, _dn, fn in os.walk(base):
                    for f in fn:
                        if f.lower().endswith(MESH_EXT):
                            rel = os.path.relpath(os.path.join(dp, f), folder).replace(os.sep, "/")
                            out.append(f"/stage/{s['id']}{mount}{urllib.parse.quote(rel)}")
            out.append(f"/stage/{s['id']}/")
    return out


def local_path(out, url):
    path = urllib.parse.unquote(urllib.parse.urlparse(url).path)
    if path.endswith("/"):
        path += "index.html"
    return os.path.join(out, path.lstrip("/"))


def rewrite(text, base):
    text = text.replace(ROOT + os.sep, "").replace(ROOT, ".")               # no local absolute paths
    if base:
        text = re.sub(r"""(["'`(=])/""" + ROUTES, lambda m: m.group(1) + base + m.group(0)[1:], text)
        text = re.sub(r"""(href=|location\.href\s*=\s*)(["'])/\2""", lambda m: f"{m.group(1)}{m.group(2)}{base}/{m.group(2)}", text)
    return text


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", default="/racklift", help="URL path the site is served under ('' for a domain root)")
    ap.add_argument("--out", default=os.path.join(ROOT, "sim", "build", "static_site"))
    a = ap.parse_args()
    base = a.base.rstrip("/")
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    srv, host = serve()
    todo = PAGES + APIS + [f"/web/{f}" for f in sorted(os.listdir(os.path.join(HERE, "web"))) if f.endswith(".js")]
    todo += mesh_urls()
    done, missing, total = set(), [], 0
    while todo:
        url = todo.pop(0)
        key = urllib.parse.urlparse(url).path
        if key in done:
            continue
        done.add(key)
        try:
            with urllib.request.urlopen(host + urllib.parse.quote(key, safe="/%")) as r:
                body, ctype = r.read(), r.headers.get("Content-Type", "")
        except Exception as e:  # noqa: BLE001 - a link to nothing is reported, not fatal
            missing.append(f"{key} ({e})")
            continue
        text_like = ctype.startswith(("text/", "application/json", "image/svg")) or key.endswith((".js", ".html"))
        if text_like:
            text = body.decode("utf-8", errors="replace")
            todo += [m for m in ASSET.findall(text)                         # files only (not a folder prefix)
                     if not m.endswith("/") and "<" not in m and urllib.parse.urlparse(m).path not in done]
            if key == "/api/datasheets":                                     # the PDFs belong to their makers: quotes + links only
                text = D.read_datasheets(local=False).decode("utf-8")
            if key.startswith("/api/pcb"):                                   # the PCB page builds its file links
                for b in json.loads(text).get("boards", []):
                    todo += [f"/pcb-files/{b['name']}/{f}" for f in b.get("files", {}).values()]
                    bdir = os.path.join(ROOT, "sim", "build", "pcb", b["name"])
                    if os.path.isdir(bdir):                                  # 2D layer SVGs & map JSONs built dynamically in JS
                        for fn in os.listdir(bdir):
                            if fn.endswith(".svg") or fn in ("current.json", "thermal.json", "thermal_estimator.json"):
                                todo.append(f"/pcb-files/{b['name']}/{fn}")
            body = rewrite(text, base).encode("utf-8")
        elif key.endswith(".kicad_pcb"):                                     # 3D model paths of this machine
            body = body.decode("utf-8").replace(ROOT + os.sep, "").encode("utf-8")
        dst = local_path(a.out, key)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as f:
            f.write(body)
        total += len(body)
    os.makedirs(os.path.join(a.out, "api"), exist_ok=True)
    with open(os.path.join(a.out, "api", "fingerprint"), "w") as f:
        json.dump({"fp": "static"}, f)
    open(os.path.join(a.out, ".nojekyll"), "w").close()
    srv.shutdown()
    big = [(os.path.getsize(os.path.join(dp, f)), os.path.join(dp, f)) for dp, _, fn in os.walk(a.out) for f in fn]
    big = [x for x in big if x[0] > 95e6]
    print(f"static site: {len(done) - len(missing)} files, {total / 1e6:.0f} MB -> {a.out} (base '{base or '/'}')")
    for m in missing:
        print("  missing:", m)
    for size, p in big:
        print(f"  TOO BIG for GitHub ({size / 1e6:.0f} MB): {p}")


if __name__ == "__main__":
    main()
