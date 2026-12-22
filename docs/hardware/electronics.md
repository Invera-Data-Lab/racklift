# RackLift5 electronics: controllers, CAN bus, diagnostic link

Decided 2026-12-20 (see `docs/plans/calibration-diagnostics.md`, phase 5). Parts and where to buy: `docs/SHOPPING_LIST.md`
section 4 (E03-E14, H60-H65). Prices were checked on the shops' websites in December 2026: confirm stock before buying.

## Architecture

```
 laptop ── USB ── E10 ESP32-C3 dongle ~~~~ ESP-NOW radio ~~~~┐
 laptop ── USB-C cable (wired diagnostic port) ──────────────┤
                                                             ▼
                                  body: E07 ESP32-S3 (main controller)
                                  forklift stepper, fork switches, HX711 load cell, supply sense
                                        │ E09 SN65HVD230
             CAN 2.0, 1 Mbit/s, H60 cable: VBAT · GND · CAN-H · CAN-L (H/L twisted)
                ┌───────────────────────┴───────────────────────┐
        H1 leg: E08 Blue Pill + E09                     H2 leg: E08 Blue Pill + E09
        L298N channel, encoder, servo,                  (same board, same firmware;
        2× 49E, 2× A3144, current, NTC                   node ID set by a strap)
```

* **Why this split.** The main ESP32-S3 has a floating-point unit, the radio and native USB: it runs the controller in
  `sim3d/src/control/` (tasks, velocity profile, self-test, CALIBRATE, trouble codes, report) unchanged. The leg boards
  are I/O nodes: they count the encoder in hardware, drive the motor and servo, sample their sensors and answer on CAN,
  exactly the per-leg functions of `control::Hal`. Only 4 wires cross each swivel (0-90 deg: a cable loop, no slip ring).
* **The laptop keeps its own Wi-Fi.** Wireless diagnostics use ESP-NOW (a direct radio link, no router, no hotspot, no
  pairing) between the main board and a USB dongle; the laptop sees the dongle as a serial port. The USB-C cable to the
  main board is the wired fallback and the firmware upload port. Both carry the same messages.
* **Control never waits on the link.** The controller runs on the robot. The laptop sends whole tasks (go to, pick,
  SELF-TEST, CALIBRATE, report); manual jogging stops if no message arrives for 0.5 s. Commands that move the robot over
  the radio need the ENABLE button on the body to be pressed (reading the report is always allowed).

## Power
* Battery: **4S** Li-ion pack (16.8 V full, 14.8 V nominal, ~13.2 V nearly empty) on the bus cable as **VBAT** (the net and labels were "+12V" before the 4S change) (`supply_v()` in the
  HAL, PWR-601 below 13.2 V / above 17.2 V). The 12 V motors never see more than 12 V: each leg board scales its motor PWM
  to the live battery voltage (PWM = command x min(1, 12 V / (battery - 1.7 V bridge loss))), so the motor gets its full
  12 V from a full to a nearly empty pack (with 3S it got only ~8-10 V after the L298N). Everything else on the bus takes
  16.8 V: L298N 46 V, MP1584 28 V, XL4015 32 V, TMC2209 29 V (the TB6612FNG, 15 V max, does not).
* Each board has its own E12 buck converter VBAT -> 5 V; the Blue Pill / DevKit regulators make 3.3 V.
* TD-8125MG servos: 6 V from their own E13 XL4015 CC/CV buck on each leg (CV 6.0 V, CC limit ~3 A; the servo draws
  2-3 A at stall), with a 1000 µF capacitor (H65) at the servo; signal at 3.3 V.
