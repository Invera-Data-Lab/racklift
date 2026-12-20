# RackLift 5

![RackLift5 - stage 15: full robot with the embedded forklift, in the dashboard](docs/renders/stage15_full_robot_forklift.png)

A climbing rack-and-pinion robot for a slotted-angle shelf rack, with a built-in two-stage forklift. Two swivel legs
(H1 / H2 pods) climb a vertical 2020 rail on in-slot printed gear racks, turn 90 degrees on crossing turntables to
drive along the horizontal rails, and carry a load-cell tray and the CNC4759-A forklift (Objects Compartment: stage-1
carriage, stage-2 fork tines, 1:2 rack-and-pinion, T8 lead screw, NEMA17) that reaches +240 mm into a shelf.
The current design is **stage 15** in the dashboard; every earlier version is kept as a stage on the same timeline.

> ## Start here: the dashboard
>
> **The dashboard is the official documentation.** Stage 15 is the current design and its *Print & Build Parts* page is
> the official parts list. If this README or any other file disagrees with it, the dashboard is right.
>
> ```bash
> pixi run python sim/view_dashboard.py          # -> http://127.0.0.1:8860/   (Windows / macOS / Linux)
> .pixi/envs/default/bin/python sim/view_dashboard.py    # macOS / Linux without `pixi run`
> ```
>
> Run it with `python` in front: `pixi run sim/view_dashboard.py` fails with "Permission denied" because the file is not executable.
>
> * **15 stages on one timeline**, in order: v1 SCARA concept, v2, the original v3, the motor / servo / OpenBuilds kits,
>   the swivel-pod prototypes, the Option 1 swivel leg + crossing, the dual legs on 2-bay rails, the body + picker, the
>   full robot, the forklift Objects Compartment, and **stage 15: full robot + embedded forklift** (89 STLs). Each stage
>   lists what it reuses. Filter by Legacy / Reusable / Prototypes / Full System.
> * **Stage 15 controls:** *Auto Full Loop*, *0 deg Home*, *90 deg Travel*, *Fork +240*, *Shelf 1-4* (0 / +173 / +346 / +519 mm);
>   sliders for bay travel (0-358 mm), climb / leg Z-lift (0-535 mm), leg swivel (0-90 deg), forklift tines (0-240 mm) and
>   animation speed; an exploded view (0 / 50 / 100 %); per-layer *Show / Solid / Ghost / Hide*; *Reset View*, *Zoom Forklift*, *Zoom Legs*.
>   Verified collision-free at Home, at +240 mm fork reach (+10 mm leg Z-lift), through the -45 / -90 deg swivels and on the Bay 0 to Bay 1 rail traverse.
> * **`Print & Build Parts (2D/3D)`** (or `/print-parts/`): 61 components (printed PETG parts, CNC / lathe parts and shop-cut
>   metal), grouped as Rails & Racks, Forklift, Body, Pod, Hoods and Metal; copy the STL path, see the fabrication badge and
>   toggle between the 3D model and the ISO A3 2D blueprint (`.svg` / `.dxf`).
> * **It refreshes itself:** the page checks the model files every few seconds and reloads when one changes
>   (plain file-time polling, the same on macOS, Windows and Linux).
> * The live MuJoCo sim: `pixi run -e sim sim` (on macOS it runs under `mjpython`, which the task does for you).
>   **Legacy:** it shows the older compact Squid v3 design, not the current robot.
> * The single studios (`sim/view_*.py`) still work on their own, but the dashboard shows them all.

## Repository layout

