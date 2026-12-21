# Calibration + diagnostics: implementation plan

**Status (2026-12-20):** phases 1-4 are implemented in the sim and the dashboard (see sim3d/README.md, *Calibration +
diagnostics*); phase 5 (hardware) and the firmware port are open. Differences from the plan below: the diagnostics
code lives in `sim3d/src/control/` (`diag.*`, `calibration.cpp`) next to the controller; the report is a JSON file
(`sim/build/diag/report.json`) read by the dashboard's Diagnostics page rather than a WebSocket; the motor + encoder
direction is found with the rail bottom as a hard stop (comparing currents could not tell up from down); bench modes
(SERVO CENTRE, single-motor jog) and report history are not done yet.

**Hardware decided (2026-12-20), see `docs/hardware/electronics.md`:** ESP32-S3 main controller on the body (runs the
controller, the forklift and the load cell), an STM32F103C8T6 Blue Pill I/O node on each leg, CAN 2.0 at 1 Mbit/s between
them (4 wires through each swivel). Laptop link: ESP-NOW radio through an ESP32-C3 USB dongle (the laptop keeps its own
Wi-Fi; no hotspot, no router), with the main board's USB-C as the wired fallback. Wi-Fi was rejected: a robot hotspot
takes the laptop off its network, and joining a router breaks when the robot moves to another place. Later: 2-layer
carrier PCBs (KiCad, JLCPCB / PCBWay) once the perfboard prototype works.

## Phase 1: data model (shared C++ library, sim3d/src/diag/)
- DTC table: code, subsystem (DRV, SWV, FRK, HAL, LDC, BUS, PWR), text, severity, the fix to suggest
- DTC record: state (active / stored / intermittent), count, first / last time, freeze frame (pose, duties, currents, speeds, temperatures)
- Health counters: metres per motor, swivel / fork cycles, hours, peak currents, temperature history
- Calibration record per node: servo 0 / 90 deg PWM, motor + encoder polarity, counts per mm, crossing centre offset, fork steps per mm, load cell tare + span, motor baselines
- Report = self-test + DTCs + health + calibration certificate, as one JSON document (versioned schema)
- Controller raises DTCs instead of text faults; tests check each fault gives the right code

## Phase 2: the sim gets the real sensors and real assembly mistakes
- P08: two 49E analog Hall ICs per leg (V_A - V_B centring curve), P09: two A3144 switches per leg at 0 / 90 deg
- Motor current sense (L298N sense pin) and a motor temperature model (heats with current^2, cools over minutes)
- Assembly randomiser (--assembly-seed N): random servo horn angles, reversed motor / encoder wiring, swapped plugs, Hall offsets, pinion size spread
- Hal gains the calls calibration needs: servo PWM in microseconds, analog Hall values, end-stop switches, motor current

## Phase 3: self-test + CALIBRATE in the controller (runs unchanged on the robot later)
- Power-on self-test: nodes present, versions, supply voltage, sensor plausibility, motor pulse, servo vs A3144 check
- CALIBRATE sequence: polarity + encoder sign, encoder-to-motor match, servo end points on A3144, crossing centre from the 49E curve, counts per mm over the 358.14 mm bay pitch, fork steps between switches, load cell tare + span (prompts for the reference weight), motor baselines
- Bench modes: SERVO CENTRE (fit the horn at neutral), single-motor jog with encoder readout
- Thermal budget (I^2 t from duty and encoder speed) with cool-down pauses
- Tests: for many random assembly seeds, CALIBRATE recovers every value within tolerance and the cycle then passes

## Phase 4: laptop side
- racklift_sim serves the report over a local WebSocket and a pseudo serial port, like the robot will
- make diag: finds the robot on USB or racklift5.local, pulls the report, saves JSON + HTML under diag/
- Dashboard DIAGNOSTICS page: self-test, DTCs with freeze frames, health trends, calibration certificate, report history
- Sim panel: CALIBRATE and SELF-TEST buttons, a DIAGNOSTICS tab with live DTCs

## Phase 5: hardware definition (docs + CAD, no firmware yet)
- Node design: MCU + CAN transceiver + L298N channel + connectors per leg; body node with stepper driver, switches, HX711
- Wiring spec: 4-wire bus through each swivel (12 V, GND, CAN-H, CAN-L), connector types, lengths
- Shopping list entries (E / H numbers), CAD mounts for the nodes on the pods and body

## Later: firmware port
- A real Hal per node over CAN; the controller, calibration and diagnostics code reused as is

## Docs
- docs/design/003-calibration-diagnostics.md, sim3d/README, CLAUDE.md rules (new device = DTC + calibration item + DEVICES / DIAGNOSTICS entry)
