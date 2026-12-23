# RackLift5 sim (raylib + Jolt Physics)

The robot in its rack, driven by **the real controller**: a check that the system can really work, and a demo you can
show people. Unlike a game, nothing here is scripted. The controller (`src/control/`) only talks to a hardware interface
(`control::Hal`); the sim supplies that interface with physics, and the robot's firmware will supply it with real drivers.

```
pixi run sim-check     # headless: run the demo cycle, print the feasibility report (exit 1 = the robot cannot do it)
pixi run sim           # window: watch the controller run the robot, start tasks yourself
pixi run sim-test      # controller unit tests (no graphics, no physics)
make diag              # diagnostic session: self-test -> CALIBRATE -> self-test, report for the dashboard (SEED=N: random assembly)
make diag-test         # CALIBRATE must recover randomly assembled robots; injected faults raise the right codes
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
| Hardware interface | `src/control/hal.hpp` | Per leg: drive duty, encoder, motor current + temperature, servo pulse width (0 = limp), P09 A3144 switches at 0 / 90 deg, P08 49E pair voltages; fork stepper + end switches; raw load cell; supply voltage; bus nodes. Everything raw, as wired |
| Controller | `src/control/controller.*` | Tasks (home, go to, pick, place, demo cycle, self-test, calibrate) -> motion steps; velocity-profile drive loop; re-zeroing on crossings (rail bottom vertically, 49E centring horizontally); interlocks; every problem a trouble code |
| Diagnostics | `src/control/diag.*` | Trouble-code table (DRV / SWV / HAL / FRK / LDC / BUS / PWR / CAL / MOT), records with freeze frames, health counters, calibration certificate, self-test, the JSON report (schema `racklift5.diag/1`) |
| Self-test + CALIBRATE | `src/control/calibration.cpp` | Power-on self-test and the calibration sequence (see *Calibration + diagnostics*) |
| Config | `src/control/config.hpp` | Rack geometry and drive / swivel / fork settings (the sim fills them from the rig + robot.json) |
| Rig loader | `src/sim/rig.*` | Reads `robot_rig.json` and `config/robot.json` |
| Physics | `src/sim/physics.*` | Jolt: robot on a rail slider (rebuilt along z or x when the legs swivel), force-limited fork stage, payload fixed to a shelf or the tines |
| Device models | `src/sim/devices.*` | Each real device with an IDEAL and a REALISTIC behaviour: worm-gear motor (12 V PWM, current, back-EMF, unit spread) + quadrature encoder, TD-8125MG servo (speed limit, deadband), NEMA 17 pull-out curve, TAL220 + HX711 (10 Hz, noise), Hall sensor (hysteresis), limit switch (hysteresis, bounce) |
| Simulated hardware | `src/sim/sim_hal.*` | The robot's devices one by one (2 drive motors + encoders + can temperature, 2 servos with horn offsets, stepper, load cell, 2x 49E pairs, 4 A3144 switches, 2 limit switches), how it was assembled (`Assembly`, `--assembly-seed`), the Jolt model, the deadbolt, hard stops, binding and rail-gap checks; IDEAL / REALISTIC switchable while running |
| Renderer | `src/sim/renderer.*` | Full-detail GLBs placed with the same transform chain as the dashboard's robot view; the web robot view's exact look (three.js r160 MeshStandardMaterial: same hemisphere + sun, same per-part colour / metalness / roughness, same 42 deg camera; measured within 2 % per channel); plain part colours; see-through parts drawn back to front |
| Operator panel | `src/sim/hmi.*` | ISA-101-style HMI widgets: section, status lamp, readout tile, bar gauge, buttons (go / stop / select), segmented selector, LED toggle, alarm banner with RESET |
| Grid + rulers | `src/sim/ruler.*` | Fading 50 mm floor grid, 100 mm back-wall grid, X / Y / Z rulers (10 mm ticks, 100 mm labels) in mm or cm |
| Report | `src/sim/report.*` | Climb force (stall / rated), self-lock hold, fork force, load moment at full reach, swivel torque, cycle result; the diagnostics report + calibration vs the true assembly |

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
controller faults, four tabs, and the 2D rack view docked at the bottom: the rack front view to scale (frame, shelves at
their real heights, both horizontal rails, vertical rails, the 4 crossing turntables with their angle and deadbolt ring),
the robot's column with the H1 / H2 legs showing their swivel, the forklift with a reach gauge, the load, the COMMAND
target (dashed) and the route to it. Click a shelf on the map to make it the target.
* **OPERATE**: task / step, POSITION tiles (bay, shelf, legs, X, Z, fork) and COMMAND: AUTO, PAUSE, HOME, STOP, then pick a
  target BAY and SHELF and press GO TO, PICK or PLACE.
* **DEVICES**: every motor and sensor: drive motors (force bar vs rated / stall, duty, speed, encoder), swivel servos
  (command / actual), fork stepper (steps, tines, force, home / reach switches), 49E voltages + A3144 switches per leg,
  load cell, deadbolts.
* **DIAG**: SELF-TEST, CALIBRATE and CLEAR CODES buttons, the self-test result, the calibration certificate and the
  trouble codes (newest first). The same report goes to `sim/build/diag/report.json` for the dashboard.
* **SETTINGS**: display toggles (ghost racks, grid, rulers, cm, mirror mouse) and performance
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
* **P08 49E pair per leg**: two analog voltages from a field bell over each crossing's magnet (V_A - V_B ~0.4 V/mm
  through the centre), IC zero offsets, ~5 mV noise; a swivel needs both legs to see their crossing
* **P09 A3144 switches**: closed within 3 deg of 0 / 90 deg, 0.5 deg hysteresis
* **motor can temperature**: I^2 R heating, 20 K/W, 15 J/K (the controller pauses hot motors: DRV-140)
* **limit switches**: hysteresis and ~3 ms contact bounce (the controller debounces, like the firmware must)
The extra cost is negligible (both models ~0.2 ms per frame); the report adds per-motor current and encoder checks.

## Calibration + diagnostics
Plan and reasoning: `docs/plans/calibration-diagnostics.md`. A robot fresh off the bench has its motors and encoders
wired either way round, servo horns a spline tooth off, Hall mounts and magnets a little off and printed pinions a
little off size. `--assembly-seed N` builds the sim robot like that (the spread is in `config/robot.json` >
`assembly_spread`); without it the robot is exactly as designed.
* **Power-on self-test** (`SELF-TEST`): bus nodes, supply voltage, 49E range, one A3144 closed per leg, fork switches,
  load cell range, calibration valid, encoders quiet at rest, a short drive pulse (current flows, the robot moves up).
* **CALIBRATE** (robot parked on bay 0's crossings at the rail bottom, reference load on bay 0 shelf 1):
  1. motor + encoder direction: pulse the four direction combinations (only "both the same way" can move: opposed
     self-locking worms bind), then tell up from down by the rail bottom (the down direction stalls against it)
  2. 49E zero at the crossing centre (the rail bottom)
  3. servo end points: sweep each servo until its A3144 0-deg switch opens and closes again, then until the 90-deg
     switch closes; a horn too far off for the 500 - 2500 us range gives CAL-802 ("refit one spline over")
  4. swivel to 90, travel to bay 1, creep across its crossing reading both 49E pairs: sensor slope and the true centre;
     counts per mm of each encoder over the exact bay pitch; no-load motor current
  5. fork: steps from the home switch to the reach switch
  6. load cell: tare empty, span with the reference load
* **Report**: JSON (schema `racklift5.diag/1`): self-test, calibration certificate + stored values, trouble codes with
  freeze frames, health counters. The sim writes it to `sim/build/diag/report.json`; the dashboard's **Diagnostics**
  page shows it live. The sim adds a `sim` block: the true assembly next to what CALIBRATE found.
* `make diag` (or `--diag`): headless self-test -> CALIBRATE -> self-test, prints the report, exit 1 on a fault or a
  value off the true assembly. `--self-test` / `--calibrate` run them before the demo; in the window, `--assembly-seed`
  makes the robot run both by itself.
* `make diag-test` (`xmake run -P sim3d sim_tests`): 12 random robots per device model must calibrate within tolerance
  and then run the demo cycle; an unplugged node (BUS-501), a horn a spline off (CAL-802) and a skipped CALIBRATE
  (CAL-801) must raise their codes.

Trouble codes (full table with the suggested fix in `src/control/diag.cpp`): DRV-101 stall, DRV-102 H1 / H2 encoders
disagree, DRV-103 encoder counts at rest, DRV-104 no motor current, DRV-105 wrong direction, DRV-140 hot motor (pause),
SWV-201 swivel end not reached, SWV-202 swivel switches disagree, HAL-301 crossing not seen, HAL-303 49E out of range,
FRK-401 both fork switches, FRK-402 fork switch not made, LDC-701 load cell out of range, LDC-702 load does not match
pick / place, BUS-501 node missing, PWR-601 supply voltage, PWR-602 battery low (finishes the job, parks, refuses new ones), CAL-801 not calibrated, CAL-802 servo end point out of
range, CAL-803 calibration step failed, MOT-901 step timeout.

## Power run (`pixi run power`)
`racklift_sim --power` runs the demo cycle with the body board's electrical side (`src/sim/power.*`, values in
`config/robot.json` "power", many of them ESTIMATES): battery with its resistance and BMS cut-off, copper and wire losses,
the 6 V converter's current limit, servo start / stall current, chip temperatures over time. It prints the extremes and
what the robot was doing at that moment. `--minutes M` (0 = until the battery is low), `--charge 0..1`,
`--jam H1|both` (blocks a swivel mid-job), `--trace FILE.csv`; `pcb/body_board_O6/plot_power.py` draws the traces.
Without `--power` nothing changes. The 6 V loop is idealised: for millisecond dips use `pcb/body_board_O4/converter_sim.py`.

## Performance
Measured with `--bench 300` on a Retina MacBook (2880 x 1800): physics + controller take about 0.15 ms per frame, so
physics stays on. Drawing is the cost: 21 ms at 100 % 3D resolution (47 fps), 13.5 ms at 50 % (73 fps), 12.4 ms at
50 % with light models (80 fps). The default 3D resolution is 75 %; the panel switches it while running (`--scale`).

## Window controls
Same as the dashboard's 3D views: left-drag orbit (the scene follows the mouse), right-drag or **Shift + left-drag** pan
(trackpad), wheel / two fingers zoom. **M** (or the *Mouse* button, or `--mirror-mouse`) mirrors the orbit direction.
**Hover** a part to see its name next to the cursor: the same parts-tree label as the web robot view (`label` in
`robot_rig.json`, from `cad/export_rig.py`), with which leg / crossing it belongs to and its part key. `--hover X,Y`
pretends the mouse is at that window point (for screenshots).
Buttons or keys: **A** auto cycle, **1-4** shelf on this bay, **B** other
bay, **P** pick here, **L** place here, **H** home, **S** stop, **C** clear fault, **G** ghost racks, **+/-** speed,
**Space** pause, **U** mm / cm, **R** rulers on / off, **F** grid on / off, **M** mirror the orbit direction.
The floor grid is 50 mm squares; the X (red), Y (green) and Z (blue) rulers start at the rack origin (bay 0, rail floor),
with ticks every 10 mm and numbers every 100 mm (10 cm). `--screenshot FILE.png --at SECONDS` saves one frame at that sim time and exits (for docs).
`--cam YAW,PITCH,DIST,TX,TY,TZ` sets the start camera, `--hide KEY,KEY` leaves parts out, `--no-rulers`, `--no-grid`, `--light`, `--scale 0.5`, `--bench N` (time N frames), `--tab 0|1|2|3` (start tab), `--ideal` / `--realistic` (device model), `--assembly-seed N`, `--self-test`, `--calibrate`, `--diag`.
To compare with the web view: open `/stage/robot/?still=1` (holds the robot at home) and run the sim with `--at 0.3 --no-rulers`.

## Model limits (read before trusting a number)
* Masses are CAD volume x density (`cad/export_rig.py`); weigh the real parts.
* Motor torques, encoder counts, drag and the deadbolt tolerance are datasheet-style estimates (`config/robot.json`).
* The drive is a steady-state DC motor line plus Jolt dynamics; motor heating is one thermal RC per motor and the
  supply sags linearly with current (both ESTIMATE).
* The 49E field bell, the magnet strength and the A3144 window are estimates: measure them on the real P08 / P09.
* Parts do not collide in the physics: collisions are checked exactly in CAD by the builders (`pixi run build-all`).
* The window draws the full-detail GLBs (100 % of the CAD triangles); `--light` draws the light set (each part within
  2 % of its real volume) for slow machines. Both come from `pixi run light-models`.