* E11 L298N on each leg, next to its motor, from VBAT, **both channels in parallel on the one worm motor** (ST
  L298 datasheet: channel 1 with 4, channel 2 with 3). Short jumper wires on the module itself: OUT1+OUT4 -> motor wire 1,
  OUT2+OUT3 -> motor wire 2, IN1+IN4 (from PB12), IN2+IN3 (from PB13), ENA+ENB (from PA8, take both ENA / ENB jumpers off),
  SENSE A+SENSE B -> R5 0.5 ohm to GND. Each bridge carries half the motor current: the drop at stall (1.4 A) falls from
  ~3.2 V to ~2.5 V (the motor gets ~9.5 V instead of ~8.8 V), half the heat per bridge, ~3 A available. Never pair OUT1
  with OUT3 (or IN1 with IN3): that shorts the bridges the first time the motor runs; check the jumpers with a meter.
  The PCB and the firmware do not change (J5 still carries IN1 / IN2 / ENA, J6 VBAT / GND / SENSE).
  Two checks on the module itself: (1) SENSE A / SENSE B: on modules without SENSE jumpers both pins are tied to GND by a
  PCB trace: cut it, or the current reading is always 0 (R5 on the leg board must be the only path to GND). (2) Logic
  5 V: leave the module's 5V-EN jumper fitted; its 78M05 makes the 5 V logic supply from the battery (35 V max, ~0.4 W at
  16.8 V) and its 5 V screw terminal then stays unconnected.
* **L298N input pull-downs: 3 × 10 k (H66) per leg**, on the leg board at J5: R8 PWM (ENA), R9 IN1, R10 IN2, each to
  GND. While a Blue Pill boots, resets, crashes or is being flashed its pins
  float, and the L298N can read a floating input as "on" (the ENA / ENB jumpers that used to hold ENA are off for parallel
  mode): with the pull-downs the motor is off whenever the Blue Pill is not actively driving it. 10 k is light enough for
  the Blue Pill to drive (0.33 mA at 3.3 V) and well inside the L298N's logic thresholds (low below 1.5 V).
* Motor voltage safety (4S pack): the manufacturer's data (Xinhe 4632-370 listing) gives no maximum voltage, only 6 / 12 /
  24 V windings; ours are 12 V. The PWM cap keeps the average at 12 V, which is what heats the winding; single faults are
  covered: a missing cap -> ~14.3 V at the motor, caught by the NTC (DRV-140) and the current sense; lost CAN -> the leg's
  50 ms watchdog stops the motor; a resetting Blue Pill -> the pull-downs above.

## CAN bus
* 1 Mbit/s (bus under 2 m). 120 ohm termination only at the two ends (body board and the H2 leg board): most
  SN65HVD230 modules have the resistor fitted, so remove it (or cut its jumper) on the H1 board in the middle.
* Main loop 500 Hz: per tick one command to each leg and one fast status back: ~4 frames per 2 ms, about 25 % bus load.
* Leg watchdog: no command for 50 ms -> motor off (the worm holds the robot), servo pulses keep their last value.

| ID | From -> to | Rate | Data (little-endian) | HAL call it serves |
|---|---|---|---|---|
| `0x110` / `0x120` | main -> H1 / H2 | 500 Hz | int16 duty (x 1/10000), uint16 servo us (0 = limp), uint8 seq | `set_drive`, `set_servo_us` |
| `0x190` / `0x1A0` | H1 / H2 -> main | 500 Hz | int32 encoder counts, uint16 motor mA, uint8 switch bits (0 deg, 90 deg), uint8 seq | `drive_encoder`, `motor_current_a`, `swivel_switch` |
| `0x290` / `0x2A0` | H1 / H2 -> main | 50 Hz | uint16 49E A mV, uint16 49E B mV, int16 motor temp (x 0.1 C), uint16 node 5 V rail mV | `hall_v`, `motor_temp_c` |
| `0x710` / `0x720` | H1 / H2 -> main | 2 Hz | heartbeat: firmware version, uptime, error flags | `node_ok` (BUS-501 when missing) |

## Leg node: E08 STM32F103C8T6 "Blue Pill" pin map

