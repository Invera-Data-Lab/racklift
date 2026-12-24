# RackLift5 - project rules

## Official docs: the dashboard
- The dashboard (`sim/view_dashboard.py`, `pixi run dashboard` -> http://127.0.0.1:8860/) is the official
  documentation. Its robot view (`robot`, `sim/view_robot.py`) is the current design, and its
  **Print & Build Parts** page (`PRINT_PARTS_CATALOG`) is the official parts list. Its **Diagnostics** page
  (`sim/view_diagnostics.py`) shows the robot's diagnostic report (`sim/build/diag/report.json`). Its **Circuit** page
  (`sim/view_circuit.py`) is the electronics block diagram from `docs/hardware/circuit.json`: what each part needs and what it
  connects to. A new electronic part gets a box and its links there (pins stay in `docs/hardware/electronics.md`). Its **PCB** page
  (`sim/view_pcb.py`) shows the boards made by `pixi run pcb-leg` (`pcb/make_pcb.py`: KiCad 10 build from
  `pcb/<board>/<board>.py`, single-layer route, DRC, 3D / toner PDF / Gerber export to `sim/build/pcb/<board>/`).
  Its **Datasheets** page (`sim/view_datasheets.py`) holds every PDF used for the body board and why each part, value and
  temperature limit was chosen, from `docs/hardware/datasheet_notes.json`; `pixi run datasheets` (`pcb/datasheet_notes.py`) fails
  when a quote is not in its PDF, a calculation is wrong or a board part has no reason. A changed or new part needs its entry there
  (use the datasheet of the maker really ordered). The PDFs stay local (`docs/datasheets/`, git-ignored: public repo).
  The board is then edited by hand in `pcb/<board>/kicad/`: `pixi run pcb-leg` only exports it (parts read from that file),
  `--regenerate` overwrites it, and `pixi run pcb-leg-labels` (`pcb/place_labels.py`) re-places the copper labels and the
  printed-silkscreen labels (`SILK_SIZE`) after parts move. The sensor heads are boards too (`pixi run pcb-p08` / `pcb-p09`):
  a board's data may give an `OUTLINE` polygon, parts flipped onto the copper side (`BOTTOM`), repo footprints
  (`pcb/footprints/RackLift.pretty`) and hand routes (`ROUTE_PATHS` / `ROUTE_HOPS`); their CAD models live in
  `cad/build_option1_dual_legs.py` (`build_sensor_pcbs`), so the legs collision check covers them.
  The body (main) board (`pixi run pcb-body`, ESP32-S3 + TMC2209 + CAN carrier) is fully hand-routed: its J1 GPIOs are
  assigned in the order the parts sit round it so one layer routes with one wire link; a new pin there means re-planning
  that order (`docs/hardware/electronics.md` keeps the pin table).
  A 2-layer board (`LAYERS = 2`, e.g. the REV O body board) that gives `POWER_FINISH` gets `pcb/power_finish.py` after
  routing (power nets re-routed wide with every other track fixed, widened, F.Cu GND pour + power-pad and stitching vias,
  each step DRC-checked); `pcb/power_check.py` then checks the copper that really feeds each power pin (`POWER_PATHS`,
  `POWER_LOOPS`: DRC says nothing about current), and `pcb/export_assembly.py` writes the Seeed BOM / pick-and-place
  from `MPN` / `DNP`. Never order a board that `power_check.py` flags.
- `pixi run dashboard-static` (`sim/export_static.py`) writes a static copy of the dashboard (every page, its data and every
  3D model) to `sim/build/static_site`, for the `gh-pages` branch (GitHub Pages of Invera-Data-Lab/racklift, served under `/racklift/`). A new route
  in `view_dashboard.py` must be added to its page / API lists or reachable from them.
- When the README or another file disagrees with the dashboard, the dashboard is right; fix the other file.
- Older designs (v1/v2/v3, the MuJoCo sims, FEM, the v2/v3 generator) were removed from `main`; they are on the `legacy`
  branch. Never bring them back as a reference for the current robot.
- A part is not documented until the dashboard shows it: its STL in the stage's `models/components/<group>/` folder and
  its row in `PRINT_PARTS_CATALOG` (ID, mark, group, process, quantity, colour), matching the builder.

## Reusable components
- Build every part once and reuse it: a bought or repeated part gets its own builder (`build_4632_370.py`,
  `build_td8125mg.py`, `build_openbuilds_gantry.py`, ...) that assemblies import; never copy geometry between builders.
- Shared dimensions live in `cad/params.py` / `cad/params_v3.py`, never as repeated literals.
- Viewer code that more than one view needs goes in `sim/web/*.js` as an ES module (served at `/web/`), e.g.
  `part_tree.js` (Solid / Ghost / Hide / Isolate parts tree), `hover_label.js` (hover a part: its tree label) and
  `disassembly.js` (step-by-step exploded view) and `rig_scene.js` (robots + rack modules built from robot_rig.json,
  the C++ sim's transform chain: use it for any new view that shows whole robots or racks).
- An exploded view follows the real service order: a list of steps (fasteners first, each part along its real removal
  direction), never parts flying apart by a percentage. Read backwards it is the assembly order. Describe repeated sub-assemblies as data built by one
  function (the robot view's `podSpec()` for H1 / H2 and `crossSpec()` for the 4 crossings).
- Every reusable component starts with a header comment: what it is, how to use it, what it expects.

## Light models
- `pixi run light-models` (`cad/export_light.py`) writes two GLBs of every viewer mesh, same millimetre frame as the STL:
  `sim/build/full/` (100 % of the CAD triangles: the sim's default) and `sim/build/light/` (simplified only while each
  part keeps its volume within 2 %: the dashboard's Light mode and `racklift_sim --light`). Re-run it after a builder
  re-exports meshes. A new mesh folder used by a view goes in `FOLDERS` there.
- Never show a simplified part that changed shape: keep the volume / bounds check in `export_light.py`.
- Light models are for showing and simulating motion only: printing, drawings and collision checks always use the full
  STEP / STL from the builders.

## C++ sim (sim3d/)
- The controller lives in `sim3d/src/control/` and only talks to `control::Hal`: no raylib, Jolt or other sim code in
  there, so the firmware can build the same library. Sim-only code goes in `sim3d/src/sim/`.
- Robot data comes from `sim/build/rig/robot_rig.json` (`pixi run rig`, `cad/export_rig.py`) and the specs from
  `sim3d/config/robot.json`: never hard-code part lists, colours, masses or rack geometry in the C++.
- `control::Hal` mirrors the real wiring one device each (per-leg encoders and Hall sensors, raw bouncing inputs): a new
  sensor or actuator is added there, modelled in `sim3d/src/sim/devices.*` (IDEAL + REALISTIC) and shown on the DEVICES tab.
- A new moving part: add it to a group in `cad/export_rig.py` (`GROUPS`), give it a colour in `sim/view_robot.py`, and
  place its group in `sim/renderer.cpp` the same way the robot view does.
- Diagnostics (`docs/plans/calibration-diagnostics.md`): every way a device can fail raises a trouble code from the table in
  `control/diag.cpp` (never a bare text fault), and every per-unit value the controller relies on (polarity, end point,
  offset, scale) is measured by CALIBRATE (`control/calibration.cpp`) and randomised by the sim's `Assembly`
  (`--assembly-seed`, `assembly_spread` in `config/robot.json`). A new device also gets a self-test check and a line on the
  DIAG tab; `make diag-test` must pass.
- After a change to the controller, the drive model or the robot's mass: `pixi run sim-test` and `pixi run diag-test` pass and
  `pixi run sim-check` does not FAIL. Mention any WARN in the commit message.

## Every 3D-printed part: ID + batch + colour

These rules apply to every part that is 3D printed (anything named "printed ..." or exported for printing), in every
builder (`cad/*.py`). A new or changed printed part is not done until all of them hold.

### 1. Part ID
- Format `<assembly letter><2 digits>`, e.g. `P03`. Assembly letters:
  - `P` swivel pod (`cad/build_t_slot_option1.py`)
  - `R` robot body / tray / picker (`cad/build_option1_body.py`) and forklift Objects Compartment (`cad/build_objects_compartment.py`)
  - `X` rails, crossings and in-slot racks
  - `D` docks and jacks, `C` transfer cart and beam, `K` covers: v3 letters, retired with their numbers (see `legacy`)
- Numbers are unique within the letter. A part that has never been printed may be renumbered. Once a part has been
  printed, its ID is frozen: a merged or retired part's number is never reused.
- IDs live in one dict per builder (`PART_IDS = {"part_key": "P01", ...}`), never inline strings.

### 2. Batch number
- Format `B<2 digits>` (`B01`, `B02`, ...). One `BATCH` constant per builder; bump it for each print run.
- The engraved mark is `<ID>-<BATCH>`, e.g. `P02-B01` (`mark(key)` in `build_t_slot_option1.py`).

### 3. Engraving
- Cut 0.6 mm deep (3 layers at 0.2 mm), bold font, on a flat face that stays visible after assembly. Use the
  `engrave()` helper, never a raised mark.
- Never put a mark on bearing seats, gear teeth, sliding or clamping faces, or a face that prints on supports.
- The text must fit the face with at least 1 mm margin. Use 5 mm text on large faces, 3 mm on covers, and 2 mm minimum.
- If `ID-BATCH` does not fit, engrave the ID only. If the ID does not fit either (part under about 10 mm), leave it
  unmarked and list it as unmarked in the README.
- Text on a curved face runs along the axis of the curve (vertical on a cylinder), so the depth stays even.
- Verify each mark: the part is still one valid solid, and its volume dropped (the text really cut in).

### 4. Colour scheme
One colour family per function, and a different shade for each separately printed part within a family. Parts that
come apart from each other (base vs. removable cap or cover) must never share a shade, so every split shows in the viewer.

| Family | Use | Shades |
|---|---|---|
| Blue | swivel pod parts that turn with the carriage (P) | `#2E8EE6` P01, `#1B4A99` P02, `#8FD0FF` P03 |
| Green | fixed robot-body parts (P04 body mount `#33B873`) and robot body / tray / picker parts (R40-R45) | one shade per part, see `PRINT_PARTS_CATALOG` |
| Amber / orange | gears, pulleys, pinions, racks: any letter (P05, P06, P11, in-slot racks RK-*) | one shade per part, see `PRINT_PARTS_CATALOG` |
| Teal / cyan | rail / crossing printed parts (deadbolt guide `#06B6D4`, P08 / P09 sensor mounts) and forklift trays | one shade per part, see `PRINT_PARTS_CATALOG` |
| Purple | leg hoods (P10-UP, P10-LO) | `#A855F7`, `#9333EA` |
| Grey metallic | steel fasteners and hardware | `#9AA5B4` |
| Light grey (aluminium) | aluminium extrusion, plates and brackets | `#94A3B8`, `#7C8A9C` |
| Real colours | bought motors, servos, bearings | servo red `#C41E24`, motor grey `#B4BCC8`, bearing `#D8DEE6` |

- A part with no hand-placed mark can use `cad/engrave_auto.py` (`auto_engrave()`), which picks the largest flat face
  where the text + 1 mm margin fits.
- The same colour must be set in all three places: `part.color` in the builder, the THREE.js material in the viewer, and
  the part's row in the dashboard `PRINT_PARTS_CATALOG`.

### 5. Register every printed part in
- The builder's `PART_IDS` and its printable export list.
- The README "Printed part IDs" table: ID, part, where the mark is, colour hex, print notes (orientation, supports).
- The robot view (`sim/view_robot.py`): its mesh in a builder export, a material, and a row in `TREE` whose label starts
  with the ID (the browser console warns about any loaded mesh that is not in the tree). Detail views
  (`view_t_slot_option1.py`, `view_objects_compartment.py`) also need its exploded-view offset.
- The dashboard's `PRINT_PARTS_CATALOG` (`sim/view_dashboard.py`): same ID, mark, colour and quantity as the builder.

## Bought and workshop parts: `docs/SHOPPING_LIST.md`
- Every part that is not printed gets a number:
  - `E`: motors and servos
  - `H`: hardware bought as-is
  - `M`: cut or machined from stock (lathe / cutting shop)
- Each entry gives: material, exact size and work (length, bores and fits, tapped holes, tolerances), quantity per assembly
  and total, and where to buy it. Keep the totals table at the bottom correct.
- The dashboard's **Buy list** page (`sim/view_buy_list.py`) shows this file as picture cards: a 3D thumbnail for parts with a
  CAD model, a shop photo from `docs/buy_list_images.json` (add `{"ID": {"img": url, "page": url}}` for a new photo), else an
  icon. It reads the tables directly, so keep the `| ID | Part | ... |` table format. It also adds up the cost of each section and the
  net total: a row's price is the `Rs N` in its shop column, else `docs/buy_list_prices.json` (mark guesses `"est": true`); a row
  marked "already bought" counts as owned.
- Model the real fixing, never a part stuck onto a face. For example, a screw into a rail slot ends in a T-nut inside the
  slot.

## Hardware
- Metric ISO/DIN parts only (DIN 912, ISO 7380, DIN 933/934/985, DIN 125, 608ZZ), bought in Sri Lanka (Pettah
  hardware shops, tronic.lk). Flag anything that probably has to be ordered online.
- Every screw, nut and bolt is modelled in the CAD and listed in `FASTENERS` and in the README fastener table.

## Before committing a CAD change
1. Each changed part is a single valid solid.
2. For removable parts, check the assembly and removal paths. Move every solid of the moving part separately in the
   world frame (`solid.translate(...)` per solid). Never move a whole compound: it gives false overlaps.
3. `pixi run check-pod` (swivel check, 0 / 45 / 90 deg): no clashes beyond intended thread engagement.
4. `pixi run build-crossing` -> 0 collisions, both stops blocked, deadbolt LOCKED at +-0.8 deg and SEATED at 0 / 90 deg.
5. Rebuild every assembly that uses the changed part, in order (`pixi run build-all` for everything): each one prints
   `RESULT: OK - 0 collisions`. This also re-exports the meshes, so the dashboard shows the change.

## Print settings (OrcaSlicer, PETG, Ender 6) - defaults for every printed part
The user preset is `Ender6 PETG 0.2 - RackLift` (`~/Library/Application Support/OrcaSlicer/user/default/process/`). Every
print note (dashboard `sim/view_dashboard.py`, README, exported `.3mf`) uses these unless a part says otherwise. Do not add
per-object overrides to `.3mf` files that undo them.
- Layers 0.2 mm (do not drop the layer height for quality: slow down instead). 4 walls, 5 top / 5 bottom layers, gyroid
  infill (40-50 %).
- Speeds (mm/s): outer wall 35, inner wall 55, infill 70, top surface 40, first layer 20, bridges / overhangs 25;
  acceleration 1800 mm/s2. Filament: 240-245 C nozzle, 70-80 C bed, fan 30-50 % (100 % on support interfaces).
- Brim 5 mm, outer only, on every part (gears especially).
- Supports: tree (auto), organic style, build plate only, threshold 40 deg; top / bottom Z distance 0.25, XY distance
  0.8; 2 top interface layers, rectilinear interlaced, spacing 0.25; branch diameter 2.5, tip 0.8, branch angle 45;
  base pattern angle 0.
- Fuzzy skin: off (Orca default). Never on gears, bearing seats, bores, clips or mating faces.
- Design for printing: flat outer faces where a part has a print face (e.g. P02's back, P01's clamp half); a large gear
  is printed as its own part (e.g. P11 40T) and fixed with screws, not merged into a body.
- Structural mounts, brackets, and enclosures must be at least 4.0 mm thick (5.0 mm for backing plates) so they cannot be bent by hand.
