# Body board REV O6: findings that the code must follow

Every rule found while checking the REV O6 body board (DRC, power and copper checks, datasheet test, heat and current maps,
simulations, review rounds). Each line says where it lives in the code and whether it is done. The controller is
`sim3d/src/control/` (the firmware builds the same library); limits are in `control/config.hpp`.

## Done in the controller (tested by `pixi run sim-test`)

| Finding | Rule | Code | Test |
|---|---|---|---|
| Stepper at 1.7 A overheats the TMC2209 (about 162 C, shutdown 143 C) | Coil current 1.0 A run / 0.5 A hold; never above 1.2 A whatever the config says | `ForkConfig::run_current_a`, `max_current_a`; set at start-up through `Hal::fork_set_current` | test 15 |
| XL4015 switch-on overshoot (6.2-6.8 V simulated with C_6FF) | No servo pulse for the first `startup_hold_s` = 1 s after power-up | `Config::startup_hold_s`; swivel and CalServo wait on `swivel_ready_t_` | test 15 |
| PCA9685 / MCP23017 are not reset with the ESP32 | First thing at power-up: motors stopped, servos limp (pulses off), then the stepper current | `Controller::Controller` | test 15 |
| Both servos jammed: about 6 A on the 5 A 6 V supply, D2 heads for about 194 C | Jam (P09 switch not reached) -> back off, servos limp, next swivel after 30 s; STOP during a swivel releases the servos | `Step::Swivel`, `release_servos`, `SwivelConfig::jam_cooldown_s` (SWV-201) | tests 10-12 |
| BMS cuts at about 12 V, mid-swivel would leave the robot stuck | Below 13.2 V (3 s average): finish the job, put the load down, park, refuse jobs until 14.0 V | `battery_low_v`, `battery_ok_v` (PWR-602) | tests 13-14 |

Note: in a solid jam the servos push for about 2.8 s in total (test 11) before they are released. The heat map gives D2
about 84 C after 2 s and 94 C after 5 s of a double jam (datasheet limit 150 C, the controller uses 125 C), so this is inside the margin.

## Done in the controller (part 2: REV O6 HAL, virtual thermal sensor, TMC2209 UART)

All REV O6 board differences are now implemented in `sim3d/src/control/` and modeled in `sim3d/src/sim/`:

| Finding | Implemented in | Test |
|---|---|---|
| DRV8871 has no current output | `ThermalEstimator::estimate_motor_current_a()` + `Hal::motor_current_a()` returns `-1` on REV O6; encoder-based stall (`DRV-101`) & self-test (`DRV-104`) | test 16 |
| No NTC on the motors | `ThermalEstimator::motor_c()` feeds `DRV-140` when `Hal::motor_temp_c() < 0` | test 16 |
| TMC2209 UART temperature flags (120 / 143 / 150 / 157 C + StallGuard) | `Hal::tmc_status()`, `sim::Tmc2209`, `FRK-410` (120 C warning), `FRK-411` (143 C fork stop), `FRK-412` (StallGuard), shown on DEVICES / DIAG tabs | test 17 + `sim_tests` |
| Board heat: no temperature sensors on REV O6 | `control::ThermalEstimator` (`thermal_estimator.hpp/.cpp`) implements the 14 × 12 matrix from `docs/hardware/thermal_estimator.md`; `BRD-610` cooling pause & `BRD-611` over-limit fault | test 16 |
| 6 V at 4 A continuous, no heatsinks: D2 129 C (rated 150 C), L2 97 C (rated 100 C), C_6IN4 88 C (X5R, rated 85 C) | Covered by `ThermalEstimator` (`P_D2` tracked continuously with 15 C warning margin) | test 16 |
| One ESP32, no CAN bus | `BusDevice` (`DevPca9685`, `DevMcp23017`, `DevTmc2209`); `BUS-501` reports I²C / UART chips | test 18 + `sim_tests` |

## Firmware (ESP32), not in the shared controller

| Finding | Rule |
|---|---|
| R4 option (15k instead of 20k) | Battery voltage = ADC volts x (100k + R4) / R4; use the value actually fitted |
| HX711 at 10 readings/s | Average with the motors stopped for weighing; 2-4 samples for overload checks while lifting |
| ENABLE button on J12 (BTN_EN, through the MCP23017) | Robot powers up idle; a press enables motion, another press stops; after a reset or a fault it waits for a new press |
| BZ1 pads = GPIO5 through 220 R | Optional signal for the future fan board when the buzzer is not fitted |

## Wiring and the first power-up (not code)

- 10 A fuse, pre-charge push button + 10 ohm 5 W across the main switch (TMC2209 wants VBAT to rise slower than 1 V/us),
  red emergency-stop button in the battery lead, a battery plug that fits one way only (XT60).
- First power-up: servos and legs unplugged, 15 V bench supply at 0.3 A limit, check 5.1 V, 6.1 V, 3.3 V, measure the 6 V
  rail at switch-on; R_6VH 36k (5.75 V) if the spike goes over about 7 V.
- Bench-test whether the TD-8125MG goes limp when its pulses stop (if it holds, REV P needs a switch on the servo power).
- The A3144 end-stop switches (E04) are needed for jam detection: still to buy.

## Whole system: all boards + cables as one circuit (`pcb/system_power.py`, `docs/hardware/system_power.md`)

The body board, both leg hubs, the P08 / P09 sensor heads, the 14-pin umbilicals, servo leads, motor wires and sensor cables
are solved together on their real copper and cable lengths (every net, signal lines included).

| Finding | Rule / where |
|---|---|
| Real loop resistances: servo 6 V loop about 0.20 ohm, motor loop about 0.14 ohm (the power model guessed 0.12 / 0.10) | `sim3d/config/robot.json` `servo_path_ohm` / `motor_path_ohm` now use them; `pixi run power`: lowest servo plug 5.60 V, 176 jobs, no faults |
| Part limits differed between the power run and the board heat map | All limits now come from the PDFs: `docs/hardware/datasheet_notes.json` (dashboard Datasheets page, `pixi run datasheets`). TMC2209 143 C, XL4015 / TPS54302 125 C, DRV8871 / SS54B / AP2112K 150 C, inductors 100 C (was 105), CH340C 70 C (was 85). `ThermalEstimator` keeps D2 and U_LDO at 125 C on purpose |
| A jammed servo puts 3.0 A through umbilical pin 9 and the servo plug: the JST-XH rating (3 A with 22 AWG) | Crimp pins 9, 10, 12 (servo 6 V and its grounds) with 22 AWG wire; the jam release (about 2.8 s) keeps it brief |
| Servo voltage at the plug: 6.03 V normal, 5.53 V with both servos jammed (min 4.8 V) | OK; most of the drop is the body board's shared 6 V trunk and the servo's own lead |
| Sensor 5 V at the 49E / A3144 / encoder: about 5.07 V (min 4.5 V) | OK |
| Leg hub (1 layer, home etched) warms to about 34 C with both servos jammed; P08 / P09 carry microwatts | OK; a thinner lab copper (18 um) roughly doubles the leg hub's rise, still fine |
| `cad/build_wire_harness.py` labels the upper body plug "J9 H1" but the board has J8 = H1, J9 = H2 | Fix the label; wire by the board (J8 -> H1 upper leg hub, J9 -> H2) |
