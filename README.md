<p align="center">
  <img src="docs/renders/racklift5_cover_banner.png" alt="RackLift v5 ASTIK — Autonomous Rack-Climbing Robot & Custom Embedded PCB" width="100%" />
</p>

# RackLift 5 · ASTIK

An autonomous **rack-climbing & retrieval robot** designed by **Data Lab (UOC Physics Dept, Sri Lanka)** — featuring two swiveling climb/travel legs (`H1`/`H2`), passive Center-Presence deadbolt crossings, a 5 kg load-cell weighing tray, an embedded two-stage forklift (`Objects Compartment`, `+240 mm` reach), and a custom 2-layer SMD ESP32 controller board (`body_board` REV O6) with active cooling and home-etched passive leg hubs.

> **The web dashboard is the official live documentation.**
> View online at **[invera-data-lab.github.io/racklift](https://invera-data-lab.github.io/racklift/)** or run locally with `pixi run dashboard` (`http://127.0.0.1:8860/`).
> It includes interactive 3D robot & detail views, **Print & Build Parts (2D/3D)**, **Buy List**, **Circuit & Power Analysis**, **PCB 3D / Heat Map / Current Flow**, and **Diagnostics**.

<table>
  <tr>
    <td width="58%" align="center">
      <img src="docs/renders/racklift5_robot_cad.jpg" alt="RackLift5 Full Robot CAD with Embedded Forklift and Wire Harness" /><br />
      <sub><strong>Full 3D Robot CAD</strong> — Dual swivel legs, 2020 geared crossings, active cooling & wire harness</sub>
    </td>
    <td width="42%" align="center">
      <img src="docs/renders/body_board_rev_o6_3d.png" alt="RackLift5 ASTIK REV O6 Custom Controller PCB" /><br />
      <sub><strong>Custom Controller PCB (REV O6)</strong> — ESP32-WROOM-32E, TMC2209, 2× DRV8871, XL4015, TPS54302, HX711</sub>
    </td>
  </tr>
</table>

---

## 1. Repository Structure (What Each Folder Contains)

| Folder / File | Purpose & Key Contents |
|---|---|
| [`cad/`](cad/) | Parametric 3D CAD builders written in Python (`build123d` / OpenCASCADE): swivel pod (`build_t_slot_option1.py`), crossings (`build_option1_crossing.py`), dual legs (`build_option1_dual_legs.py`), body/battery (`build_option1_body.py`), forklift (`build_objects_compartment.py`), PCB enclosures & 5015 cooling (`build_pcb_mounts.py`), 3D wire harness & auto-carver (`build_wire_harness.py`), sensor alignment verifier (`check_sensors.py`), plus GLB/rig/2D drawing exporters. |
| [`pcb/`](pcb/) | Programmatic KiCad 10 PCB generators, Freerouting/DRC scripts, copper & thermal simulators (`power_check.py`, `copper_test.py`, `thermal_map.py`, `current_map.py`, `thermal_estimator.py`), and manufacturing exporters for all 4 boards: **`body_board/`** (2-layer SMD REV O6), **`leg_hub/`** (1-layer passive H1/H2 breakout REV D), **`p08_board/`** (crossing 49E Hall head), and **`p09_board/`** (swivel A3144 Hall head). |
| [`sim/`](sim/) | Local & static **Web Documentation Dashboard** (`view_dashboard.py`, `export_static.py`) with Three.js 3D viewers (`view_robot.py`, `view_pcb.py`, `view_circuit.py`, `view_buy_list.py`, `view_diagnostics.py`, `sim/web/*.js`). Generated meshes & PCB outputs live in `sim/build/` (git-ignored). |
| [`sim3d/`](sim3d/) | **C++20 3D Physics & Firmware Simulator** (`raylib` + `Jolt Physics`): firmware-ready robot controller (`src/control/`), virtual thermal estimator, TMC2209/DRV8871/buck electrical & power-budget simulation, self-test/calibration diagnostics (`diag`), and unit/fault-injection tests (`control_tests`, `sim_tests`). |
| [`models/`](models/) | Exported printable **STL** and **STEP** CAD parts organized by sub-assembly (`models/components/t_slot_option1/`, `option1_body/`, `objects_compartment/`, `option1_full/`, `metal_shop/`, etc.), tracked via Git LFS. |
| [`support_opt/`](support_opt/) | Automated tear-off support generator (`optimize_parts.py`), before/after comparison viewer (`view_compare.py`), and ready-to-slice OrcaSlicer `.3mf` print plates (`support_opt/print/`). |
| [`docs/`](docs/) | Bill of materials & Sri Lanka pricing ([`SHOPPING_LIST.md`](docs/SHOPPING_LIST.md), `buy_list_prices.json`), hardware/pinout/thermal specs ([`docs/hardware/`](docs/hardware/)), ISO A3 2D technical drawings ([`docs/drawings/`](docs/drawings/)), design plans ([`docs/plans/`](docs/plans/)), and project renders ([`docs/renders/`](docs/renders/)). |
| [`.githooks/`](.githooks/) | Smart Git `pre-commit` verification hook that automatically runs the affected CAD collision checks, PCB checks, and C++ tests before allowing a commit. |
| [`pixi.toml`](pixi.toml) & [`Makefile`](Makefile) | Single source of truth for all reproducible Python dependencies and runnable tasks (`pixi run <task>` or `make <task>`). |

---

## 2. Languages & Tech Stack

| Layer | Languages & Tools | Used For |
|---|---|---|
| **3D CAD & Geometry** | **Python 3.11**, `build123d` (OpenCASCADE / OCP), `trimesh`, `manifold3d`, `scipy`, `shapely`, `fast-simplification` | Parametric B-rep modeling, exact collision checks, wire auto-carving, STL/STEP/GLB & ISO A3 DXF/SVG generation |
| **Physics, Power & Firmware Sim** | **C++20**, `xmake`, `raylib`, `Jolt Physics`, `nlohmann_json` | Real-time 3D robot simulation, firmware-portable state machine & HAL, thermal/electrical power simulation, fault diagnostics |
| **Web Dashboard & 3D Viewers** | **Python** (HTTP server/generators), **JavaScript (ES6)**, **Three.js**, **HTML5 / CSS3**, **SVG** | Interactive 3D robot & PCB viewers, live heat-map & current-flow overlays, BOM / Buy List, static GitHub Pages export |
| **PCB Design & Simulation** | **KiCad 10**, **Python** (KiCad `pcbnew` API), **Freerouting** | Schematic-free parametric PCB generation, DRC, Gerber/BOM/CPL & toner-transfer PDF export, finite-element copper/heat maps |
| **Environment & Tooling** | **Pixi** (`pixi.lock`), **GNU Make**, **Git LFS**, **Shell** | Cross-platform pinned environments (`osx-arm64`, `osx-64`, `linux-64`, `win-64`) and automated pre-commit QA |

---

## 3. Setup Requirements (Prerequisites)

The entire Python CAD, dashboard, and print toolchain is pinned in `pixi.lock` via **[pixi](https://pixi.sh)** — **no system Python installation is required**.

| Tool | Required? | Needed For |
|---|---|---|
| **Git** + **Git LFS** | **Required** | Cloning the repository and pulling binary `.stl`, `.step`, `.png` assets |
| **[Pixi](https://pixi.sh)** | **Required** | Pinned Python 3.11 + `build123d` CAD kernel + web dashboard + print pipeline |
| **xmake** + **C++20 compiler** (`clang++` / `g++` / MSVC) | Optional | Building & running the C++ 3D physics/power simulator and tests (`sim3d/`) |
| **KiCad 10** | Optional | Rebuilding PCBs, Gerbers, BOM/CPL, heat maps, and current-flow maps (`pcb/`) |
| **GNU Make** | Optional | Shorthand `make <task>` aliases for `pixi run <task>` |

### Install Prerequisites (once per machine)

#### macOS (Terminal)
```bash
brew install git git-lfs
curl -fsSL https://pixi.sh/install.sh | sh
# Optional — C++ 3D simulator (sim3d/):
xcode-select --install
brew install xmake
# Optional — PCB tasks (pcb-*):
brew install --cask kicad
```

#### Windows (PowerShell)
```powershell
winget install Git.Git GitHub.GitLFS
winget install prefix-dev.pixi
# Optional — C++ 3D simulator (sim3d/):
winget install xmake
# Also install Visual Studio Build Tools with "Desktop development with C++" (MSVC, C++20)
# Optional — Make shortcuts:
winget install GnuWin32.Make          # or: scoop install make
# Optional — PCB tasks (pcb-*): install KiCad 10 from https://www.kicad.org/download/windows/
```

#### Linux (Ubuntu / Debian Terminal)
```bash
sudo apt update && sudo apt install -y git git-lfs make
curl -fsSL https://pixi.sh/install.sh | sh
# Optional — C++ 3D simulator (sim3d/):
sudo apt install -y build-essential g++ libx11-dev libxrandr-dev libxinerama-dev libxcursor-dev libxi-dev libgl1-mesa-dev
curl -fsSL https://xmake.io/shget.text | bash
# Optional — PCB tasks (pcb-*): install KiCad 10 from https://www.kicad.org/download/linux/
```

> **Linux without `sudo` (e.g. Fedora):** run `pixi global install git-lfs` and add `~/.pixi/bin` to your `PATH` (otherwise `git status` / `git push` will fail on LFS filters).

---

## 4. Setup Commands

Open a **new terminal** after installing prerequisites so `PATH` is refreshed, then run:

```bash
# 1. Enable Git LFS (once per machine)
git lfs install

# 2. Clone the repository and pull LFS CAD/image assets
git clone https://github.com/Invera-Data-Lab/racklift.git
cd racklift
git lfs pull

# 3. Install the pinned Python + CAD + dashboard environment
pixi install

# 4. Enable the smart pre-commit verification hook (recommended for contributors)
git config core.hooksPath .githooks     # or: make hooks

# 5. Smoke-test the CAD toolchain
pixi run check-tools                    # prints build123d version

# 6. Build local viewer meshes & rig once (sim/build/ is git-ignored)
pixi run build-forklift && pixi run rig
```

> **Troubleshooting missing 3D models in the dashboard:** If models fail to appear, either run `git lfs install && git lfs pull` (if LFS wasn't installed at clone time) or generate `sim/build/` meshes via `pixi run build-all && pixi run rig`.

---

## 5. Usage Commands

Every `pixi run <task>` command also works as `make <task>` when `make` is installed. Run `pixi task list` (or `make help`) to see all targets.

### Web Dashboard (Official Docs & 3D Viewers)
```bash
pixi run dashboard           # launch local server at http://127.0.0.1:8860/
pixi run dashboard-static    # export static site for GitHub Pages -> sim/build/static_site/
```
*Tip: When a CAD builder re-exports a mesh, any open 3D view in the dashboard reloads automatically.*

### Exact CAD & 2D Technical Drawings (`cad/`)
Each builder runs exact B-rep clearance/collision checks across poses and exports STEP/STL meshes to `models/components/` and `sim/build/`.
```bash
pixi run build-forklift      # current full robot + embedded forklift + PCB mounts + wire harness (0-collision + sensor check)
pixi run build-all           # rebuild & collision-check every assembly in dependency order
pixi run build-pod           # Option 1 swivel pod (P parts)
pixi run build-crossing      # crossing turntable + passive deadbolt lock/seat checks
pixi run build-legs          # dual legs + hollow aluminium column on 2-bay rails
pixi run build-body          # body collar, tray boom, battery pod & lid (R40..R45)
pixi run build-full          # full robot on rails + 2-bay racks
pixi run build-compartment   # embedded 2-stage forklift Objects Compartment (R46A..R58)
pixi run check-pod           # pairwise pod collision check at 0 / 45 / 90 deg
pixi run light-models        # export full + decimated light GLBs -> sim/build/full/ & sim/build/light/
pixi run rig                 # export sim/build/rig/robot_rig.json for the dashboard & C++ sim
pixi run drawings            # export ISO A3 2D drawings (.svg + .dxf) -> docs/drawings/
pixi run machining-drawings  # export lathe / shop-cut drawings -> docs/drawings/
```

### C++ 3D Physics, Power & Diagnostics Simulator (`sim3d/`)
Requires `xmake` and a C++20 compiler (`raylib`, `Jolt Physics`, and `nlohmann_json` are fetched automatically on first build). See [`sim3d/README.md`](sim3d/README.md) for interactive controls and flags.
```bash
pixi run sim                 # launch interactive 3D simulator (raylib + Jolt + real controller)
pixi run sim-check           # headless feasibility check of the full rack cycle (exit 1 on failure)
pixi run sim-test            # run controller unit tests (no graphics, no physics)
pixi run power               # 30-min electrical/thermal power simulation (battery, bucks, servos, chip heat)
pixi run diag                # self-test -> CALIBRATE -> self-test -> sim/build/diag/report.json
pixi run diag-test           # randomized-assembly calibration recovery + fault-injection suite
make check                   # quick pre-commit suite (check-pod, build-crossing, sim-test, sim-check, diag-test)
```

### Custom PCBs (`pcb/`)
Requires **KiCad 10**. Generates KiCad boards, runs DRC, and exports 3D GLBs, Gerbers, LCSC/Seeed BOM & CPL, and single-layer toner-transfer PDFs to `sim/build/pcb/`. Full schematics, pin maps, and thermal model: [`docs/hardware/electronics.md`](docs/hardware/electronics.md) & [`docs/hardware/thermal_estimator.md`](docs/hardware/thermal_estimator.md).
```bash
pixi run pcb-body            # body board REV O6: 2-layer SMD (ESP32-WROOM-32E, TMC2209, 2x DRV8871, PCA9685, MCP23017, HX711, XL4015, TPS54302)
pixi run pcb-leg-hub         # passive leg hub REV D (H1/H2): 1-layer home-etched 14-pin umbilical breakout
pixi run pcb-p08             # P08 crossing-sensor head PCB (2x 49E Hall sensors)
pixi run pcb-p09             # P09 swivel end-stop head PCB (2x A3144 Hall sensors)
```
*Before manufacturing any PCB revision, verify DRC `0 / 0`, `pcb/copper_test.py` (`0 opens / 0 shorts`), and `pcb/power_check.py` using KiCad's Python (`KPY`).*

### 3D Print Optimization & Slicing (`support_opt/`)
* **Slice & Print:** Open `support_opt/print/<part>.3mf` in OrcaSlicer (Ender 6, PETG, 0.2 mm layers, slicer supports **OFF** — built-in tear-off supports are already modeled). See [`CLAUDE.md`](CLAUDE.md) for exact slicer presets.
* **Inspect / Regenerate Tear-Off Supports:**
  ```bash
  pixi run python support_opt/view_compare.py                # before/after viewer at http://127.0.0.1:8905
  pixi run python support_opt/optimize_parts.py --only R44-FK
  ```
