# Body board REV O2: 2-layer REV O with 7 capacitors moved next to their chips

Same circuit, parts, size and connectors as REV O (commit 0632ba0, `pcb/body_board/`), printed "rev O2".
- `move_caps.py`: makes this board from the REV O file (KiCad Python): new capacitor positions and the re-routed tracks.
- `cap_paths.py`: routed copper length from each capacitor to its chip pin -> json (`p_old.json` / `p_new.json`).
- `sim_ripple.py <folder with both json files>`: ngspice comparison. The chip currents are estimates, so use it to compare
  layouts, not to predict exact millivolts.

Moved: C_CP, C_VCP, C_5VO, C_TIO (TMC2209), C7 (HX711), C5 (MCP23017), C_LDO2 (3.3 V regulator).
The power input, bucks and motor drivers are not changed. JLCPCB files: `sim/build/pcb/jlc_order_REV_O2/`.