| Pin | Function | Notes |
|---|---|---|
| PB8 / PB9 | CAN RX / TX (remapped) -> E09 | frees PA11 / PA12 (USB); CAN and USB cannot run together on the F103. Never plug the Blue Pill's micro-USB in while the leg board powers it (its USB 5 V joins the 5V pin): flash it with the ST-Link (SWD) |
| PB6 / PB7 | encoder A / B -> TIM4 encoder mode | 5 V tolerant: OK for a 5 V motor encoder; internal pull-ups on (an open-collector encoder needs them) |
| PA8 | motor PWM (TIM1 CH1) -> L298N ENA + ENB (paralleled) | 20 kHz |
| PB12 / PB13 | L298N IN1+IN4 / IN2+IN3 (paralleled) | direction |
| PA6 | servo pulse (TIM3 CH1, 50 Hz) | 500-2500 us |
| PA0 / PA1 | 49E IC A / IC B (ADC) | 49E powered from **5 V** (SEC SS49E datasheet: 4.5-6 V operation, specified at 5 V; output 0.86-4.21 V, 2.5 V at zero field). Each output through a 10 k / 20 k divider (x 2/3, so max 2.8 V: ADC pins take max 3.3 V) with 100 nF from the ADC pin to GND (about 240 Hz low-pass). Firmware multiplies by 1.5 and sends the sensor's own mV on CAN. 100 nF across each 49E's supply pins, at the sensor |
| PA2 | motor current (ADC) | L298N SENSE A + SENSE B joined (both bridges): replace the GND jumpers with one 0.5 ohm 2 W resistor (R5, ~1 W at stall), RC filter **10 k / 100 nF** (R6 / C3, 1 ms); it reads the whole motor current. The 10 k matters: if R5 ever goes open, SENSE rises towards the battery (16.8 V) and 1 k would push ~13 mA into PA2 (STM32 limit 5 mA per pin); 10 k keeps it to ~1.3 mA |
| PA3 | motor temperature (ADC) | 10 k NTC glued to the motor can + 10 k divider |
| PB14 / PB15 | A3144 0 deg / 90 deg | A3144 needs 4.5 V or more: power from 5 V; its open-collector output is pulled up to 3.3 V by the STM32's **internal** pull-up (~40 k, firmware `INPUT_PULLUP`: the leg board has no resistor for it). If the lines pick up noise from the motor, add 10 k from each to 3.3 V at the P09 sensor head |
| PB10 | node ID strap (JP1) | GND = H1, open = H2 (same firmware on both); open reads high through the internal pull-up |
| PA13 / PA14 | SWD (ST-Link, H62) | programming and debugging |
| PC13 | on-board LED | status blink |

## Body / main controller: E07 ESP32-S3-DevKitC-1 N16R8 pin map

GPIO 35-37 are used by the N16R8's PSRAM and GPIO 0 / 3 / 45 / 46 are strapping pins: none of them is used. Every pin used
is on the board's left header row (J1), in the order the parts sit round the body board (`pcb/body_board/body_board.py`), so
its single copper layer routes with one wire link.

| GPIO | Function | Notes |
|---|---|---|
| 13 / 14 | CAN TX / RX (TWAI) -> E09 | |
| 17 / 18 / 9 | fork stepper DIR / STEP / ENABLE | E14 TMC2209 V2.0 (MT0266); its direction is the reverse of a DRV8825 / A4988. ENABLE has a 10 k pull-up on the board (R2): the driver stays off while the ESP32 boots |
| 8 | TMC2209 single-wire UART (PDN_UART) | through 1 kΩ (R1): the ESP32 sets the motor current (run / low hold current) and reads status (over-temperature, short, open coil) |
| 16 | TMC2209 DIAG | StallGuard stall output: a jammed fork / lost steps raise FRK-402 at once. A jumper wire from the module's DIAG pin to the board's JP2 |
| 6 / 5 | fork home / reach switch (KW4-3Z-3) | internal pull-up, debounced in software |
| 15 / 7 | HX711 DOUT / SCK | E06 |
| 10 | supply voltage (ADC1) | divider 100 k / 15 k + 100 nF: 16.8 V -> 2.2 V (17.2 V -> 2.25 V) |
| 4 | ENABLE button | must be pressed to start motion from the radio link |
| 19 / 20 | native USB (USB-C "USB" port) | wired diagnostic port + firmware upload |
| on-board RGB LED | robot state: green OK, amber warning, red fault | |

