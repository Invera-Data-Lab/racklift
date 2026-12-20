"""GLB copies of every viewer mesh for the raylib sim and the dashboard: 100 % full detail + a faithful light version.

    pixi run light-models                 # all viewer mesh folders
    pixi run python cad/export_light.py --max-error 0.01

Reads the full-detail STLs the builders write to sim/build/<folder>/ and writes, for each part (same millimetre frame
as the STL, so it drops into the same place in any scene):
  sim/build/full/<folder>/<part>.glb    every triangle of the CAD export (the sim's default)
  sim/build/light/<folder>/<part>.glb   simplified only as far as the shape survives (dashboard Light mode, sim --light)
  sim/build/light/manifest.json         per part: full / light triangle counts, volume error, bounds

Light: quadric decimation (fast-simplification) towards RATIO of the triangles, then a check against the full part:
if the volume changed by more than MAX_ERROR (default 2 %) or the bounds moved by more than MAX_BOUNDS_MM, it keeps
twice as many triangles and tries again, up to the full mesh. So a light part always looks like the real one; parts
that cannot lose triangles without breaking (screws, thin covers) simply stay full.

raylib stores mesh indices as 16-bit, so every GLB is split into chunks of at most MAX_VERTS vertices (one glTF
primitive each). Shading is flat (one normal per face), the same as the web view, so small details stay sharp.
Light models are for showing and simulating motion, never for printing or collision checks: use the full STEP/STL.
"""

import argparse
import json
import os
import sys

import numpy as np
import trimesh

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
BUILD = os.path.join(ROOT, "sim", "build")
LIGHT = os.path.join(BUILD, "light")
FULL = os.path.join(BUILD, "full")
# the folders the robot view (sim/view_robot.py) loads; add a folder here when a view starts using it
FOLDERS = ("meshes_t_slot_option1", "meshes_forklift_robot_full")
RATIO, MIN_TRIS = 0.15, 200
MAX_ERROR, MAX_BOUNDS_MM = 0.02, 0.3
MAX_VERTS = 60000


def volume(m: trimesh.Trimesh) -> float:
    return abs(m.volume) if m.is_volume else m.convex_hull.volume


def faithful(light: trimesh.Trimesh, full: trimesh.Trimesh, max_error: float) -> bool:
    if len(light.faces) == 0:
        return False
    vol_ok = abs(volume(light) - volume(full)) <= max_error * max(volume(full), 1e-9)
    bounds_ok = np.abs(light.bounds - full.bounds).max() <= MAX_BOUNDS_MM
    return bool(vol_ok and bounds_ok)


def lighten(full: trimesh.Trimesh, ratio: float, max_error: float) -> trimesh.Trimesh:
    n = len(full.faces)
    target = max(MIN_TRIS, int(n * ratio))
    while target < n:
        light = full.simplify_quadric_decimation(face_count=target)
        if faithful(light, full, max_error):
            return light
        target *= 2
    return full


def chunks(mesh: trimesh.Trimesh) -> trimesh.Scene:
    """flat shading (every face its own normal, like the web view's STL loader: chamfers, holes and engraved IDs stay
    visible), then split into pieces raylib can index with 16 bits"""
    shaded = mesh.copy()
    shaded.unmerge_vertices()
    shaded.vertex_normals = np.repeat(shaded.face_normals, 3, axis=0)   # one normal per face, stored per corner
    scene = trimesh.Scene()
    if len(shaded.vertices) <= MAX_VERTS:
        scene.add_geometry(shaded)
        return scene
    per = MAX_VERTS // 3                                  # worst case: 3 unique vertices per face
    for i in range(0, len(shaded.faces), per):
        scene.add_geometry(shaded.submesh([np.arange(i, min(i + per, len(shaded.faces)))], append=True))
    return scene


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ratio", type=float, default=RATIO, help=f"first try at the fraction of triangles kept (default {RATIO})")
    ap.add_argument("--max-error", type=float, default=MAX_ERROR, help=f"allowed volume change of a light part (default {MAX_ERROR})")
    a = ap.parse_args()
    manifest, total_full, total_light, kept_full = {}, 0, 0, 0
    for folder in FOLDERS:
        src = os.path.join(BUILD, folder)
        if not os.path.isdir(src):
            print(f"skip {folder}: run its builder first (see pixi task list)", file=sys.stderr)
            continue
        for out in (LIGHT, FULL):
            os.makedirs(os.path.join(out, folder), exist_ok=True)
        for fn in sorted(os.listdir(src)):
            if not fn.lower().endswith(".stl"):
                continue
            name = fn[:-4]
            full = trimesh.load(os.path.join(src, fn), force="mesh")
            light = lighten(full, a.ratio, a.max_error)
            # include_normals: trimesh leaves normals out of a GLB unless asked, and without them raylib cannot shade
            chunks(full).export(os.path.join(FULL, folder, name + ".glb"), include_normals=True)
            chunks(light).export(os.path.join(LIGHT, folder, name + ".glb"), include_normals=True)
            manifest[f"{folder}/{name}"] = {
                "full_tris": int(len(full.faces)), "light_tris": int(len(light.faces)),
                "volume_error": round(abs(volume(light) - volume(full)) / max(volume(full), 1e-9), 4),
                "bounds_mm": np.round(full.bounds, 2).tolist(),
            }
            total_full += len(full.faces)
            total_light += len(light.faces)
            kept_full += light is full
    with open(os.path.join(LIGHT, "manifest.json"), "w") as f:
        json.dump({"ratio": a.ratio, "max_error": a.max_error, "parts": manifest}, f, indent=1)
    pct = 100.0 * total_light / max(total_full, 1)
    print(f"{len(manifest)} parts: full {total_full:,} triangles -> {FULL}")
    print(f"light {total_light:,} triangles ({pct:.1f} %), {kept_full} parts kept whole (would break) -> {LIGHT}")


if __name__ == "__main__":
    main()
