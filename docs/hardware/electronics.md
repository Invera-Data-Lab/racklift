# RackLift5 electronics: body board REV O, passive leg hubs, diagnostic link

Current design (2026-12-23): **one 2-layer SMD body board** (`pcb/body_board/body_board.py`, REV O, assembled by Seeed
Fusion PCBA) does all the electronics; each leg has a **passive leg hub** (`pcb/leg_hub/leg_hub.py`) that only fans one
14-pin cable out to the leg's devices. No CAN bus, no leg microcontrollers, no plug-in modules. The dashboard's **PCB**
page shows every board (3D, copper, schematic, checks, files) and its **Circuit** page the block diagram
(`docs/hardware/circuit.json`). Bought parts: `docs/SHOPPING_LIST.md`.

The earlier plan (ESP32-S3 + CAN to a Blue Pill board on each leg, `pcb/leg_board`) is replaced; its board files stay
in the repo but are not the robot's electronics any more.

## Architecture

```
 laptop ── USB ── E10 ESP32-C3 dongle ~~~~ ESP-NOW radio ~~~~┐
 laptop ── USB-C (wired diagnostic port + firmware upload) ───┤
                                                              ▼
   BODY BOARD REV O (99 x 96 mm, 2-layer, top-side SMD, Seeed PCBA)
     ESP32-WROOM-32E  ── I2C ── PCA9685 (servo PWM, 0x40) · MCP23017 (switches / A3144 / TMC EN+DIAG, 0x20)
     2x DRV8871 (H1 / H2 worm motors, 20 kHz)   TMC2209 (fork stepper, UART)   HX711 (load cell)
     XL4015 6 V 5 A (servos) · TPS54302 5 V 3 A · AP2112K 3.3 V · AO4407A reverse-polarity FET + SMBJ18A
        │ J8 (H1)                                      │ J9 (H2)        14-pin JST-XH umbilical each
        ▼                                              ▼
   LEG HUB (passive)                              LEG HUB (passive)
     P08 2x 49E · P09 2x A3144 · E01 encoder         (same board)
     E02 servo (+1000 uF) · E01 worm motor
```

* **Why one board.** The controller in `sim3d/src/control/` runs on the ESP32 unchanged; every per-leg device of
  `control::Hal` is wired straight to the body board through its leg's umbilical, so there is no second firmware, no bus
  and no node ID. Each swivel only flexes one 14-wire cable (0-90 deg loop, no slip ring).
* **The laptop keeps its own Wi-Fi.** Wireless diagnostics use ESP-NOW (no router, no pairing) between the body board and
  a USB dongle; the laptop sees it as a serial port. The USB-C on the board is the wired fallback and upload port.
* **Control never waits on the link.** The laptop sends whole tasks; manual jogging stops if no message arrives for 0.5 s.

## Power
* **Battery:** 4S Li-ion (13.2-16.8 V) through F1 10 A fuse + main switch into **J1** (3.5 mm screw terminal, H71).
* **J1 -> AO4407A P-FET** (reverse-polarity, bi-directional so motor back-EMF returns to the battery; BZT52C10 clamps its
  gate) **-> VBAT**, SMBJ18A TVS, 220 uF bulk at the FET, at the motor drivers (C_MOT) and at the TMC2209 (C1).
* **+6V (servos):** XL4015 5 A buck, 2x 22 uF at its input, 22 uH, SS54 catch diode, 220 uF + 22 uF out. Rated ~4 A
  continuous by its inductor (CDRH127 4.7 A).
* **+5V (sensors, encoders, logic input):** TPS54302 3 A synchronous buck (5.10 V, 44 uF out + 75 pF feed-forward).
* **+3V3:** AP2112K-3.3 (0.25 V dropout) from V5_LOGIC = +5V or USB VBUS through SS54 diodes, so laptop USB alone runs the
  ESP32 (not the motors or leg sensors) and never fights the buck.
* **Copper:** VBAT >= 1.2 mm to both DRV8871, >= 0.9 mm to the TMC2209 / TPS54302, a pour at the XL4015; motors 1.0 mm,
  +6V 1.4 mm; GND poured on both layers with power-pad and stitching vias (`pcb/power_finish.py`, checked by
  `pcb/power_check.py`).

## Body board: ESP32-WROOM-32E pin map
All ADC inputs are on ADC1 (readable with the radio on). IO12 (strapping: must be low at reset) is the only free GPIO;
spare I/O: MCP23017 GPB1 / GPB4 / GPB5 / GPB6 (GPA7 / GPB7 output only) and PCA9685 LED2-LED15.