## Diagnostic link (laptop)
* **Wireless:** E10 ESP32-C3 SuperMini in the laptop's USB port, ESP-NOW to the main board. Up to tens of metres indoors.
* **Wired:** USB-C cable to the main board's native USB port.
* Both appear as a serial port on the laptop and carry the same messages: commands (`REPORT`, `SELFTEST`, `CALIBRATE`,
  `CLEAR`, tasks) and the report JSON (schema `racklift5.diag/1`, `sim3d/src/control/diag.hpp`), which the laptop tool
  writes to `sim/build/diag/report.json` for the dashboard's Diagnostics page.

## Sensor head PCBs (P08 / P09)
Two tiny single-sided boards (same toner flow as the leg board; PCB page, `pixi run pcb-p08` / `pcb-p09`), each with a
JST-XH 4 that takes a straight cable to the leg board (P08 -> J8, P09 -> J9):
* **P08 sensor PCB** (18.5 × 23.6 mm) under the P08 bracket's tip: the two 49E lie flat on its copper side, branded face
  down to the crossing magnet (1 mm, as before), legs spread to 2.54 mm and lap-soldered onto pads (no holes); socket and
  2 × 100 nF on top. Held by one M2 × 6 **brass/nylon** screw (H68) up into the tip. Fully routed, no wire links.
* **P09 sensor PCB** (L-shaped, 15 × 51.5 mm) glued (H69) under P04 where the printed P09 bridge was (P09 is retired): the
  A3144s at 0 deg / 90 deg lie flat on its copper side the same way; its outline follows the only space left free by the
  swivel sweep. Its foot sits only 1.4 mm under the leg hood (P10), so nothing stands on top: the cable's 4 wires and the
  one 100 nF lap-solder onto copper-side pads, the cable leaves downward (hot-glue strain relief), and the JST-XH plug is
  on the cable's other end, for the leg board's J9. Hand-routed with **one wire link** (+5V over GND), an insulated wire on the copper side (the board's
  top is pressed against P04 there).
* Both boards and every part on them were checked against the CAD: P09 over the whole 0-90 deg swivel (every 5 deg),
  P08 in all four legs poses; `pixi run build-legs` checks them on every build.

## Mixed voltages: risks and bring-up
Five supplies meet on each leg board: VBAT 13.2-16.8 V (L298N, bucks), 12 V-rated motor (PWM-capped), 6 V servo,
5 V sensors / encoder / Blue Pill input, 3.3 V logic and ADC. What can go wrong between them, and what covers it:

