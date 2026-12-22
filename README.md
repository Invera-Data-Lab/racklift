# RackLift 5

![RackLift5 - full robot with the embedded forklift, in the dashboard](docs/renders/stage15_full_robot_forklift.png)

A climbing rack-and-pinion robot for a slotted-angle shelf rack, with a built-in two-stage forklift. Two swivel legs
(H1 / H2 pods) climb a vertical 2020 rail on in-slot printed gear racks, turn 90 degrees on crossing turntables to
drive along the horizontal rails, and carry a load-cell tray and the CNC4759-A forklift (Objects Compartment: stage-1
carriage, stage-2 fork tines, 1:2 rack-and-pinion, T8 lead screw, NEMA17) that reaches +240 mm into a shelf.
A passive Center-Presence deadbolt locks every crossing turntable unless a pod is parked on it.

> ## Start here: the dashboard
>
> **The dashboard is the official documentation.** The robot view is the current design and its
> *Print & Build Parts* page is the official parts list. If this README or any other file disagrees with it, the
> dashboard is right.
>
> ```bash
> make dashboard        # or: pixi run dashboard  -> http://127.0.0.1:8860/
> ```
>
> * **Robot view** (`sim/view_robot.py`): the whole robot in its rack in one scene. The **parts tree** groups everything as
>   Robot > Swivel legs > H1 / H2 > ..., Body, Forklift and Rack > Crossings > ...; every row has **S**olid, **G**host,
>   **H**ide and **◎** isolate, plus a search box. The crossing deadbolts show locked, and unlock where the robot parks.
> * **Robot controls:** *Auto Full Loop*, *0 deg Home*, *90 deg Travel*, *Fork +240*, *Shelf 1-4* (0 / +173 / +346 / +519 mm);
>   sliders for bay travel, climb, leg swivel, forklift tines and animation speed; exploded view.
>   **Full detail / Light models** switches between the builders' STLs and the light GLBs (`pixi run light-models`: simplified only while each part
>   stays within 2 % of its real volume).
> * **Detail views** with exploded assembly steps: the swivel pod on a crossing, and the forklift Objects Compartment.
> * **Facility preview (planned)**: our 2-bay rack module joined into long continuous lines, stacked in tiers, one robot
>   per line (`sim/view_facility.py`); a preview of the deployment, not built yet.
> * **`Print & Build Parts (2D/3D)`** (or `/print-parts/`): every printed, lathe and shop-cut part with its STL, fabrication
>   badge and ISO A3 2D drawing (`.svg` / `.dxf`).
> * **It refreshes itself:** when a builder re-exports a mesh, the open view reloads within a few seconds.
>
> Older design iterations (v1, v2, v3, the MuJoCo sims, FEM runs) are on the **`legacy`** git branch.

## Repository layout