| GPIO (module pin) | Function | Notes |
|---|---|---|
| IO36 (4) | battery voltage | 100 k / 20 k + 100 nF: 16.8 V -> 2.8 V |
| IO39 / IO34 (5 / 6) | H1 49E A / B | 10 k / 20 k divider + 100 nF (49E at 5 V) |
| IO35 / IO32 (7 / 8) | H2 49E A / B | same |
| IO33 / IO25 (9 / 10) | HX711 DOUT / SCK | load cell straight on J5 (E+ 3V3, E-, A+, A-) |
| IO26 / IO27 (11 / 12) | H1 encoder A / B | 2.2 k series + 20 k pull-up + BAT54S clamp (3.3 V / 5 V encoders); PCNT |
| IO14 / IO13 (13 / 16) | H2 encoder A / B | same |
| IO18 / IO4 (30 / 26) | H1 DRV8871 IN1 / IN2 | 20 kHz LEDC; ILIM 24 k = 2.67 A (under the 3 A JST-XH pin) |
| IO2 / IO15 (24 / 23) | H2 DRV8871 IN1 / IN2 | R_PD15 10 k holds IN2 low while GPIO15's strap pull-up is on (reset, flashing) |
| IO19 / IO23 (31 / 37) | TMC2209 STEP / DIR | |
| IO17 / IO16 (28 / 27) | TMC2209 UART TX (1 k) / RX | single-wire PDN_UART, address 0; EN pulled up (off at boot), EN + DIAG on the MCP23017 |
| IO21 / IO22 (33 / 36) | I2C SDA / SCL | 2.2 k pull-ups: PCA9685 0x40, MCP23017 0x20 |
| IO5 (29) | buzzer | MLT-9018 piezo through 220 R (10 k pull-up keeps the strap high) |
| IO0 (25), EN (3) | BOOT / RESET | buttons + CH340C DTR/RTS auto-program transistors |
| RXD0 / TXD0 (34 / 35) | USB serial | CH340C, USB-C with USBLC6-2SC6 ESD |

TMC2209 current: 0.11 R 0.5 W sense resistors, VREF 1.65 V. With `I_scale_analog` at its reset default (1) the driver is
capped at ~1.17 A RMS: set it to 0 in firmware to give the 17HS4401 its 1.7 A. MCP23017: GPA0-3 = H1 / H2 A3144 0 deg /
90 deg (10 k pull-ups), GPA4-6 = fork home, fork reach, ENABLE button (to GND, internal pull-ups), GPB0 = status LED.

## Umbilical (J8 = H1, J9 = H2) and leg hub
14-pin JST-XH (B14B-XH-A, H72), the same order on the body board and the leg hub's J1:

| Pin | Signal | Pin | Signal |
|---|---|---|---|
| 1 | +5V | 8 | A3144 90 deg |
| 2 | GND (sensors) | 9 | +6V (servo) |
| 3 | 49E A | 10 | GND (servo / power) |
| 4 | 49E B | 11 | servo PWM (220 R) |
| 5 | encoder A | 12 | GND (servo / power) |
| 6 | encoder B | 13 | motor + |
| 7 | A3144 0 deg | 14 | motor - |

The sensors return on pin 2 and the servo on pins 10 / 12, so servo current does not shift the 49E readings. The leg hub
fans out: J2 P08 (5V, GND, 49A, 49B), J3 P09 (5V, GND, S90, S0), J4 encoder, J5 servo (+ 1000 uF), J6 motor.

## Ordering the body board (Seeed Fusion PCBA, 2 boards)
`pixi run pcb-body` exports everything to `sim/build/pcb/body_board/`: `body_board_gerbers.zip` (copper, mask,
silkscreen both sides, paste, drill), `body_board_REV_O_bom.csv` (part numbers from `MPN` in the board file, one line per
part) and `body_board_REV_O_cpl.csv` (pick-and-place). The six through-hole connectors (J1, J4, J5, J8, J9, J12) are DNP:
solder them yourself. Every part was checked against its datasheet and is in Seeed's Open Parts Library. Before paying:
check part rotations in Seeed's assembly viewer and whether your account shows a PCBA coupon.

Checks every board must pass before an order: KiCad DRC 0 errors / 0 unconnected at the board's own clearance, and
`pcb/power_check.py` (narrowest copper feeding each power pin, buck loops, decoupling distances) without a LOW / FAR line
other than the TMC2209 VS pin 22 (0.65 mm; pin 28, joined inside the chip, gets 0.9 mm).

