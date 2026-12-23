# Body board REV O4: the version to order

REV O3 + 8 vias where the 6 V servo rail changes layer (`add_6v_vias.py`): on O3 one 0.3 mm via carried all of it.
Same parts, positions and connections as O3. History: O -> O2 (7 capacitors moved) -> O3 (load cell filter) -> O4.

Tests (loads are estimates; nothing has been measured on a real board):
- DRC 0 errors, 0 unconnected; `pcb/power_check.py` 33/33. That check counts vias as wide, so it can't see an overloaded via: use `copper_test.py ir`.
- `pinout_test.py` (KiCad Python): each chip pin against KiCad's symbol library. `pads_json.py`: pads -> json for the next ones.
- `gerber_test.py`: opens / shorts on the exported Gerbers. `copper_test.py ir|heat`: voltage drop, via current, temperature.
- `converter_sim.py`: 6 V and 5 V converters, battery plug-in. `make_plots.py` -> `plots/` (shown on the dashboard's Circuit page).

Firmware must do: switch a servo off if it does not reach its position in about 2 s, and never leave both jammed.

Start-up and tolerances (`tolerance_test.py`):
- R_PD15 is 2.2k, not 10k: it holds the H2 motor input below the DRV8871's guaranteed low (0.5 V) while GPIO15's pull-up is on.
- The PCA9685 and MCP23017 are not reset with the ESP32. The first thing the firmware does must be: all servo pulses off, then
  the stepper driver off (MCP23017 GPB3 high), and only then anything else.
- `fault_sim.py`: reversed battery, USB only, USB + battery. `erc_test.py`: rule check with KiCad's pin types. Its one hit
  (CH340C V3 tied to +3V3) is intended: the CH340C runs from 3.3 V, and then V3 is joined to VCC.
- Never swap the battery backwards while the board is still charged: about 145 A for a moment in the simulation.