| Path | What it is |
|---|---|
| `generator/` | Parametric source of the v2 / v3 design (Python + numpy): `params.py`, `params_v3.py`, `assembly_*.py`, clearance checks. |
| `cad/` | Exact CAD (build123d / OpenCascade): the `build_*.py` scripts that make every part of every stage, `export_brep.py`, `export_drawings.py` (ISO A3 `.svg` + `.dxf`). Stage 15 is `build_forklift_robot_full.py` + `build_objects_compartment.py` + `build_option1_full.py`. |
| `models/components/<group>/` | The current STL / STEP of every part, one folder per group (`t_slot_option1`, `option1_body`, `objects_compartment`, `forklift_robot_full`, ...). The dashboard and the slicer files are built from these. |
| `models/assembly/`, `models/print/`, `models/design/`, `models/v3/` | Earlier assembly poses, print-oriented STLs, design-frame STEP for FEA, and the v3 component set. |
| `sim/` | The dashboard (`view_dashboard.py`), the per-stage 3D viewers (`view_*.py`) and the legacy MuJoCo model + tasks of the old v3 design (`run_v3.py`, `model_v3.py`). |
| `support_opt/` | Print optimization: before / after viewer, sculpt editor, tear-off support generator, OrcaSlicer checks, print 3MFs. See [Printing](#printing-with-orcaslicer-and-tear-off-supports). |
| `docs/` | BOMs (`SHOPPING_LIST.md`, `OBJECTS_COMPARTMENT_FORKLIFT_BOM.md`), 61 dimensioned 2D blueprints (`docs/drawings/`), design notes (`docs/design/`), the stage 15 image. |
| `archive/` | v1 and the original v2 mesh STLs, kept for reference. |

## Setup (Windows, macOS, Linux)

The project uses **[pixi](https://pixi.sh)**: one lock file (`pixi.lock`) pins Python, the CAD kernel
(build123d / OCP), the mesher (gmsh) and the FEM solver (CalculiX `ccx`) for `win-64`, `osx-arm64`
(Apple Silicon), `osx-64` (Intel Mac) and `linux-64`. No system Python is needed.

### 1. Install the tools (once per machine)

| | Windows (PowerShell) | macOS / Linux (Terminal) |
|---|---|---|
| Git + Git LFS | `winget install Git.Git GitHub.GitLFS` | `brew install git git-lfs` |
| pixi | `winget install prefix-dev.pixi` (or `scoop install pixi`) | `curl -fsSL https://pixi.sh/install.sh \| sh` |

Then once: `git lfs install`. Open a **new** terminal afterwards so the PATH is refreshed.

### 2. Clone and install the environment
```
git clone https://github.com/sasada-cam/racklift5.git
cd racklift5
pixi install                 # default env: CAD export + FEM toolchain (~0.5 GB)
pixi run check-tools         # smoke test: prints build123d / gmsh versions and runs ccx
```
Optional environments (only if you need them – they are large):
```
pixi install -e viz          # + pyvista for 3-D result plots (~1 GB, VTK)
pixi install -e freecad      # + headless FreeCAD 1.0 (~1.5 GB)
```

### 3. Everyday commands
```
pixi task list                              # everything available
pixi run python sim/view_dashboard.py       # all stages + 3D STL paths + 2D blueprints (http://127.0.0.1:8860/)
pixi run python cad/export_drawings.py      # regenerate 58 ISO A3 2D SVG + DXF blueprints -> docs/drawings/
pixi run export                             # all parts + 3 assembly poses -> models/   (~1 min)
pixi run export-parts                       # only the printable parts
pixi run test                               # validity + volume check vs archive/v2_original_stl
pixi run -e freecad verify                  # open all STEP files in FreeCAD, write assembly .FCStd
pixi run gen-stl                            # original mesh pipeline -> generator/out/ (git-ignored)
pixi run gen-clearance                      # original 67-pose collision check
```
Workflow: edit `generator/params.py` → `pixi run export` → `pixi run test` → commit.

Without pixi (CAD export only, no CalculiX solver): `pip install .` (or `pip install ".[fem]"` to add gmsh/meshio) with Python 3.11–3.14. Dependencies are declared in `pyproject.toml`.

## Printing with OrcaSlicer and tear-off supports

Goal: print every part with **no slicer tree supports**. Where a part needs support, a removable *tear-off* structure is
generated and printed with it; it peels off by hand. Printer: Ender 6, 0.4 mm nozzle, 0.2 mm layers, PETG, OrcaSlicer 2.5.1.

**How a tear-off is built** (`support_opt/tear_vox.py`): the part is sliced into 0.2 mm layers and every layer is checked the
way the slicer does (overhang over 30 degrees). Each unsupported spot gets a support that

* ends **0.2 mm under the part** (one empty layer; 0.3-0.5 mm where it stands on the part) and is held only by thin pins, so it snaps off there;
* keeps **0.8 mm away from vertical faces**, so it cannot weld to a wall;
* is a peelable zig-zag of single 0.4 mm walls with a flat lattice deck under the overhang; corners and vertices are always covered, with no inset;
* leans on a side wall at **45 degrees** where that is shorter than a column from the bed (a 10 mm ledge gets a 10 mm brace, not a 45 mm wall);
* is at least **1 mm tall** (something to grip) and is split into pieces no bigger than about 24 mm; closed rings are cut open so every arc can bend off;
* is skipped where a short span (under 5 mm, anchored on both sides) simply bridges.

OrcaSlicer is then run with its own tree support on top of the part + tear-off; every spot it still wants is added to the
tear-off and the loop repeats (up to 6 rounds). Spots that stay open are listed below.

**Print one part**
1. In OrcaSlicer choose the Ender 6, PETG and the 0.2 mm profile (the 3MF carries no print settings, only "supports off").
2. Open `support_opt/print/<part>.3mf`. The part comes in already in its print pose, with the tear-off as a second mesh of the same object; do not split or move it.
3. Keep supports **off** and keep the layer height at **0.2 mm** (no variable layer height): the gaps are counted in layers.
4. After printing, grab a piece by its outer wall and peel it off. If PETG welds too hard, the gap can be widened in `tear_vox.py`.
5. Parts with open spots (table below): switch Orca's tree support on (build plate only, 30 degrees) on top of the tear-off. Parts marked *Orca tree support* have no 3MF; load `support_opt/meshes/after/<part>.stl` and use tree support.

**Status** (27 of 35 parts have a tear-off; open spots = places a slicer tree would still add support):

| ID | Part | Print pose | Support plan | Orca tree (g) | Tear-off (g) | Open spots |
|---|---|---|---|---|---|---|
| FX-BKT | Fixed Crossing Bracket | Optimal (0°) | none needed | 0 | - | - |
| P01 | Swivel Carriage Pod + 40T Gear | Optimal (0°) | tear-off (peel off) | 24.52 | 13.08 | 17 |
| P02 | Motor Can Cap (+Y) | Optimal (0°) | tear-off (peel off) | 8.02 | 0.43 | 7 |
| P03 | Pinion Cover (-Y) | Tilted +Y->Down (90°) | tear-off (peel off) | 2.01 | 0.99 | 0 |
| P04 | Fixed Body Mount (Servo Cage) | Flipped 180° (original geometry) | tear-off (peel off) | 10.29 | 2.32 | 5 |
| P05 | 20T Swivel Servo Gear | Optimal (0°) | none needed | 0 | - | - |
| P06 | 14T Climb Pinion Gear | Tilted -Y->Down (90°) | none needed (short bridges) | 0.09 | - | - |
| P07 | Column Anti-Crush Plug (End) | Tilted +Y->Down (90°) | none needed | 0 | - | - |
| P07B | Mid-Column Anti-Crush Plug | Optimal (0°) | tear-off (peel off) | 5.13 | 0.09 | 0 |
| P08 | Crossing 49E Hall Sensor Bracket | Tilted -X->Down (90°) | tear-off (peel off) | 0.53 | 0.21 | 35 |
| P09 | Swivel End-Stop Sensor Bridge | Optimal (0°) | tear-off (peel off) | 0.09 | 0.05 | 0 |
| P10-LO | Lower Leg Protective Hood | Optimal (0°) | Orca tree support | 51.47 | - | - |
| P10-UP | Upper Leg Protective Hood | Optimal (0°) | Orca tree support | 77.56 | - | - |
| R40 | Body Column Collar | Optimal (0°) | tear-off (peel off) | 6.9 | 0.27 | 0 |
| R41 | Tray Boom (Load Cell Arm) | Optimal (0°) | tear-off (peel off) | 6.79 | 0.4 | 0 |
| R42 | Battery / Electronics Pod | Optimal (0°) | tear-off (peel off) | 6.78 | 0.36 | 0 |
| R43 | Battery Pod Lid | Flipped 180° | none needed | 0 | - | - |
| R44-FK | Printed Tray Base (Forklift) | Optimal (0°) | tear-off (peel off) | 24.56 | 11.95 | 0 |
| R45 | Live Wishbone (TAL220 -> Tray) | Flipped 180° | tear-off (peel off) | 0.1 | 0.06 | 0 |
| R46A | Forklift Main Deck | Optimal (0°) | tear-off (peel off) | 68.71 | 43.46 | 10 |
| R46B | Forklift Rear Motor & KP08 Cradle | Optimal (0°) | tear-off (peel off) | 6.25 | 4.16 | 13 |
| R47 | Fixed Guide Rail + Rack (L) | Optimal (0°) | tear-off (peel off) | 0.59 | 0.12 | 3 |
| R48 | Fixed Guide Rail + Rack (R) | Optimal (0°) | tear-off (peel off) | 0.64 | 0.15 | 1 |
| R50 | Stage-1 MGN H-Carriage | Flat (largest face down, 14 mm tall) | tear-off (peel off) | 9.93 | 5.48 | 19 |
| R51 | Stage-2 Fork Tine (L) | Optimal (0°) | tear-off (peel off) | 0.94 | 1.02 | 0 |
| R52 | Stage-2 Fork Tine (R) | Optimal (0°) | tear-off (peel off) | 0.94 | 0.99 | 0 |
| R53 | Under-Tray Rear Tie Plate | Optimal (0°) | tear-off (peel off) | 0.44 | 0.16 | 0 |
| R54 | 16T Spur Pinion (L) | Optimal (0°) | none needed | 0 | - | - |
| R55 | 16T Spur Pinion (R) | Optimal (0°) | none needed | 0 | - | - |
| R56 | Top Motor Enclosure Lid | Optimal (0°) | tear-off (peel off) | 3.35 | 1.57 | 0 |
| R57 | 55° MGN Hold-Down Rail | Flipped 180° | none needed (short bridges) | 0.04 | - | - |
| R58 | Center Overhead Shroud + L-Apron | Flipped 180° | tear-off (peel off) | 0.4 | 0.03 | 0 |
| RET | Pinion Shaft Retainer Collar | Optimal (0°) | tear-off (peel off) | 0.1 | ~0 | 0 |
| XP-RCK | Crossing Movable Rack Segment | Optimal (0°) | tear-off (peel off) | 0.61 | 0.27 | 0 |
| XP-ROT | Crossing Turntable Rotor Disc | Optimal (0°) | tear-off (peel off) | 0.16 | 0.1 | 0 |

P06 and R57: the current generator finds nothing worth supporting (only short bridges); their older 3MFs still hold a tiny tear-off (about 0.01 g), which is harmless.

Parts with open spots: P01 (17), P02 (7), P04 (5), P08 (35), R46A (10), R46B (13), R47 (3), R48 (1), R50 (19). P10-LO / P10-UP print with Orca tree support (large hoods; P10-LO's tear-offs
came out heavier than Orca's trees). Weights are slicer estimates for 25 % infill, 3 walls.

**Tools** (all in `support_opt/`)
```bash
.pixi/envs/default/bin/python support_opt/view_compare.py     # http://127.0.0.1:8905  before / after, supports, markers, Confirm
pixi run python support_opt/optimize_parts.py --only R44-FK   # rebuild one optimized part (needs OrcaSlicer, see ORCA_BIN)
modal run support_opt/modal_tearoff.py --parts "P01 P04"      # tear-off batch on Modal, one container per part
modal run support_opt/modal_tearoff.py --script support_opt/fill_candidates.py --outputs support_opt/meshes/features/fill_results.tgz
```
* The viewer shows the part before and after, with the Orca tree support, the normal support or the tear-off. **Confirm** writes the
  updated part back into `models/` (in its own coordinate frame), archives the old one in `support_opt/archive/<part>/` and starts a new round.
* **Possible fills** (tear-off tab): braces that could become real material are drawn on the part, **blue** where the gusset does not
  collide with any other part or hardware in the assembly, **red** where it does. Nothing is applied automatically.
* The slicer path is `ORCA_BIN` (default `/Applications/OrcaSlicer.app/Contents/MacOS/OrcaSlicer`). Heavy runs are meant for Modal:
  the generator needs several GB of RAM on large parts.


## Opening the models
* **Interactive 3D Swivel Studio (Option 1 pod + crossing):** run `python3 sim/view_t_slot_option1.py` and open `http://127.0.0.1:8840/` (Ctrl+C to stop).
* **FreeCAD 1.0** – open `models/assembly/*.FCStd` or any `.step` (File → Open).
* **Fusion 360** – Upload / Open the `.step` files; every body comes in as a separate component.
* **Slicer** – `support_opt/print/<part>.3mf` (print pose + tear-offs, see [Printing](#printing-with-orcaslicer-and-tear-off-supports)).

## Printed part IDs (swivel pod)

Every printed pod part has its ID and print batch engraved 0.6 mm deep (3 layers at 0.2 mm) on a visible flat face, e.g.
`P02-B01`. Set the batch in `cad/build_t_slot_option1.py: BATCH` before each print run.

| ID | Part | Where the mark is | Colour in the viewer |
|---|---|---|---|
| P01 | Carriage pod: deck, bearing tower + 4 gear posts, front wall, arm + post, front half of the motor-can clamp | arm post, side facing the swivel axis | medium blue `#2E8EE6` |
| P02 | Motor cap (back half: walls, lid, back half of the can clamp) - pulls off +Y | back face | navy `#1B4A99` |
| P03 | Pinion cover (`623ZZ` outboard bearing housing) - pulls off -Y | front plate, above the bearing boss | sky blue `#8FD0FF` |
| P04 | Body mount (fixed: servo cage, M8 cap, top-bearing boss) | servo cage side wall | green `#33B873` |
| P05 | 20T swivel servo gear | underside, between the horn screws (ID only) | amber `#F59E0B` |
| P06 | 14T climb pinion | outer face, outside the retainer (ID only) | orange `#EB7A24` |
| P11 | 40T swivel gear (split off P01): print flat, no supports, 5 mm brim; 4 x H20 M3 x 10 PT into P01's posts | top face, between two screws (`P11-B01`) | amber `#D97706` |
| P07 | Column anti-crush plug (top & bottom inside `40 × 25 × 2 mm` hollow alu column) | front face (`P07-B01`) | amber `#F29429` |
| P08 | Crossing `49E` differential Hall bracket (gusseted `MT0134` corner pocket + dual-fang head, `opt1_crossing_sensor_bracket.stl`) | - | cyan `#06B6D4` |
| P09 | Top swivel `A3144` dual-sensor bridge (`P04` underside) + `P01` hub magnet lug | - | cyan `#06B6D4` |

### Alignment Sensors (Non-Contact Hall + NdFeB Magnets)
Modelled in [`cad/build_option1_dual_legs.py`](cad/build_option1_dual_legs.py) and inspectable in `python3 sim/view_option1_dual_legs.py` (toggle **Ghost Legs** + **Hall Sensors + Magnets**):

1. **Crossing turntable center alignment (`2 × 49E` differential pair per hub + `Ø5 × 1.2 mm` crossing magnets):**
   * The **two "fangs"** (`ic_a`, `ic_b`) at the tip of **`P08`** (`(-46.0, +42.0)` and `(-38.0, +42.0)`, **`Z_pod = -28.3..-26.8`**, spaced **`8.0 mm` center-to-center**) are two `49E` analog ratiometric linear Hall ICs hovering **`~1.0 mm`** in front of `Ø5 × 1.2 mm` NdFeB magnets (`H40`, Red) glued (same pole out) onto every `M12` fixed crossing bracket at **`(-42.0, +42.0)`** (vertical arrival) and **`(-42.0, -42.0)`** (horizontal arrival).
   * **Differential centering (`V_A − V_B = 0`):** As the pod approaches, `ic_a` leads so `V_A > V_B`; past center, `V_B > V_A`; when straddling the magnet symmetrically (`4 mm` either side), **`V_A − V_B = 0.00 V`** while **`(V_A + V_B)` exceeds threshold** (confirming magnet presence, not empty rail). Common-mode drift from hot/cold temperature and small V-wheel play cancels out to **`~0.1–0.2 mm`** repeatability without optical dust/glare issues.
   * **Mounting (`P08` monoblock pocket):** A gusseted U-pocket (`10.4 × 19 mm` bridge shoulder + diagonal spine rib) slips snugly over the exposed `(-X, +Y)` corner of `MT0134` against `P01`'s deck walls (`0.13–0.15 mm` fit clearance) and clamps straight through `MT0134`'s existing `6.5 × 3.0 mm` outer slot via **`1 × H17` (`M3 × 12`)** from the top and **`1 × H22` (`M3` hex nut)** in a side-entry captive bottom pocket (`(-27.85, +21.60)`).

2. **Swivel end-stop confirmation (`2 × A3144` digital Hall switches per hub + `Ø3 × 1.8 mm` hub magnet):**
   * Mounted on the **`P09`** bridge under `P04`'s top plate at **`(-11.0, +11.0)` (`0°` vertical)** and **`(-11.0, -11.0)` (`+90°` horizontal)** (`Z_pod = 75.0..78.4`), **`3.35 mm`** clear of the `M4` steel hex nuts (`H25`), **`> 2 mm`** outside `P04`'s `r = 11` center boss, and clear of the servo cage during the full `0°..90°` sweep.
   * Reads `1 × Ø3 × 1.8 mm` NdFeB target magnet (`H27`) carried on `P01`'s top arm rim lug at **`(-11.0, +11.0, Z_pod = 71.7..73.5)`** (`1.5 mm` air gap).

P01 prints deck-down with tear-off supports (under the arm hub, the gear web and the can clamp's lower edge); see [Printing](#printing-with-orcaslicer-and-tear-off-supports). The stepped `Ø9.6 × 3.1 mm` shaft retainer collar is too small to mark.

## Printed part IDs (Option 1 body: `cad/build_option1_body.py`)

| ID | Part | Colour |
|---|---|---|
| R40 | Body column collar (11 mm access holes over the lower pod's column bolts at z 152) | `#1F7A4D` green |
| R41 | Tray boom | `#4CAF50` green |
| R42 | Battery / controller box | `#66BB6A` green |
| R43 | Battery box lid | `#388E3C` green |
| R44 | Printed tray (180 x 175) | `#7FD8A6` green |
| R45 | Live wishbone (load cell -> tray) | `#2E6B47` green |

Picker: 212 mm stroke. The basket rides centred between the fingers on the tray (y -210..-80, 1 mm each side), is put
on the shelf at y 2..132 and picked with the tip finger 1 mm behind it; `build_option1_body.py` checks this ("reach").

## Printed part IDs (Forklift Objects Compartment: `cad/build_objects_compartment.py`, batch `B01`)

All 10 printed STLs in `models/components/objects_compartment/` carry 0.6 mm engraved ID + batch (`BATCH = "B01"`, `R49`/`R54`/`R55` are `id_only`) and distinct non-adjacent colours matching Stage 14 (`sim/view_objects_compartment.py`) and Stage 15 (`sim/view_forklift_robot_full.py`). Dimensioned ISO A3 2D blueprints (`.svg` + `.dxf`) for `R44-FK`, `R46..R55`, `R40..R45`, `P01..P10`, crossings, and lathe/shop-cut metal stock (`M01..M04`, `M-T8`, `M-ROD`, `M-COL`) live in `docs/drawings/` and inside the dashboard's **`🖨️ Print & Build Parts (2D/3D)`** view:

| ID | Mark | Part | Colour |
|---|---|---|---|
| R46 | `R46-B01` | Drop-On Sloped Skid-Wing Deck, Rear Wall & KP08/`17HS4401` Cradle | `#26A69A` teal green |
| R47 | `R47-B01` | Fixed Base Guide Rail + Bridged `MOD=1.0` Rack - Left | `#00897B` cyan-teal |
| R48 | `R48-B01` | Fixed Base Guide Rail + Bridged `MOD=1.0` Rack - Right | `#1B5E20` forest green |
| R49 | `R49` | Front `688ZZ` Bearing Arch Saddle | `#80CBC4` mint teal |
| R50 | `R50-B01` | Stage-1 Bridged H-Carriage (copper T8 nut plate + vertical `F683ZZ` pinion bosses) | `#43A047` leaf green |
| R51 | `R51-B01` | Stage-2 Tapered Fork Tine + Inboard `MOD=1.0` Rack - Left (+240 mm reach) | `#F97316` safety orange |
| R52 | `R52-B01` | Stage-2 Tapered Fork Tine + Inboard `MOD=1.0` Rack - Right (+240 mm reach) | `#EA580C` burnt orange |
| R53 | `R53-B01` | Removable Under-Tray Rear Cantilever Tie Plate (`Y = -288..-218`) | `#2E7D32` deep emerald |
| R54 | `R54` | Horizontal `1:2` `16T MOD=1.0` Spur Pinion - Left (`F683ZZ` hub) | `#EAB308` golden amber |
| R55 | `R55` | Horizontal `1:2` `16T MOD=1.0` Spur Pinion - Right (`F683ZZ` hub) | `#CA8A04` deep gold |

## Printed part IDs (v3 rack, robot body, cart, docks, covers)

Every printed part outside the swivel pod has an ID from `generator/part_ids_v3.py`, engraved 0.6 mm deep with the
batch (`ID-B01`, or the ID alone where the text does not fit) by `pixi run export-components`. The engraver
picks the largest flat face where the text + 1 mm margin fits, the cut stays inside the part and nothing of the part
covers it. The mark actually used per part is in `models/v3/components/BOM_v3.csv` (column "engraved mark"). Set the
batch in `generator/part_ids_v3.py: BATCH`. A part that comes in several lengths gets one ID per length, longest
first: the in-slot racks X10, X11, ... (they slide into the slot in that order) and the transfer rack segments C10, C11.

**Unmarked** (no flat face fits even the 2 mm ID): R22 GT2 8T pulley, R10 / R11 belt anchors, R28 / R29 stage-2
pulleys, and the 10 x 10 x 2.5 mm pinion shaft retainer. Keep them in a labelled bag per batch. The colours are used by the v3 model, the MuJoCo sim and the viewers.

| ID | Part | Colour |
|---|---|---|
| R01 | printed lift carriage | `#33B873` green (robot) |
| R02 | printed turn-drive mast | `#1F7A4D` green (robot) |
| R03 | printed front post (rod + cross-shaft bearings) | `#7FD8A6` green (robot) |
| R04 | printed arm post | `#4CAF50` green (robot) |
| R05 | printed arm post (rear, idler axle) | `#2E6B47` green (robot) |
| R06 | printed basket stop | `#A5D6A7` green (robot) |
| R07 | printed flip finger (front) | `#66BB6A` green (robot) |
| R08 | printed flip finger (rear) | `#388E3C` green (robot) |
| R09 | printed stage-1 belt clamp (middle bar) | `#81C784` green (robot) |
| R10 | belt anchor (inner bar) | `#1B5E20` green (robot) |
| R11 | belt anchor (outer bar) | `#C8E6C9` green (robot) |
| R12 | finger shaft bearing (inner bar) | `#43A047` green (robot) |
| R13 | lock solenoid bracket (docking bolt) | `#00897B` green (robot) |
| R14 | lock solenoid bracket (release plunger) | `#26A69A` green (robot) |
| R20 | GT2 25T pulley (servo 1) | `#F59E0B` amber/orange (gears, pulleys, racks) |
| R21 | GT2 33T pulley (stage-1 drive) | `#EB7A24` amber/orange (gears, pulleys, racks) |
| R22 | GT2 8T pulley (step-up, cross shaft) | `#D97706` amber/orange (gears, pulleys, racks) |
| R23 | GT2 idler (stage-1 belt) | `#FBBF24` amber/orange (gears, pulleys, racks) |
| R24 | GT2 pulley (right rod) | `#C2410C` amber/orange (gears, pulleys, racks) |
| R25 | GT2 pulley (servo 2) | `#FDBA74` amber/orange (gears, pulleys, racks) |
| R26 | finger drive gear (left rod) | `#B45309` amber/orange (gears, pulleys, racks) |
| R27 | finger drive gear (servo 2) | `#FCD34D` amber/orange (gears, pulleys, racks) |
| R28 | stage-2 pulley (extend) | `#EA580C` amber/orange (gears, pulleys, racks) |
| R29 | stage-2 pulley (retract) | `#FB923C` amber/orange (gears, pulleys, racks) |
| R30 | turn drive pinion 16T (robot) | `#92400E` amber/orange (gears, pulleys, racks) |
| X01 | printed rail bridge | `#06B6D4` teal (rails, crossings) |
| X02 | cart lock socket (printed, funnel lead-in, on the lower rail-end arm) | `#0E7490` teal (rails, crossings) |
| X10 .. (one per length) | printed in-slot rack | `#FDE68A` amber/orange (gears, pulleys, racks) |
| X30 | printed in-slot rack (turntable) | `#F97316` amber/orange (gears, pulleys, racks) |
| X31 | printed in-slot rack (cart) | `#FFB74D` amber/orange (gears, pulleys, racks) |
| C01 | cart docking bar (printed, with the bolt socket) | `#EC4899` pink (cart) |
| C10 .. (one per length) | printed transfer rack segment (module 1.5) | `#E65100` amber/orange (gears, pulleys, racks) |
| D01 | jack: motor bracket (printed) | `#8B5CF6` purple (docks, jacks) |
| D02 | jack: screw bearing block (printed) | `#5B21B6` purple (docks, jacks) |
| D03 | jack: lead nut block (printed) | `#C4B5FD` purple (docks, jacks) |
| D04 | jack: slider shoe (printed) | `#7C3AED` purple (docks, jacks) |
| D05 | jack: bottom pivot lug | `#A78BFA` purple (docks, jacks) |
| D06 | jack: top pivot lug | `#4C1D95` purple (docks, jacks) |
| D07 | jack: shaft coupling + index flag | `#DDD6FE` purple (docks, jacks) |
| K01 | cover: front drive (servo 1 + belt) | `#E5E7EB` light grey (covers) |
| K02 | cover: jack motor | `#CBD5E1` light grey (covers) |
| K03 | cover: turn-drive cap | `#F8FAFC` light grey (covers) |

## Fasteners (v3 swivel pod + crossing pivot) - what to buy in Sri Lanka

All metric (ISO / DIN), modelled in the CAD (`cad/build_t_slot_option1.py: FASTENERS`, `generator/params_v3.py: TT_STACK`).
Plain zinc-plated 8.8 steel is fine everywhere; A2 stainless costs more but does not rust. Screws, nuts and washers:
Pettah fastener / hardware shops (or any town hardware shop) by the piece or by the 100; 608ZZ and V-slot T-nuts from
electronics / 3D-printer shops (e.g. tronic.lk). Take one part to the shop to match the thread if unsure.

| Fastener | Per swivel pod (x2) | Per crossing (x every crossing) | Where |
|---|---|---|---|
| 608ZZ bearing 8 x 22 x 7 (608-2RS = sealed, for dust) | 2 | 2 | pod: one in the tower + one in the top arm (55 mm apart); crossing: preloaded pair |
| 623ZZ bearing 3 x 10 x 4 (`H24`) | 1 | - | pod: pinion outboard straddle support seated in `P03` front boss |
| M8 x 45 hex bolt, DIN 933 (fully threaded), 8.8 | - | 1 | crossing: through the preloaded pair |
| 8 mm steel rod, bright mild / silver steel (NOT a hardened linear rod), cut 69 mm, both ends drilled + tapped M4 x 10 (lathe shop) | 1 | - | pod: common swivel axle through both 608ZZ |
| M4 x 10 socket cap DIN 912 + washer (bottom: DIN 9021 12 mm, top: DIN 125) | 2 | - | pod: axle end screws (bottom pushes the bearing stack up to the cap; top locks the rod, flush in the top plate) |
| M8 nyloc nut, DIN 985 | - | 1 | crossing preload (do not use a plain nut + spring washer) |
| M8 flat washer, DIN 125 | - | 1 | under the nyloc |
| M8 disc spring, DIN 6796 (Belleville) - may need ordering online; fallback: tighten the nyloc to "no play, still free" | - | 1 | crossing preload |
| Steel spacer tube 12 x 8.2 (cut + faced) | 12 + 4.5 (trim to fit) + 1.5 mm | 2.5 + 7.95 + 2 mm | between the inner races (the 7.95 one is 0.05 mm under the housing shoulder) |
| M5 x 12 button head, ISO 7380 + M5 nyloc DIN 985 | 4 + 4 | - | carriage pod deck -> MT0134 plate |
| M5 x 10 button head, ISO 7380 + M5 V-slot T-nut (drop-in) | - | 2 + 2 | rotor disc -> rail piece |
| M5 x 25 socket cap DIN 912 + 10 x 5.2 x 20 sleeve + washer + T-nut | - | 1 | stop pin |
| M4 x 35 socket cap DIN 912 + M4 DIN 125 steel washer + M4 EPDM rubber washer (9 x 1.2) + M4 DIN 934 hex nut | 4 + 4 + 4 + 4 | 4 (socket cap M4 x 12) | pod: front through `40 x 25 x 2 mm` hollow column + `P07` anti-crush plug -> captive `P04` nut slots; crossing: housing -> tapped bracket |
| M3 x 6 button head, ISO 7380 | 4 | - | 4632-370 gearbox -> pod wall (low head: clears the pinion by 1.25 mm) |
| M3 x 12 socket cap, DIN 912 | 6 | - | 20T gear -> aluminium horn (4) + `623ZZ` pinion outboard bearing -> motor shaft (1) + `P08` corner pocket -> `MT0134` slot (1) |
| M3 x 14 pan head thread-forming ("PT" / self-tapping for plastic) | 4 | - | servo ears -> printed body mount (or M3 machine screw + heat-set insert) |
| M3 x 12 pan head thread-forming ("PT" / self-tapping for plastic) | 5 | - | motor cap -> carriage pod (4) + pinion cover -> arm post (1) |
| M3 x 10 pan head thread-forming ("PT" / self-tapping for plastic) | 6 | - | pinion cover -> `+X` ear (2) + P11 40T gear -> P01 posts (4) |
| M3 x 10 socket cap, DIN 912 + M3 DIN 934 hex nut | 3 + 4 (nut) | - | motor-can clamp flanges (`P01` <-> `P02`, 3+3; use M3 x 12 if substituting 4 mm DIN 985 nyloc) + `P08` captive bottom nut pocket (1 nut) |
| M3 x 8 spline screw | 1 (comes with the servo) | - | horn -> servo spline |

Head types in one line: **socket cap** (DIN 912) where there is room for a hex key, **button head** (ISO 7380) where
a head must stay low (1.65 mm for M3, 2.75 mm for M5), **hex bolt** (DIN 933) for the M8 pivots (a spanner on the
nyloc, the head held by its pocket), **thread-forming** screws straight into PETG, **nyloc** wherever something turns.

## Notes on the exact CAD
* Bought parts (motors, servos, rails, V-wheels, angle iron, baskets) are simplified envelopes.
* A `cyl()` with `seg <= 8` stays a polygon (e.g. the hex nut trap in T06); all other round features are exact.
* All 27 parts are single valid solids; volumes match the original STLs within ~0.5 % (gears 1.7–3 % lower
  because the mesh version double-counted overlapping shells).
* 60T hand gear: the original polyline dipped ~0.8 mm below the root circle; the exact outline starts the
  involute at the root circle (slightly stronger, no functional change).

## Print settings
PETG, Ender 6, 0.4 mm nozzle, 0.2 mm layers (do not change: the tear-off gaps are counted in layers). Structural parts: 4 walls, 40 % gyroid (v2 release notes);
pinions and racks 100 % infill at 0.12 mm layers. The tear-off checks were run with 3 walls, 25 % infill, 0.15 mm elephant-foot compensation and an auto brim.
Motors: climb = JGY-370 1:200 (~22 rpm) with Hall encoder; hand = JGY-370 1:600 (~10 rpm).

## Roadmap
- [x] Exact B-rep export of all parts and assembly poses
- [x] FreeCAD FEM (CalculiX) studies for the load-bearing parts – `simulation/`
- [x] Stage 15: full robot + embedded forklift in the dashboard, collision-checked
- [x] Print optimization + tear-off supports (27 of 35 parts, `support_opt/`)
- [ ] Close the open tear-off spots (P01 (17), P02 (7), P04 (5), P08 (35), R46A (10), R46B (13), R47 (3), R48 (1), R50 (19))
- [ ] Decide which collision-free fill gussets become real material (P04, R44-FK have the most)
- [ ] Fusion 360 cross-check

## Earlier designs (v2 / v3), kept for reference

<details>
<summary>v3: compact Squid layout notes (picker, transfer cart, docks, covers, limits)</summary>

```
        ||  vertical rail (one per bay)              top view:
   [H1]=++=============  upper horizontal rail      ======+=================  rails
    |   ||   [tray]                                   [bat]|col| +------------+
 [bat]=col=                                                      | || basket || |  || = telescopic arms
   [H2]=++=============  lower horizontal rail                   +------------+
```
* **Rails:**
  * Travel: one hub rides each of the **two horizontal rails** (z 70 and 330, 260 mm apart).
  * Climbing: both hubs climb the **single vertical rail**.
  * Every rail crossing has a small turntable piece. A hub **swivels 90 deg** together with its piece, one hub at a time,
    while the other stays locked.
  * The piece turns on a **preloaded 608ZZ pair on an M8 bolt** (the same bearing + bolt as the swivel pod), so it can
    only rotate - no sideways shift, no tilt:
    - the M8 bolt's hex head is caught in a hex pocket in a 6 mm aluminium rotor disc screwed to the rail piece
      (2 x M5 button head + V-slot T-nuts), so the bolt turns with the piece;
    - the two 608ZZ sit 15 mm apart in a turned aluminium housing; its 27 mm spigot is a close fit in a bored hole in
      the bracket (centres it), its flange is held by 4 x M4 into the tapped bracket;
    - the outer races rest on a shoulder in the housing, the inner races on a steel spacer 0.05 mm shorter than that
      shoulder: tightening the nyloc preloads both bearings back-to-back, which takes out all radial and axial play;
    - a disc spring (DIN 6796) under the nut keeps the preload when parts settle.
  * A stop pin on the piece runs in a quarter slot in the bracket, so the piece stops exactly at 0 and -90 deg.
  * Each crossing piece is cut 1 mm short of the fixed rails on both ends; the racks keep the tooth pitch across the cut.
    The **lower pod is mirrored** (turned 180 deg about its hub, `HUB_BASE` in `params_v3.py`), so its pinion sits on
    the other side of its hub: the two pinions are 105 mm apart along the rail and **never cross a cut at the same time**
    (worst case the other pinion is 32 mm, about 7 teeth, inside solid rack). With both pods the same way, both pinions
    would be in a cut together at 56 climbing and 393 travelling positions. `pixi run clearance-v3` checks this
    ("pinion stagger") on every run; the MuJoCo sim and the dual-leg studio (`sim/view_option1_dual_legs.py`) use the
    same mirrored layout.
  * The body never rotates, so the tray is always level.
* **Picker:** two 2-stage **telescopic arms** run in the 23 mm gaps beside the basket. **Two servos drive everything**, and
  every part of the mechanism is modelled and moves in the sim:
  * **Arms (servo 1, DS3218 270 deg):** three 13 x 8 mm bars stacked on PTFE pads (outer fixed, middle, inner).
    Servo 1 -> GT2 step-up belt (25T -> 8T) -> cross shaft (locks both arms together) -> a belt loop beside each arm,
    with the middle bar clamped to its top run.
  * **2:1 stage:** two pulleys on the middle bar. The *extend* belt is anchored to the rear of the outer and inner bars,
    the *retract* belt to their fronts, so the inner bar travels twice as far as the middle bar (300 mm reach from 150 mm).
    A rack-and-pinion idler cannot do this with 180 mm bars: no single place on the middle bar stays meshed with both
    racks over the whole stroke.
  * **Fingers (servo 2, MG90S):** each arm has a telescoping square shaft (fixed rod / middle tube / inner tube, like a
    PTO shaft) carrying a front and a rear finger. Servo 2 turns the left rod through a spur-gear pair (opposite way)
    and the right rod through a belt across the tray front (same way), so both sides swing inward.
  * **Pick:** both fingers drop together and capture the basket with 2 mm play: front pair behind the far wall, rear
    pair in front of the near wall. Retracting pulls the basket onto the tray; extending pushes it back.
  * The tray stays in front of the rails; the drive sits on a front strip (robot is ~45 mm longer to the front).
* **Battery and electronics:** a fixed box beside the column, opposite the tray and close to the rails, acts as a passive
  counterweight. A load cell under the tray weighs the payload (overload check).
* **Floor of racks:** 3 rows of 4 racks (12 bays, 60 baskets), all rows facing the same way, rails on each row's
  front. A **transfer cart** at the rows' right ends carries the robot between rows (the red joints + side bar of the
  sketch):
  ```
  top view          row 3  [r][r][r][r]==|C|   C = cart stop (two short rail pieces on a cart)
                           aisle         |#|   # = cart track on the floor + fixed transfer gear rack on a beam
                    row 2  [r][r][r][r]==|C|
                           aisle         |#|
                    row 1  [r][r][r][r]==|C|  <- home: row 1, operator side
  ```
  * The robot drives off the end of its row onto the cart's rail pieces. An SG90 drops the robot's own 16T pinion into
    the fixed rack along the track, and the pinion pushes robot + cart across the aisles (the self-locking hub motors
    hold the robot on the cart). At the new row the pinion lifts and the robot drives on. The cart has **no motor**.
  * The robot never turns, so all rows face the same way. The cart is the only way between rows, so it is always at
    the robot's row.
  * **The cart hangs** from the transfer beam on two trolleys (V-wheels above and below the beam, ~230 mm apart), so it
    cannot lean, tip or lift; the floor rail below only guides it sideways and carries no load, so an uneven floor does
    not tilt it. The beam stands on posts with levelling feet, set to the rows' rail height.
  * **Locks - all actuators are on the robot, the cart stays passive.** Two small push-type solenoids on the robot:
    * the **docking bolt** (on the column's rear face, offset 25 mm so it clears the vertical rails) extends through the open
      gap between the rails into a socket in the cart's docking bar: the robot cannot roll off the cart while it moves;
    * the **release plunger** (behind the battery box) pushes the release tab of the cart's spring pin out of the row's socket.
    **Easy to come in (wear and stopping error):** the cart is a separate piece, so every arrival differs a little (trolley play,
    floor rollers, stop accuracy, wear). Both locks therefore copy a refuelling drogue: the pin has a **bullet nose** and its
    socket a **conical funnel mouth** (hole 11 mm, mouth 25 mm: a pin that arrives up to 7.5 mm off still enters, the nose even
    10 mm; the cone then pushes the cart into line). The docking bolt and its hole in the bar are the same (+-9 mm capture).
    Without a funnel an 11 mm hole would take only +-0.5 mm. The cone only corrects the cart's sideways (y) position - its
    height comes from the beam, which is levelled once - and the two trolleys hold its twist. For wear, make the pin hardened
    steel and the socket a replaceable pressed steel bushing in the printed block; a tapered shoulder on the pin seating in
    the funnel under spring force would also take up play as it wears (not modelled). File 1 mm x 45 deg chamfers on all four
    rail ends where the cart meets a row so the V-wheels roll over the 2 mm gap.
    The sequence is an interlock: robot locks to the cart -> cart released from the row -> pinion drives the cart across ->
    the pin snaps into the new row's socket (it holds the cart's rail pieces in line with the rows' rails) -> only then the
    robot unlocks and drives off. Tray, servo, battery and the solenoids all clear the sockets and rail ends as the cart
    carries the robot past every row (checked as a swept check, not just by sampling).
  * The rail ends past the last rack are carried by short arms from the rack's end post (nothing stands on the floor
    behind the robot).
  * Why not corner turrets (as tried for the 4-rack tower): the robot is not mirror-symmetric (tray on one side of the
    column), so at a T-junction its body sweeps over the side rail behind it, and left-hand corners only work one way.
    Turning corners works only at plain L corners (a ring of racks round a block); the cart works for any number of rows.
  * Rows are 650 mm apart (230 rack + 420 aisle); the rails run ~130 mm past each row's last rack to meet the cart, and
    the transfer-rack beam is held from posts beyond the robot's tray end.

**All components (CAD):** `models/v3/components/` has every unique part of the rack, rails, robot, picker, cart, locks and dock
as its own STEP + STL (126 parts, grouped by category, bounding-box corner at the origin), plus `BOM_v3.csv` / `README.md` with the
quantity, size, volume and a suggested process for each (print, laser-cut, machine, or buy). Bought parts (motors, servos, bearings,
extrusions, wheels, belts, the basket) are simplified envelopes. The assembled poses are in `models/v3/assembly/`, the 26 printable
parts (flat on their largest face, checked against the printer bed) in `models/v3/print/`.

**Made for printing:** every printed rack is cut into whole-tooth pieces of 188.5 mm (the V-slot keeps them in line; the old 690 / 481 / 318 mm
racks and the 2 m transfer rack could not be printed whole), the column is an aluminium bar, thin loaded parts are thicker, printed pulleys
have axle bores, the finger collars have a square hole for the tube, and the part export fails if a printed part is bigger than
`PRINT_BED` in `params_v3.py` (220 x 220 x 250 mm). Screw and bolt holes are not drawn yet.

**Covers:** three printed covers (the front drive cover over servo 1 and its belt, the turn-drive cap, and one jack-motor cover per dock) are held
by M3 screws - never printed threads or snap-fits, which wear - into nuts in printed pockets or chipboard screws in plywood. In the viewer press
`c`, or use the **Covers** buttons on the task page, to cycle them solid / see-through / off (robot and docks separately, or all at once).
Fastener list and where to get it (heat-set inserts are import-only in Sri Lanka, so the design uses plain nuts): section 5 of the plan below.
Not covered yet: servo 2 and its gear pair, the lock solenoids, the hub drives and the scissor.

**Manufacturing plan:** [docs/design/002-manufacturing-plan.md](docs/design/002-manufacturing-plan.md) (generated from the parts list: print / cut / machine / buy for every part, part sizes against the printer, joints for modular parts, a strength-check shortlist, and the order of work).

Background: [docs/design/001-load-carrying-single-vs-two-rail.md](docs/design/001-load-carrying-single-vs-two-rail.md) (section 8h).
Source: `generator/params_v3.py`, `generator/assembly_v3.py`.
```
python3 sim/view_t_slot_option1.py     # Option 1 Dual-608ZZ Swivel Studio (http://127.0.0.1:8840/, interactive 3D + exploded view)
python3 sim/view_option1_dual_legs.py  # Dual-Leg Option 1 + Complete 2-Bay 2020 Railing Studio (http://127.0.0.1:8845/)
pixi run -e sim sim          # legacy v3 (not the current design) in the MuJoCo viewer + task buttons in the browser
pixi run -e sim sim-headless --task 1,4,5   # run tasks without a window, snapshots -> sim/build/snaps_v3/
pixi run export-v3           # v3 STEP/STL -> models/v3/ (new parts + poses pick, swivel, travel, transfer, dock)
pixi run export-components   # every unique component as its own STEP + STL + BOM -> models/v3/components/
pixi run clearance-v3        # collision check, 157 poses + 3 swept checks (picks, swivels, climb, rows, cart, locks, docks)
pixi run turntable-v3        # exact check of a crossing turntable: full 0..-90 deg swivel against its bracket + both hard stops
pixi run -e sim legs --v3    # wheel loads, v3 vs v2
pixi run -e sim sim-v2       # the v2 robot (with physics)
```
Tasks: the viewer opens a **task page** in the browser (http://127.0.0.1:8765) with one button per task and a number box
with Enter; it is the only place the tasks are listed. A task number + Enter in the terminal, or keys 6/7/8/9 in the viewer,
also work. `--no-browser` stops the page opening by itself; `--port` changes the port. The sliders in the viewer move the robot
by hand while it is idle (height, hub swivels, crossings, the two picker servos); driving along a row and the cart
transfer are done by the tasks.

**Weight balance, shown live** (static estimate, drawn on a plane just in front of the robot):
* yellow ball = centre of gravity, with a yellow line to the column (the lever arm) and a yellow arrow for the weight;
* white dots = the two hubs;
* blue arrows = sideways rail forces that stop the twist;
* red arrows = in/out rail forces that stop the forward tip.

The bottom-right panel gives the numbers. Gears turn with the motion: the climb pinions roll along the racks; servo 1's pulley, the cross
shaft, the stage-1 idlers and the stage-2 pulleys turn with the arm stroke, and the stage-2 belt runs stretch and shrink;
servo 2, its gear pair and the finger shafts turn with the fingers. The two picker sliders are `servo1_arms` and `servo2_fingers`. Task 11 (*weight-balance demo*) does the following:
1. Pulls the heaviest basket slowly, so the arrows grow as it slides on.
2. Switches the battery's effect off and on, so you can see what the battery box does.

**Docking stations (home-delivery hand-over), one per row = 3:**
* The robot cannot lift a basket (it only drags), so it hands baskets over exactly as it stores them on a shelf: it
  pushes the tray basket across the same ~68 mm gap onto a **platform**, from the front. Nothing on the robot changes.
* **Where:** on the empty floor **right of the transfer cart**. When the robot stands on the cart its tray hangs over that
  space, so it serves the dock from the cart - the dock adds **no rail length** (the rails end ~120 mm past the last rack, as
  before). One dock per row, so each row's dock is reached from its own cart stop.
* The platform sits on a **motorized scissor lab jack on the floor** (not on the robot): two X-pairs of 170 mm arms, the
  bottom-right ends on a slider with a lead nut (TR8x2, self-locking), the platform pivots at the top-left and its roller
  slides in a guide. A NEMA17 with a 3:1 planetary gearhead stands on the floor *beside* the platform. Stroke 138 mm
  (platform top 38 -> 176 mm, arm angle 2.7 -> 59 deg, the nut moves 83 mm); limit switches at both ends of the nut travel.
* **Up** = tray height (176 mm: 2 mm below the tray, so the basket slides over). **Down** = a basket top of 150 mm, **below the
  robot's tray (166 mm), servo 1 and its belt (156 mm)**, on a **rectangular raised floor** (plywood deck, top 38 mm) round the
  jack, where the home-delivery robot (not simulated; the raised floor stands in for it) can slide it off backwards. So a
  delivered basket can wait there and the robot rides the cart straight over it. Servo 1 was moved up 34 mm for this.
* **No collision when the robot moves to other rows:** checked with baskets on all three lowered docks and a basket on the
  tray (157 poses in `clearance-v3`), and as a swept check (the sampled poses could miss a 3 mm basket wall): the lowest thing
  that rides the cart over a basket is 156 mm vs the basket top 150 mm (margin 6 mm), and 109 mm over the deck / motor. Two
  deliberate controls fail as they should (jack down only to 70 mm; servo 1 at its old height).
* **Lift force:** with a 3 kg load the arms start almost flat, so the screw pushes ~350 N at the bottom (3.8 kg*cm at the
  screw, thin for a bare NEMA17) - hence the 3:1 gearhead (~12 kg*cm). At 12 s per stroke the jack is the slowest part.
* The reverse works the same way: the delivery robot slides a parcel onto the lowered platform, the jack raises it and the
  robot pulls it onto its tray (task 16), then stores it in an empty slot.
* **Empty slots:** 6 of the 60 shelf slots start empty (so the robot can rearrange baskets, tasks 17 and 18; a basket goes
  back to its own shelf if that is free, else to the nearest empty slot). The sim tracks every basket and slot.

New tasks: 13 / 14 deliver a basket to dock 1 / dock 3, 15 the delivery robot takes the baskets, 16 it brings a parcel back,
17 / 18 move a basket to an empty slot in another row.

Rail changes vs v2:
* 3 rows of 4 bays joined by a transfer cart at their right ends (v2: 2 bays in a row);
* a second horizontal rail;
* the lower horizontal rail moved from z 140 to z 70;
* four small crossing turntables instead of two 300 mm ones;
* vertical rails 80 mm taller.

Known v3 limits:
* The arms need the ~23 mm gap between the basket and the rack posts.
* Fingers have 8 mm between the basket's far wall and the rack's rear flange (4 mm finger: +-2 mm tip accuracy).
* At full reach the bars overlap only ~29 mm per stage; real bars need side guide lips (so they can't lift off) and stiff
  sections (aluminium 13 x 8 is the minimum; measure the deflection with a 2 kg basket).
* Belts stretch: tension the stage-1 loops and stage-2 belts, and home servo 1 once against the stowed stop.
* Dock jack: the scissor needs a stiff platform and the screw's support bearing; the basket must be dropped on the platform
  within the same +-2 mm height tolerance as a shelf. The lowered basket clears servo 1 by only 6 mm, so keep the jack's
  lower limit switch accurate. The delivery robot reaches the lowered basket from the back (the rack side is open).
* Transfer cart: the robot (~3.5 kg + basket) rides 2 short rail pieces on a hanging cart. The beam must be stiff (posts
  at every row) and levelled to the rows; the lock pin sets the final alignment, which must be ~0.2 mm (with the racks'
  tooth phase). The capture ranges above are geometry only: measure the cart's real stopping repeatability (and its wear after
  a few thousand crossings) before trusting them. The solenoids and the bolt/pin forces are sized by eye (bolt 17 mm stroke,
  plunger 22 mm).
* People share the aisles with the robot: a real system needs a stop sensor or zone lights.
* Basket masses in the sim are demo values.
* Masses and motor ratings are estimates.

</details>
