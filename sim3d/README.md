# RackLift5 sim (raylib + Jolt Physics)

The robot in its rack, driven by **the real controller**: a check that the system can really work, and a demo you can
show people. Unlike a game, nothing here is scripted. The controller (`src/control/`) only talks to a hardware interface
(`control::Hal`); the sim supplies that interface with physics, and the robot's firmware will supply it with real drivers.

```
pixi run sim-check     # headless: run the demo cycle, print the feasibility report (exit 1 = the robot cannot do it)
pixi run sim           # window: watch the controller run the robot, start tasks yourself
pixi run sim-test      # controller unit tests (no graphics, no physics)
```
Needs [xmake](https://xmake.io) (`brew install xmake` / `winget install xmake` / `curl -fsSL https://xmake.io/shget.text | bash`)
and a C++20 compiler (Xcode, MSVC or gcc). The first build downloads raylib 5.5, Jolt Physics 5.7 and nlohmann_json.
`pixi run sim` / `sim-check` first make sure the light models and the rig exist (`pixi run light-models`, `pixi run rig`),
which need the builders' meshes (`pixi run build-crossing`, `pixi run build-forklift`).

## How it fits together

```
cad/export_light.py ─► sim/build/full|light/*.glb ─┐
cad/export_rig.py   ─► sim/build/rig/robot_rig.json (parts, groups, colours, masses, rack geometry)
sim3d/config/robot.json (motor / servo / stepper specs, payload)            │
                                                                            ▼
   control::Controller  ──Hal──►  sim::SimHal ──► sim::Physics (Jolt)    sim::Renderer (raylib)
   (src/control, plain C++)       (motor model, deadbolt, sensors)       (full-detail GLBs, robot view's look)
                                         └──► sim::Report (feasibility checks)
```

| Piece | File | What it does |
|---|---|---|
| Hardware interface | `src/control/hal.hpp` | Drive duty + encoder, swivel servo angle, fork stepper + end switches, crossing Hall, load cell |
| Controller | `src/control/controller.*` | Tasks (home, go to, pick, place, demo cycle) -> motion steps; velocity-profile drive loop; Hall re-zeroing on crossings; interlocks and faults |
| Config | `src/control/config.hpp` | Rack geometry and drive / swivel / fork settings (the sim fills them from the rig + robot.json) |
| Rig loader | `src/sim/rig.*` | Reads `robot_rig.json` and `config/robot.json` |
| Physics | `src/sim/physics.*` | Jolt: robot on a rail slider (rebuilt along z or x when the legs swivel), force-limited fork stage, payload fixed to a shelf or the tines |
| Device models | `src/sim/devices.*` | Each real device with an IDEAL and a REALISTIC behaviour: worm-gear motor (12 V PWM, current, back-EMF, unit spread) + quadrature encoder, TD-8125MG servo (speed limit, deadband), NEMA 17 pull-out curve, TAL220 + HX711 (10 Hz, noise), Hall sensor (hysteresis), limit switch (hysteresis, bounce) |
| Simulated hardware | `src/sim/sim_hal.*` | The robot's devices one by one (2 drive motors + 2 encoders, 2 servos, stepper, load cell, 2 Hall sensors, 2 limit switches), the Jolt model, the deadbolt and rail-gap checks; IDEAL / REALISTIC switchable while running |
| Renderer | `src/sim/renderer.*` | Full-detail GLBs placed with the same transform chain as the dashboard's robot view; the web robot view's exact look (three.js r160 MeshStandardMaterial: same hemisphere + sun, same per-part colour / metalness / roughness, same 42 deg camera; measured within 2 % per channel); optional CAD-style outlines (E) and procedural material textures (T); procedural PETG layer lines, brushed aluminium, steel grain; see-through parts drawn back to front |
| Operator panel | `src/sim/hmi.*` | ISA-101-style HMI widgets: section, status lamp, readout tile, bar gauge, buttons (go / stop / select), segmented selector, LED toggle, alarm banner with RESET |
| Grid + rulers | `src/sim/ruler.*` | Fading 50 mm floor grid, 100 mm back-wall grid, X / Y / Z rulers (10 mm ticks, 100 mm labels) in mm or cm |
| Report | `src/sim/report.*` | Climb force (stall / rated), self-lock hold, fork force, load moment at full reach, swivel torque, cycle result |

## What the report checks
* **task cycle**: the controller finished every task without a fault
* **rack mechanics**: no swivel off a crossing (deadbolt), no driving into a turned crossing (rail gap), no rail end hit
* **climb force (stall / rated)**: both motors' force at the pinions vs robot + payload weight; above the *rated*
  force the motors work but run hot and slow (WARN)
* **hold position**: the worm gear self-locks, so the robot holds its height with the motors off
* **fork drive**: stepper force at the tines vs what moving the stages needed; lost steps
* **load at full reach**: the payload's moment on the legs and the wheel force pair it makes
* **swivel servo**: torque at the pod vs drag

Try it: `xmake run -P sim3d racklift_sim --headless --payload 2` (heavier load), `--no-self-lock` (spur gearbox),
`--cycles 3`. Every number marked ESTIMATE in `config/robot.json` should be replaced with a measured one.

## Operator panel
Left panel: header with the machine state lamp (RUNNING / IDLE / PAUSED / FAULT), an alarm banner with **RESET** when the
controller faults, three tabs, and the 2D rack view docked at the bottom: the rack front view to scale (frame, shelves at
their real heights, both horizontal rails, vertical rails, the 4 crossing turntables with their angle and deadbolt ring),
the robot's column with the H1 / H2 legs showing their swivel, the forklift with a reach gauge, the load, the COMMAND
target (dashed) and the route to it. Click a shelf on the map to make it the target.
* **OPERATE**: task / step, POSITION tiles (bay, shelf, legs, X, Z, fork) and COMMAND: AUTO, PAUSE, HOME, STOP, then pick a
  target BAY and SHELF and press GO TO, PICK or PLACE.
* **DEVICES**: every motor and sensor: drive motors (force bar vs rated / stall, duty, speed, encoder), swivel servos
  (command / actual), fork stepper (steps, tines, force, home / reach switches), crossing Hall, load cell, deadbolts.
* **SETTINGS**: display toggles (ghost racks, grid, rulers, cm, outlines, textures, mirror mouse) and performance
  (3D resolution, detail, FPS cap, sim speed).

## Device models: IDEAL / REALISTIC
SETTINGS > DEVICE MODEL (or `--ideal` / `--realistic`, default REALISTIC). REALISTIC simulates each device as the real part
behaves, with the spread between units from `config/robot.json` > `devices`:
* **H1 / H2 worm-gear motors**: current from the PWM voltage minus back-EMF (stall ~1.4 A), torque through the worm, each
  unit a few % different so they share the load unevenly; the rotor inertia, reflected through the 90:1 gearbox, sets
  how fast the speed follows; the worm self-locks
* **one encoder per motor** (11 PPR x 4 edges x 90:1): the controller uses their mean and faults when they disagree
  by more than 3 mm (pinion slip, broken coupling)
* **one TD-8125MG per leg**: speed limit, ~0.2 deg deadband, slightly different speeds
* **NEMA 17**: force at the tines falls with step rate (pull-out curve), so fast moves can lose steps
* **TAL220 + HX711**: 10 samples / s, ~0.6 g noise (the controller averages it)
* **Hall sensor per leg**: on at 1.5 mm, off at 1.9 mm, magnet placement offset; a swivel needs both legs
* **limit switches**: hysteresis and ~3 ms contact bounce (the controller debounces, like the firmware must)
The extra cost is negligible (both models ~0.2 ms per frame); the report adds per-motor current and encoder checks.

## Performance
Measured with `--bench 300` on a Retina MacBook (2880 x 1800): physics + controller take about 0.15 ms per frame, so
physics stays on. Drawing is the cost: 21 ms at 100 % 3D resolution (47 fps), 13.5 ms at 50 % (73 fps), 12.4 ms at
50 % with light models (80 fps). The default 3D resolution is 75 %; the panel switches it while running (`--scale`).

## Window controls
Same as the dashboard's 3D views: left-drag orbit (the scene follows the mouse), right-drag or **Shift + left-drag** pan
(trackpad), wheel / two fingers zoom. **M** (or the *Mouse* button, or `--mirror-mouse`) mirrors the orbit direction.
Buttons or keys: **A** auto cycle, **1-4** shelf on this bay, **B** other
bay, **P** pick here, **L** place here, **H** home, **S** stop, **C** clear fault, **G** ghost racks, **+/-** speed,
**Space** pause, **U** mm / cm, **R** rulers on / off, **F** grid on / off, **E** edge outlines on / off, **T** material textures on / off,
**M** mirror the orbit direction.
The floor grid is 50 mm squares; the X (red), Y (green) and Z (blue) rulers start at the rack origin (bay 0, rail floor),
with ticks every 10 mm and numbers every 100 mm (10 cm). `--screenshot FILE.png --at SECONDS` saves one frame at that sim time and exits (for docs).
`--cam YAW,PITCH,DIST,TX,TY,TZ` sets the start camera, `--hide KEY,KEY` leaves parts out, `--no-rulers`, `--no-grid`, `--outlines`, `--light`, `--scale 0.5`, `--bench N` (time N frames), `--tab 0|1|2` (start tab), `--ideal` / `--realistic` (device model).
To compare with the web view: open `/stage/robot/?still=1` (holds the robot at home) and run the sim with `--at 0.3 --no-rulers`.

## Model limits (read before trusting a number)
* Masses are CAD volume x density (`cad/export_rig.py`); weigh the real parts.
* Motor torques, encoder counts, drag and the deadbolt tolerance are datasheet-style estimates (`config/robot.json`).
* The drive is a steady-state DC motor line plus Jolt dynamics; motor heating and battery sag are not modelled.
* Parts do not collide in the physics: collisions are checked exactly in CAD by the builders (`pixi run build-all`).
* The window draws the full-detail GLBs (100 % of the CAD triangles); `--light` draws the light set (each part within
  2 % of its real volume) for slow machines. Both come from `pixi run light-models`.