| Path | What it is |
|---|---|
| `cad/` | Exact CAD (build123d / OpenCascade). One `build_*.py` per assembly; each runs its own clearance check and exports STEP + STL. Reusable component builders: `build_4632_370*.py` (climb motor), `build_td8125mg.py` (servo), `build_openbuilds_gantry.py` (MT0134 plate, V-wheels, 2020), `build_t_slot_swivel_carriage.py` (pod base), `build_rail_racks_option1.py` (rails + in-slot racks). Shared dimensions: `params.py`, `params_v3.py`. Drawings: `export_drawings.py`, `export_machining_drawings.py`. |
| `models/components/<group>/` | The current STL / STEP of every part, one folder per group (`t_slot_option1`, `t_slot_option1_crossing`, `option1_body`, `option1_full`, `objects_compartment`, `metal_shop`, ...). The dashboard and the slicer files are built from these. |
| `sim/` | The dashboard (`view_dashboard.py`) and the per-view 3D viewers it embeds (`view_*.py`). `sim/build/` holds the viewer meshes (git-ignored, written by the builders). |
| `sim3d/` | The C++ sim (raylib + Jolt Physics, built with xmake): the real controller (`src/control/`) runs the robot in its rack and a feasibility report says whether it can do the cycle. See [`sim3d/README.md`](sim3d/README.md). |
| `support_opt/` | Print optimization: before / after viewer, sculpt editor, tear-off support generator, OrcaSlicer checks, print 3MFs. See [Printing](#printing-with-orcaslicer-and-tear-off-supports). |
| `docs/` | BOMs (`SHOPPING_LIST.md`, `OBJECTS_COMPARTMENT_FORKLIFT_BOM.md`), dimensioned 2D drawings (`docs/drawings/`), design notes (`docs/design/`), the README image. |

## Setup (Windows, macOS, Linux)

The project uses **[pixi](https://pixi.sh)**: one lock file (`pixi.lock`) pins Python and the CAD kernel
(build123d / OCP) for `win-64`, `osx-arm64` (Apple Silicon), `osx-64` (Intel Mac) and `linux-64`. No system Python is needed.

### 1. Install the tools (once per machine)

| | Windows (PowerShell) | macOS / Linux (Terminal) |
|---|---|---|
| Git + Git LFS | `winget install Git.Git GitHub.GitLFS` | `brew install git git-lfs` |
| pixi | `winget install prefix-dev.pixi` (or `scoop install pixi`) | `curl -fsSL https://pixi.sh/install.sh \| sh` |

Then once: `git lfs install`. Open a **new** terminal afterwards so the PATH is refreshed.

### 2. Clone and install the environment
The repository is [Invera-Data-Lab/racklift](https://github.com/Invera-Data-Lab/racklift) (a fork of the earlier
`sasada-cam/racklift5`); the dashboard is also online at https://invera-data-lab.github.io/racklift/ (`pixi run dashboard-static`).
```
git clone https://github.com/Invera-Data-Lab/racklift.git
cd racklift
pixi install                 # CAD + dashboard + print pipeline
pixi run check-tools         # smoke test: prints the build123d version
```

### 3. Everyday commands
`make` lists short commands for all of these (`make dashboard`, `make build-all`, `make sim`, `make check`, ...);
each runs the pixi task of the same name.
```
pixi task list               # everything available
pixi run dashboard           # the official docs (http://127.0.0.1:8860/)
pixi run build-pod           # Option 1 swivel pod (P parts)
pixi run build-crossing      # pod on a crossing + deadbolt: collision, hard-stop and lock checks
pixi run build-forklift      # full robot + forklift (the current design), collision checked
pixi run build-all           # every assembly in dependency order (pod -> crossing -> legs -> body -> full -> forklift)
pixi run check-pod           # exact pairwise pod collision check at 0 / 45 / 90 deg
pixi run drawings            # ISO A3 2D drawings -> docs/drawings/
pixi run light-models        # GLB of every viewer mesh: full detail (sim) + faithful light version (dashboard Light mode)
pixi run sim-check           # C++ sim: run the demo cycle with the real controller + physics, print the feasibility report
pixi run sim                 # C++ sim window (raylib): watch / drive the robot in its rack - see sim3d/README.md
pixi run diag                # diagnostic session (self-test -> CALIBRATE -> self-test) -> dashboard Diagnostics page
```
Workflow: edit a builder in `cad/` -> run its `pixi run build-*` task (it checks clearances and re-exports) -> the
dashboard reloads -> follow the checklist in `CLAUDE.md` before committing.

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
* **Dashboard** - `pixi run dashboard`, every view and part in the browser.
* **FreeCAD 1.0 / Fusion 360** - open any `.step` under `models/components/` (each body comes in as its own component).
* **Slicer** - `support_opt/print/<part>.3mf` (print pose + tear-offs, see [Printing](#printing-with-orcaslicer-and-tear-off-supports)).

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
| P08 | Crossing `49E` differential Hall bracket (gusseted `MT0134` corner pocket + dual-fang head, `opt1_crossing_sensor_bracket.stl`); its tip (cut to `Z_pod -25.2`, `M2` pilot hole) carries the **P08 sensor PCB** (`pcb/p08_board`) with the two 49E lap-soldered underneath | - | cyan `#06B6D4` |
| P09 | *(retired: replaced by the **P09 sensor PCB**, `pcb/p09_board`; the ID stays frozen)* `P01` hub magnet lug stays | - | - |

### Alignment Sensors (Non-Contact Hall + NdFeB Magnets)
Modelled in [`cad/build_option1_dual_legs.py`](cad/build_option1_dual_legs.py) and inspectable in the dashboard robot view (parts tree: ghost **Robot > Swivel legs**, isolate a leg's **Sensors**):

1. **Crossing turntable center alignment (`2 × 49E` differential pair per hub + `Ø5 × 1.2 mm` crossing magnets):**
   * The **two "fangs"** (`ic_a`, `ic_b`) at the tip of **`P08`** (`(-46.0, +42.0)` and `(-38.0, +42.0)`, **`Z_pod = -28.3..-26.8`**, spaced **`8.0 mm` center-to-center**) are two `49E` analog ratiometric linear Hall ICs hovering **`~1.0 mm`** in front of `Ø5 × 1.2 mm` NdFeB magnets (`H40`, Red) glued (same pole out) onto every `M12` fixed crossing bracket at **`(-42.0, +42.0)`** (vertical arrival) and **`(-42.0, -42.0)`** (horizontal arrival).
   * **Differential centering (`V_A − V_B = 0`):** As the pod approaches, `ic_a` leads so `V_A > V_B`; past center, `V_B > V_A`; when straddling the magnet symmetrically (`4 mm` either side), **`V_A − V_B = 0.00 V`** while **`(V_A + V_B)` exceeds threshold** (confirming magnet presence, not empty rail). Common-mode drift from hot/cold temperature and small V-wheel play cancels out to **`~0.1–0.2 mm`** repeatability without optical dust/glare issues.
   * **Mounting (`P08` monoblock pocket):** A gusseted U-pocket (`10.4 × 19 mm` bridge shoulder + diagonal spine rib) slips snugly over the exposed `(-X, +Y)` corner of `MT0134` against `P01`'s deck walls (`0.13–0.15 mm` fit clearance) and clamps straight through `MT0134`'s existing `6.5 × 3.0 mm` outer slot via **`1 × H17` (`M3 × 12`)** from the top and **`1 × H22` (`M3` hex nut)** in a side-entry captive bottom pocket (`(-27.85, +21.60)`).

2. **Swivel end-stop confirmation (`2 × A3144` digital Hall switches per hub + `Ø3 × 1.8 mm` hub magnet):**
   * Mounted on the **P09 sensor PCB** (`pcb/p09_board`, `pixi run pcb-p09`: an L-shaped single-sided board glued under `P04` where the printed `P09` bridge was; the A3144s lie flat on its copper side, lap-soldered) at **`(-11.0, +11.0)` (`0°` vertical)** and **`(-11.0, -11.0)` (`+90°` horizontal)** (`Z_pod = 75.0..78.4`), **`3.35 mm`** clear of the `M4` steel hex nuts (`H25`), **`> 2 mm`** outside `P04`'s `r = 11` center boss, and clear of the servo cage during the full `0°..90°` sweep.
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

All 10 printed STLs in `models/components/objects_compartment/` carry 0.6 mm engraved ID + batch (`BATCH = "B01"`, `R49`/`R54`/`R55` are `id_only`) and distinct non-adjacent colours matching the forklift detail view (`sim/view_objects_compartment.py`) and the robot view (`sim/view_robot.py`). Dimensioned ISO A3 2D blueprints (`.svg` + `.dxf`) for `R44-FK`, `R46..R55`, `R40..R45`, `P01..P10`, crossings, and lathe/shop-cut metal stock (`M01..M04`, `M-T8`, `M-ROD`, `M-COL`) live in `docs/drawings/` and inside the dashboard's **`🖨️ Print & Build Parts (2D/3D)`** view:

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

## Fasteners (swivel pod + crossing pivot) - what to buy in Sri Lanka

All metric (ISO / DIN), modelled in the CAD (`cad/build_t_slot_option1.py: FASTENERS`, `cad/params_v3.py: TT_STACK`).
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
* Every printed part is one valid solid; each builder checks its assembly for collisions before exporting.

## Print settings
PETG on the Ender 6, 0.2 mm layers. The full preset (walls, speeds, brim, tree supports) is in `CLAUDE.md`
("Print settings"); every print note and exported `.3mf` uses it unless a part says otherwise.

## Roadmap
- [x] Exact B-rep export of all parts and assemblies
- [x] Full robot + embedded forklift in the dashboard, collision-checked
- [x] Center-Presence deadbolt on every crossing, shown in the full-robot views
- [x] Print optimization + tear-off supports (27 of 35 parts, `support_opt/`)
- [ ] One combined robot view in the dashboard with grouped show / ghost / hide (replaces the separate views)
- [x] raylib + Jolt Physics C++ sim that runs the real control code and shows where the robot is in the rack
- [x] Light models for the dashboard (each part within 2 % of its real volume) and full-detail GLBs for the sim
- [x] The C++ sim renders like the web robot view (same shading, lights and camera; matched by pixel sampling)
- [ ] Measure the ESTIMATE values in `sim3d/config/robot.json` (motor torque, encoder counts, masses)
- [ ] Climb motors run above their rated force with a 0.5 kg payload (sim-check WARN): confirm with a stall-torque test
- [ ] H2 (lower, mirrored) pod's deadbolt cam sits on the opposite side of its pod: add the matching gantry-plate holes,
      or turn the lower crossings' deadbolt 180 deg instead (decision open)
- [ ] Close the open tear-off spots (P01 (17), P02 (7), P04 (5), P08 (35), R46A (10), R46B (13), R47 (3), R48 (1), R50 (19))
- [ ] Decide which collision-free fill gussets become real material (P04, R44-FK have the most)