## Diagnostic link (laptop)
* **Wireless:** E10 ESP32-C3 SuperMini in the laptop's USB port, ESP-NOW to the body board. Up to tens of metres indoors.
* **Wired:** USB-C cable to the body board (CH340C serial).
* Both appear as a serial port on the laptop and carry the same messages: commands (`REPORT`, `SELFTEST`, `CALIBRATE`,
  `CLEAR`, tasks) and the report JSON (schema `racklift5.diag/1`, `sim3d/src/control/diag.hpp`), which the laptop tool
  writes to `sim/build/diag/report.json` for the dashboard's Diagnostics page.

## Sensor head PCBs (P08 / P09)
Two tiny single-sided boards (toner flow; PCB page, `pixi run pcb-p08` / `pcb-p09`), each with a 4-wire cable to its
leg hub (P08 -> J2, P09 -> J3):
* **P08 sensor PCB** (18.5 × 23.6 mm) under the P08 bracket's tip: the two 49E lie flat on its copper side, branded face
  down to the crossing magnet (1 mm), legs spread to 2.54 mm and lap-soldered onto pads; socket and 2 × 100 nF on top.
  Held by one M2 × 6 **brass/nylon** screw (H68) up into the tip. Fully routed, no wire links.
* **P09 sensor PCB** (L-shaped, 15 × 51.5 mm) glued (H69) under P04: the A3144s at 0 deg / 90 deg lie flat on its copper
  side; its outline follows the only space left free by the swivel sweep. Its foot sits 1.4 mm under the leg hood (P10),
  so the cable's 4 wires and the 100 nF lap-solder onto copper-side pads and the cable leaves downward. One wire link.
* Both boards were checked against the CAD (P09 over the whole 0-90 deg swivel); `pixi run build-legs` checks them.

## Mixed voltages: risks and bring-up
| Risk | What happens | Covered by |
|---|---|---|
| Battery connected backwards | everything on VBAT reversed | AO4407A reverse-polarity FET (off when reversed) |
| Spikes on VBAT (motor switching, hot-plug) | drivers / bucks over their maximum | SMBJ18A (29 V clamp, under the TMC2209's 32 V / TPS54302's 30 V absolute maximum); 220 uF at the FET, drivers and TMC2209 |
| 5 V sensor signals on 3.3 V pins | ESP32 pins are not 5 V tolerant | 49E through 10 k / 20 k dividers; encoders through 2.2 k + BAT54S clamps; A3144 open collector pulled up to 3.3 V |
| ESP32 resets / is flashed | floating driver inputs could move the robot | DRV8871 inputs have 100 k pull-downs + R_PD15 on GPIO15; TMC2209 EN pulled up (off) |
| Laptop USB while the battery is on | USB 5 V and the buck fight | SS54 OR-ing into V5_LOGIC; USB only feeds the 3.3 V logic |
| Worm motor stall | ~1.4 A in the motor until something heats | DRV8871 current limit 2.67 A + thermal shutdown; firmware: encoder not moving -> stop |
| Servo current in the sensor ground | 49E readings shift | separate sensor GND (pin 2) and servo GND (pins 10 / 12) in each umbilical; 100 nF on the ADC inputs |
| 3.3 V servo signal into a 6 V servo | marginal for some servos | TD-8125MG reads 3.3 V; 220 R series resistor protects the PCA9685 |

**First power-up:** bench supply (H64) at 15 V, current limit 0.3 A, no umbilicals plugged. (1) Check +5V = 5.1 V,
+6V = 6.1 V, +3V3 = 3.3 V. (2) USB-C: the CH340C appears, flash the firmware. (3) One leg hub at a time, current limit
1 A, motor last. Only then the battery.

## Open questions
* **Battery:** the R42 box fits **4S1P** (four flat-top 18650, lying 2 × 2) with a 4S 20 A BMS on top, not 4S2P; 4S1P needs
  high-drain cells (>= 10 A: 25R / HG2 / VTC6). Charger: H63 set to CV 16.4 V / CC 2.0 A from a 24 V adapter.
* **CAD:** the robot model still carries the earlier plug-in modules (`cad/build_pcb_mounts.py`: ESP32 DevKit, HW-093
  L298N, WCMCU-2317); the body board REV O and the leg hubs still need their mounts in the CAD.
