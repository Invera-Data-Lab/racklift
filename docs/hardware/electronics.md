# RackLift5 electronics: controllers, CAN bus, diagnostic link

Decided 2026-12-20 (see `docs/plans/calibration-diagnostics.md`, phase 5). Parts and where to buy: `docs/SHOPPING_LIST.md`
section 4 (E07-E13, H60-H62). Prices were checked on the shops' websites in December 2026: confirm stock before buying.

## Architecture

```
 laptop ── USB ── E10 ESP32-C3 dongle ~~~~ ESP-NOW radio ~~~~┐
 laptop ── USB-C cable (wired diagnostic port) ──────────────┤
                                                             ▼
                                  body: E07 ESP32-S3 (main controller)
                                  forklift stepper, fork switches, HX711 load cell, supply sense
                                        │ E09 SN65HVD230
             CAN 2.0, 1 Mbit/s, H60 cable: 12 V · GND · CAN-H · CAN-L (H/L twisted)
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
* 12 V supply (`supply_v()` in the HAL, PWR-601 below 11 V / above 13.8 V) feeds the bus cable.
* Each board has its own E12 buck converter 12 V -> 5 V; the Blue Pill / DevKit regulators make 3.3 V.
* TD-8125MG servos: 6 V from their own E13 buck converter on each leg (they draw up to ~2 A at stall); signal at 3.3 V.
* E11 L298N on each leg, next to its motor, from the 12 V line.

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
| PB8 / PB9 | CAN RX / TX (remapped) -> E09 | frees PA11 / PA12 (USB); CAN and USB cannot run together on the F103 |
| PB6 / PB7 | encoder A / B -> TIM4 encoder mode | 5 V tolerant: OK for a 5 V motor encoder |
| PA8 | motor PWM (TIM1 CH1) -> L298N ENA | 20 kHz |
| PB12 / PB13 | L298N IN1 / IN2 | direction |
| PA6 | servo pulse (TIM3 CH1, 50 Hz) | 500-2500 us |
| PA0 / PA1 | 49E IC A / IC B (ADC) | 49E powered from 3.3 V (ADC pins take max 3.3 V) |
| PA2 | motor current (ADC) | L298N SENSE pin: replace its GND jumper with a 0.5 ohm resistor, RC filter 1 k / 1 uF |
| PA3 | motor temperature (ADC) | 10 k NTC glued to the motor can + 10 k divider |
| PB14 / PB15 | A3144 0 deg / 90 deg | A3144 needs 4.5 V or more: power from 5 V, open-collector output pulled up to 3.3 V |
| PB10 | node ID strap | GND = H1, open = H2 (same firmware on both) |
| PA13 / PA14 | SWD (ST-Link, H62) | programming and debugging |
| PC13 | on-board LED | status blink |

## Body / main controller: E07 ESP32-S3-DevKitC-1 N16R8 pin map

GPIO 35-37 are used by the N16R8's PSRAM and GPIO 0 / 3 / 45 / 46 are strapping pins: none of them is used.

| GPIO | Function | Notes |
|---|---|---|
| 4 / 5 | CAN TX / RX (TWAI) -> E09 | |
| 6 / 7 / 15 | fork stepper STEP / DIR / ENABLE | stepper driver not chosen yet (the sim assumes an A4988-class driver at 12 V) |
| 16 / 17 | fork home / reach switch (KW4-3Z-3) | internal pull-up, debounced in software |
| 8 / 9 | HX711 DOUT / SCK | E06 |
| 1 | supply voltage (ADC1) | divider 100 k / 22 k: 13.8 V -> 2.5 V |
| 10 | ENABLE button | must be pressed to start motion from the radio link |
| 19 / 20 | native USB (USB-C "USB" port) | wired diagnostic port + firmware upload |
| on-board RGB LED | robot state: green OK, amber warning, red fault | |

## Diagnostic link (laptop)
* **Wireless:** E10 ESP32-C3 SuperMini in the laptop's USB port, ESP-NOW to the main board. Up to tens of metres indoors.
* **Wired:** USB-C cable to the main board's native USB port.
* Both appear as a serial port on the laptop and carry the same messages: commands (`REPORT`, `SELFTEST`, `CALIBRATE`,
  `CLEAR`, tasks) and the report JSON (schema `racklift5.diag/1`, `sim3d/src/control/diag.hpp`), which the laptop tool
  writes to `sim/build/diag/report.json` for the dashboard's Diagnostics page.

## Next steps
1. Prototype on perfboard with the modules; firmware for the leg node (CAN, encoder, PWM, ADC) and the main board
   (a `control::Hal` over CAN, the controller from `sim3d/src/control/`).
2. Laptop tool (serial <-> report.json) tested against the sim pretending to be the robot.
3. 2-layer carrier PCBs (KiCad) for the leg and body boards once the prototype works.

## Open questions
* Forklift stepper driver (A4988 / DRV8825 / TMC2208) and the 12 V supply (battery or tethered PSU).
* The leg motors run above their rated force with the L298N (sim-check WARN); a DRV8871-class driver on the carrier PCB
  would cut the 1.7 V bridge loss.
* Already bought and not used in this design: TB6612FNG x3 (1.2 A continuous: too weak for the worm motors' ~1.4 A
  stall), the PCA9665 / PCA9685 board (part number unconfirmed; the Blue Pills drive the servos directly).