| Risk | What happens | Covered by |
|---|---|---|
| A buck module arrives set to some other voltage (they ship at random settings) | VBAT-level volts on the 5 V or 6 V rail: Blue Pill, sensors, CAN module or servo die at first power | **set E12 to 5.0 V and E13 to 6.0 V (CC ~3 A) with a meter, unloaded, before wiring them to J3 / J4** |
| A buck wired IN / OUT swapped at J3 / J4 | VBAT straight onto +5V / +6V | silkscreen pin order on J3 / J4 (VBAT G 5V / 6V); check with a meter before the first power-up |
| R5 cracks open (hot 2 W part) | SENSE rises towards VBAT | R6 = 10 k: at most ~1.3 mA into PA2 (limit 5 mA) |
| 5 V signal on a 3.3 V pin | ADC pins PA0-PA3 are **not** 5 V tolerant | the 49E outputs reach them only through the 10 k / 20 k dividers; every 5 V digital signal (encoder PB6 / PB7, A3144 PB14 / PB15, strap PB10) is on a 5 V-tolerant (FT) pin |
| Blue Pill resets / is flashed | floating L298N inputs could start the motor | R8-R10 pull-downs |
| Micro-USB plugged in while the board is powered | the PC's 5 V and the buck's 5 V fight | flash with the ST-Link only; never USB on a powered leg |
| Worm motor stalls (end stop, jam) | the L298N has no current limit: ~1.4 A until something heats | firmware: current sense (R5) + encoder not moving -> stop; NTC on the can (DRV-140); the worm holds the robot with the motor off |
| Motor current in the shared GND | a few mV offset on the ADC grounds | wide GND fill and tracks; RC filters (C1-C4); keep the L298N's GND wire short and thick and never return motor current through a sensor connector |
| Ground shift between body and legs (motor current in the bus GND wire) | CAN levels move together with it | the SN65HVD230 takes -2 .. +7 V common mode; 4S halves the current (same power) |
| Regeneration (motor slowed by the bridge) | current flows back into VBAT | the worm self-locks, so little energy comes back; the battery absorbs it. On the bench supply (it cannot sink current) keep its current limit set and a 100 uF+ capacitor across VBAT |
| A 16 V capacitor on VBAT | it fails at 16.8 V + spikes | every capacitor on VBAT is 25 V or more (module input caps, 100 uF 35 V at the TMC2209); the only 16 V part (C5, 1000 uF) is on +6V |
| 3.3 V servo signal into a 6 V servo | some servos read 3.3 V marginally (twitching) | TD-8125MG reads 3.3 V; if it ever twitches, add a 74HCT-type buffer powered from 5 V |

**First power-up, per leg board:** bench supply (H64) at 15 V, current limit 0.3 A, no modules plugged. (1) Check VBAT at
J1 / J3 / J4 / J6 and that +5V / +6V read 0 V. (2) Wire E12 (already set to 5.0 V): +5V at J7 / J8 / J9 pin 1 = 5.0 V,
current < 50 mA. (3) Plug in the Blue Pill, then the CAN module: 3V3 on U2 pin 1. (4) Wire E13 (set to 6.0 V), then the
servo. (5) L298N with its 5 jumper wires checked with a meter, current limit 1 A, motor last. Only then the battery.

## Next steps
1. Prototype on perfboard with the modules; firmware for the leg node (CAN, encoder, PWM, ADC) and the main board
   (a `control::Hal` over CAN, the controller from `sim3d/src/control/`).
2. Laptop tool (serial <-> report.json) tested against the sim pretending to be the robot.
3. 2-layer carrier PCBs (KiCad) for the leg and body boards once the prototype works.

## Open questions
* The supply: **4S** pack decided (4S2P 18650 proposed, ~5 Ah) with a 4S balanced BMS (not bought yet). Charger: the owned
  8 A CC/CV buck (H63) set to CV 16.4 V (4.1 V a cell) / CC 2.0 A, fed from a 24 V adapter (a buck needs ~2 V above its
  output: 19 V is too tight). Bench bring-up runs from the owned 20 A CC/CV buck (H64) at ~15 V with a ~3 A current limit.
* Forklift stepper driver: decided, E14 TMC2209 V2.0 (silent, software current, stall detection, low hold current).
* The leg motors ran above their rated force with one L298N channel (sim-check WARN): now both channels run in parallel
  (~0.7 V more at the motor at stall). A DRV8871-class driver would still cut the remaining ~1.7 V bridge loss.
* Already bought and not used in this design: TB6612FNG x3 (1.2 A continuous: too weak for the worm motors' ~1.4 A
  stall), the PCA9665 / PCA9685 board (part number unconfirmed; the Blue Pills drive the servos directly).
