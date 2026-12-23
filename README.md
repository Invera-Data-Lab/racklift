# RackLift 5

![RackLift5 - full robot with the embedded forklift, in the dashboard](docs/renders/stage15_full_robot_forklift.png)

A rack-climbing robot with two swivel legs (`H1`/`H2`), passive Center-Presence deadbolt crossings, a load-cell tray, and an embedded two-stage forklift (`Objects Compartment`, `+240 mm` reach).

> **The dashboard is the official documentation.**
> Live online at **https://invera-data-lab.github.io/racklift/** or locally via `pixi run dashboard` (`http://127.0.0.1:8860/`).
> It holds the current 3D robot & detail views, **Print & Build Parts (2D/3D)**, **Buy list**, **Circuit**, **PCB**, and **Diagnostics**.

---

## Setup (Windows, macOS, Linux)

The Python environment (CAD kernel `build123d` / OCP, dashboard, print pipeline) is pinned in `pixi.lock` via **[pixi](https://pixi.sh)** for `win-64`, `osx-arm64`, `osx-64`, and `linux-64`. No system Python is needed.

### 1. Install prerequisites (once per machine)

#### Windows (PowerShell)
```powershell
winget install Git.Git GitHub.GitLFS
winget install prefix-dev.pixi
# Optional — for C++ sim (sim3d/):
winget install xmake
# Also install Visual Studio Build Tools (or Visual Studio) with "Desktop development with C++" (MSVC, C++20)
# Optional — for make shortcuts:
winget install GnuWin32.Make          # or: scoop install make
# Optional — for PCB tasks (pcb-*): install KiCad 10 from https://www.kicad.org/download/windows/
```

#### macOS (Terminal)
```bash
brew install git git-lfs
curl -fsSL https://pixi.sh/install.sh | sh
# Optional — for C++ sim (sim3d/):
xcode-select --install
brew install xmake
# Optional — for PCB tasks (pcb-*):
brew install --cask kicad
```

#### Linux (Ubuntu / Debian Terminal)
```bash
sudo apt update && sudo apt install -y git git-lfs make
curl -fsSL https://pixi.sh/install.sh | sh
# Optional — for C++ sim (sim3d/):
sudo apt install -y build-essential g++ libx11-dev libxrandr-dev libxinerama-dev libxcursor-dev libxi-dev libgl1-mesa-dev
curl -fsSL https://xmake.io/shget.text | bash
# Optional — for PCB tasks (pcb-*): install KiCad 10 from https://www.kicad.org/download/linux/
```

**Linux without sudo (e.g. Fedora):** `pixi global install git-lfs`, then put `~/.pixi/bin` on your PATH
(add `export PATH="$HOME/.pixi/bin:$PATH"` to `~/.bashrc`, or `ln -s ~/.pixi/bin/git-lfs ~/.local/bin/git-lfs`);
otherwise `git status` fails with `clean filter 'lfs' failed` and `git push` is blocked by the LFS pre-push hook.
If the 3D models do not show in the dashboard, either git-lfs was missing at clone time (STL files are then ~130-byte
text pointers: run `git lfs install && git lfs pull`) or the generated meshes in `sim/build/` (git-ignored) do not
exist yet: build them once with `pixi run build-all`.

> After installing, **open a new terminal** so `PATH` is refreshed, then enable Git LFS once:
> ```bash
> git lfs install
> ```

### 2. Clone and install
```bash
git clone https://github.com/Invera-Data-Lab/racklift.git
cd racklift
git lfs pull
pixi install                 # installs Python + build123d + viewer/print dependencies
pixi run check-tools         # smoke test: prints the build123d version
```

---

## Running different parts

Every `pixi run <task>` below also works as `make <task>` if you have `make` installed (run `make` or `pixi task list` to list all commands).

### Dashboard (official docs)
```bash
pixi run dashboard           # start local dashboard at http://127.0.0.1:8860/
pixi run dashboard-static    # export static site -> sim/build/static_site/
```
When a CAD builder re-exports a mesh, any open 3D view in the dashboard reloads automatically.

### CAD & 2D drawings (`cad/`)
Each builder checks clearances/collisions and exports STEP + STL to `models/components/` and `sim/build/`.
```bash
pixi run build-all           # rebuild & collision-check every assembly in order
pixi run build-pod           # Option 1 swivel pod (P parts)
pixi run build-crossing      # pod on crossing + deadbolt lock/seat checks
pixi run build-legs          # dual legs + column on 2-bay rails
pixi run build-body          # body, tray, picker (R40..R45)
pixi run build-full          # full robot on rails + racks
pixi run build-compartment   # forklift Objects Compartment (R46A..R58)
pixi run build-forklift      # full robot + embedded forklift (current design)
pixi run check-pod           # exact pairwise pod collision check at 0 / 45 / 90 deg
pixi run drawings            # ISO A3 2D drawings (.svg + .dxf) -> docs/drawings/
pixi run machining-drawings  # lathe / shop-cut part drawings -> docs/drawings/
pixi run light-models        # export full + light GLBs -> sim/build/full/ & sim/build/light/
pixi run rig                 # export robot_rig.json for the C++ sim
```

### C++ 3D Sim & Diagnostics (`sim3d/`)
Requires `xmake` and a C++20 compiler. The first build fetches `raylib`, `Jolt Physics`, and `nlohmann_json` automatically. See [`sim3d/README.md`](sim3d/README.md) for controls and flags.
```bash
pixi run sim                 # launch interactive 3D sim window (raylib + Jolt + real controller)
pixi run sim-check           # headless feasibility report (exits 1 if robot cannot complete cycle)
pixi run sim-test            # controller unit tests (no graphics, no physics)
pixi run diag                # self-test -> CALIBRATE -> self-test -> sim/build/diag/report.json
pixi run diag-test           # calibration recovery on random assemblies + fault injection tests
make check                   # quick pre-commit check (check-pod, build-crossing, sim-test, sim-check, diag-test)
```

### PCBs (`pcb/`)
Requires **KiCad 10**. Builds the boards, runs DRC, and exports 3D previews, Gerbers, toner PDFs and (for the body board)
the Seeed BOM / pick-and-place to `sim/build/pcb/`. Electronics, pin map and ordering: `docs/hardware/electronics.md`.
```bash
pixi run pcb-body            # body board REV O: 2-layer SMD, ESP32-WROOM-32E + 2x DRV8871 + TMC2209 + PCA9685 + MCP23017
                             #   + HX711 + bucks, Seeed PCBA; add --regenerate to re-route (power_finish + brand art run too)
pixi run pcb-leg-hub         # passive leg hub (H1 / H2): 14-pin umbilical -> P08, P09, encoder, servo, motor
pixi run pcb-p08             # P08 crossing-sensor head (2x 49E)
pixi run pcb-p09             # P09 swivel end-stop head (2x A3144)
pixi run pcb-leg             # earlier Blue Pill + CAN leg board (replaced by the leg hub)
```
Before ordering a board: DRC 0 / 0 and `KPY pcb/power_check.py pcb/body_board/body_board.py pcb/body_board/kicad/body_board.kicad_pcb`
(the copper that really feeds each power pin; KPY = KiCad's Python).

### Print optimization & slicing (`support_opt/`)
* **Slice & print**: Open `support_opt/print/<part>.3mf` in OrcaSlicer (Ender 6, PETG, 0.2 mm layers, supports **off** — removable tear-off supports are included). See [`CLAUDE.md`](CLAUDE.md) for the exact print preset.
* **Inspect / regenerate tear-off supports**:
  ```bash
  pixi run python support_opt/view_compare.py                # http://127.0.0.1:8905 before/after viewer
  pixi run python support_opt/optimize_parts.py --only R44-FK
  ```

---

## Repository layout

| Path | What it is |
|---|---|
| `cad/` | Exact CAD builders (`build123d`), collision checks, GLB/rig/drawing exporters, shared `params*.py`. |
| `models/components/` | Exported STEP / STL parts grouped by assembly (`t_slot_option1`, `objects_compartment`, `metal_shop`, ...). |
| `pcb/` | KiCad 10 single-layer board builders, router, DRC, and Gerber/PDF/3D exporters. |
| `sim/` | Web dashboard (`view_dashboard.py`), static exporter (`export_static.py`), and per-page viewers. |
| `sim3d/` | C++20 `raylib` + Jolt Physics simulator, firmware-ready controller (`src/control/`), and diagnostics. |
| `support_opt/` | Tear-off support generator, before/after comparison viewer, and `.3mf` print files. |
| `docs/` | Shopping list (`SHOPPING_LIST.md`), electronics/pinouts (`docs/hardware/`), 2D drawings (`docs/drawings/`), design & diag plans. |
