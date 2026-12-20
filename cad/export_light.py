"""Light (low-poly) models of every viewer mesh, for the raylib sim and the dashboard's Light mode.

    pixi run light-models                 # all viewer mesh folders
    pixi run python cad/export_light.py --ratio 0.05

Reads the full-detail STLs the builders write to sim/build/<folder>/ and writes, for each part,
sim/build/light/<folder>/<part>.glb (binary glTF, same millimetre frame as the STL, so it drops into the same
place in any scene) plus sim/build/light/manifest.json (per part: full / light triangle counts and bounds).

Each part aims for RATIO of its triangles (at least MIN_TRIS, at most MAX_TRIS) by quadric decimation
(fast-simplification); detailed parts stop near 25-35 % where more cutting would visibly distort them.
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
# the folders the robot view (sim/view_robot.py) loads; add a folder here when a view starts using it
FOLDERS = ("meshes_t_slot_option1", "meshes_forklift_robot_full")
RATIO, MIN_TRIS, MAX_TRIS, PASSES = 0.08, 200, 4000, 4
SHARP_DEG = 30.0      # edges sharper than this get split normals (hard edge)


def lighten(mesh: trimesh.Trimesh, ratio: float) -> trimesh.Trimesh:
    """Quadric decimation in passes: one pass stalls once its error limit is reached (detailed parts stop near
    a third of their triangles), so repeat until the target is met or a pass gains under 2 %."""
    target = int(min(MAX_TRIS, max(MIN_TRIS, len(mesh.faces) * ratio)))
    light = mesh
    for _ in range(PASSES):
        if len(light.faces) <= target:
            break
        nxt = light.simplify_quadric_decimation(face_count=target)
        if not len(nxt.faces) or len(nxt.faces) >= 0.98 * len(light.faces):
            break
        light = nxt
    return light


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ratio", type=float, default=RATIO, help=f"fraction of triangles kept (default {RATIO})")
    a = ap.parse_args()
    manifest, total_full, total_light = {}, 0, 0
    for folder in FOLDERS:
        src = os.path.join(BUILD, folder)
        if not os.path.isdir(src):
            print(f"skip {folder}: run its builder first (see pixi task list)", file=sys.stderr)
            continue
        dst = os.path.join(LIGHT, folder)
        os.makedirs(dst, exist_ok=True)
        for fn in sorted(os.listdir(src)):
            if not fn.lower().endswith(".stl"):
                continue
            mesh = trimesh.load(os.path.join(src, fn), force="mesh")
            light = lighten(mesh, a.ratio)
            name = fn[:-4]
            # split vertices on edges sharper than SHARP_DEG: boxes stay crisp, cylinders stay smooth (normals in the GLB)
            shaded = trimesh.graph.smooth_shade(light, angle=np.radians(SHARP_DEG))
            if len(shaded.vertices) > 65535:     # raylib stores mesh indices as 16-bit
                print(f"WARNING {folder}/{name}: {len(shaded.vertices)} vertices > 65535, raylib will draw it wrong: "
                      "lower RATIO / MAX_TRIS or split the part", file=sys.stderr)
            shaded.export(os.path.join(dst, name + ".glb"))
            manifest[f"{folder}/{name}"] = {
                "full_tris": int(len(mesh.faces)), "light_tris": int(len(light.faces)),
                "bounds_mm": np.round(mesh.bounds, 2).tolist(),
            }
            total_full += len(mesh.faces)
            total_light += len(light.faces)
    with open(os.path.join(LIGHT, "manifest.json"), "w") as f:
        json.dump({"ratio": a.ratio, "min_tris": MIN_TRIS, "max_tris": MAX_TRIS, "parts": manifest}, f, indent=1)
    pct = 100.0 * total_light / max(total_full, 1)
    print(f"{len(manifest)} parts: {total_full:,} -> {total_light:,} triangles ({pct:.1f} %) -> {LIGHT}")


if __name__ == "__main__":
    main()
