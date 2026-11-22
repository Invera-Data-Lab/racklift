# DfAM Sculpt Editor + Heatmaps for the Before/After viewer

This kit upgrades `support_opt/view_compare.py`: the 3D editor now **really edits the "after" STL**,
with Blender-style Fill / Remove / Smooth / Protect brushes, undo, and version history. It also adds
DfAM heatmaps: a sharp-corner "temperature" map and an orientation-dependent print / tree-support risk map
with an orientation finder.
Everything stays inside `support_opt/`. Before-STLs and CAD files are never touched.

## What's in the zip

| File | What it is |
|---|---|
| `view_compare.py` | Server (same URL/port as before: http://127.0.0.1:8905/) + apply/undo/history API |
| `viewer.html` | The page (was the HTML string inside `view_compare.py`) |
| `sculpt.py` | The geometry engine (also usable from the command line) |
| `analyze.py` | Heatmap / orientation engine |
| `presets/P04.json` | Regions of P04 that are always restored exactly (bore, ring + notches, plate holes, servo gap, motor slot, screw holes, label). Lines itself up with your P04 after-file automatically. |

## Install

1. **Back up** your current `support_opt/view_compare.py`, then unzip into the repo root
   (the zip contains the `support_opt/` folder).
2. Add the geometry libraries to the pixi environment (versions tested in brackets):

   ```bash
   pixi add trimesh numpy scipy scikit-image shapely networkx
   ```

   ```bash
   pixi add --pypi manifold3d
   ```

   Tested with trimesh 5.2.1, manifold3d 3.5.5, scikit-image 0.26, scipy 1.18, shapely 2.2, numpy 2.5,
   networkx 3.7. The viewer itself still works without them; only "Apply to Model" needs them.
3. Heatmap and edit outputs go to `support_opt/meshes/.analysis/` and `support_opt/meshes/after/.history/`.
   Both are safe to delete.

## Run

```bash
.pixi/envs/default/bin/python support_opt/view_compare.py
```

## Using the editor (right-hand panel)

**Sculpt Brush**: pick a mode, then drag on the green After mesh.

| Mode | Key | Effect |
|---|---|---|
| Fill | 1 | Adds material along the stroke, blended in with curvature |
| Remove | 2 | Carves along the stroke with rounded edges |
| Smooth | 3 | Fills inside corners and rounds outside edges under the brush |
| Protect | 4 | Painted area is restored exactly (use on bores, mating faces, text) |

* `[` / `]` change the radius. Strength scales how far Fill/Remove push and how much Smooth relaxes.
* Drag **off** the mesh, or use the right/middle mouse button, to orbit while the brush is active.
* Strokes show as translucent spheres and appear in the list. Delete one with ×, or press Undo/Clear.
* **"Use part protect preset"** (on by default) always restores the regions in `presets/<part>.json`.

**Shapes and nodes** (existing tools, now applied for real):
* `+ Box` / `+ 45° Wedge` are applied as ADD (union) or CUT (subtract), using your gizmo move/scale/rotate.
* `Connect Nodes` with **4 or more** nodes builds a solid hull you can ADD or CUT. 2–3 nodes still only go into the spec.
* `Move Vertex / Edge` drags are applied too.

**Apply to Model** sends everything to the server. It usually takes 10–60 s, and it:
1. applies the edits in list order (vertex moves first),
2. re-meshes only the region that changed. The rest of the model keeps its exact original triangles,
3. restores protected regions exactly,
4. checks the result is **one watertight solid** after an STL round trip. If it isn't, the model is **not** changed,
5. saves the previous state to `meshes/after/.history/<part>/` (the first apply also stores `000_original.stl`),
6. writes the new `meshes/after/<part>.stl`, updates `metrics.json` (`live` block + `orca_stale` flag), and reloads.

**Undo last apply** steps back one version. **Reset to original** goes back to `000_original.stl`.
**Download STL** saves the current after-mesh.

The overhang number shown after an apply is computed geometrically (>50° from vertical, bed face
excluded, in the orientation the file is stored in). It is not a slice. Re-slice in OrcaSlicer
for support grams and print time. The panel flags those numbers as stale until you do.

## DfAM heatmaps (left panel, section 6)

Heatmaps colour the green **After** mesh. Switch back to **Off** to see the plain part.

### Sharp corners: a "temperature" map of corner radius
Each point is coloured by its effective radius, from blue (smooth, 8 mm or more) to red (razor, 1 mm or less). Flat faces are grey.
* **How it's computed.** Each mesh edge contributes dihedral angle × length (the discrete mean curvature).
  Blurred at the chosen **scale** and divided by the local surface area, this gives the curvature, and 1/curvature is the radius.
  A cylinder of radius R reads R exactly. A perfectly sharp edge reads about 1.6 × scale, which is "as sharp as this scale can see".
* **Inside corners (stress)** shows only concave corners. These are stress risers, and the place where a fillet adds strength.
  **Outside edges** shows only convex edges, which matter for looks, handling and first-layer curl.
* **Hot-spot list:** 👁 flies the camera there. **Smooth** drops a Smooth-brush stroke along that corner
  (r 3 mm inside, 2 mm outside). Press **Apply to Model** to make it real.

### Print / tree risk, for any orientation
* Faces are coloured by overhang angle against your limit (default 50°, same as the metrics):
  grey = fine, yellow = close to the limit, orange→red = needs support from the bed,
  **magenta = the support would land on the part itself**, blue = bed contact.
* **Touching buildplate only** (your Orca setting): magenta areas get **no support at all** in that mode.
  Expect sagging there unless you fix the geometry or allow supports on the model.
* **Trunk preview:** lines show where tree trunks would stand (orange = from the bed, pink = from the part).
  Magenta dots are **islands**: lowest points that start printing in mid-air.
* **Est. tree support (g):** the drop-column volume under each supported area, calibrated against your
  OrcaSlicer results. The built-in default was fitted to P04's two slices. Click
  **recalibrate from Orca results** to fit on every part that has a slice in `metrics.json`.
  It is an estimate for comparing orientations and edits, not a replacement for slicing.
* **Rotate preview** (X±90, Y±90, Flip) shows any orientation without changing the file.
  **Find best orientations** scores about 650 candidates: every large flat face as the bed, plus a sphere sweep.
  It re-checks the best ones with the full landing analysis and lists support g, overhang, on-part %, islands and height.
  Click a row to preview it. **Apply this orientation** re-orients the after-STL (undo works, and the protect preset rotates with it).
* Editing tools pause while you preview a non-current orientation, so strokes always land where you see them.

## Command line

```bash
python support_opt/sculpt.py in.stl ops.json out.stl --preset support_opt/presets/P04.json
```

`ops.json` uses the same format the viewer sends (see the docstring at the top of `sculpt.py`).

## Fixes to the existing editor

1. **Edits never reached the model.** Box, wedge, hull and vertex moves only produced a clipboard spec. They now apply for real (with history).
2. **A missing support-preview STL hung part loading forever.** The part now loads anyway and shows a notice.
3. **Fast part switching could show the wrong part.** Stale loads are now discarded. The scene is also no longer blanked while loading.
4. **Edge overlay froze the browser on dense meshes.** It is skipped above 200k triangles.
5. **Vertex welding tolerance was 0.01 mm.** On fine meshes that merged different vertices and tore the mesh when dragged. It is now 0.001 mm.
6. **Path check in the server.** `startswith(MESH_DIR)` also allowed sibling folders such as `meshes_x/`. It now uses a proper real-path containment check.
7. **Clipboard copy failed silently on some browsers.** A fallback is added.
8. **ADD shapes that only touched the surface** (nodes snapped onto a face) could end up as a separate loose body. They now overlap 0.08 mm so they fuse.
9. **Brush/orbit conflict.** Painting on the mesh no longer rotates the camera.

## Limits

* Re-meshed regions are accurate to about ±0.05–0.1 mm (grid 0.08–0.25 mm, chosen from the brush radius).
  Protect anything that must stay exact.
* Very large strokes are capped at ~36 M voxels. The grid gets coarser instead of running out of memory.
* "Smooth" works on the shape. It is not a mesh-relaxation of triangles, so it will not shrink flat faces.
* Heatmaps use the after-mesh split into faces of 2 mm or less for display, so colour boundaries are about 2 mm soft.
* The support model is vertical-drop based. Real tree supports branch and lean, so treat the grams as relative.
  Re-slice to confirm.
