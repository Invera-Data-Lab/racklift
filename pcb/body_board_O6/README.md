# Body board REV O6: the version to order

REV O5 + parts the chip datasheets show and the board did not have (`add_datasheet_parts.py`):
R_LN / R_LP 100R + C_LC 100 nF (HX711 load cell input filter), INB+ / INB- grounded, C_TVM2 100 nF at the TMC2209's second VS pin.
- `datasheet_test.py`: is a part missing? 50 of 50 OK here; it finds 7 problems on O4. Add a line for every new chip.
- `slope_sim.py`: closing the main switch raises VBAT at 0.6-1.6 V/us; the TMC2209 datasheet wants under 1 V/us. Pre-charge the board
  through about 10 ohm first (off the board): 0.05 V/us, and the 60-100 A surge becomes about 2 A.
The other test scripts are in `../body_board_O4/`. JLCPCB files: `sim/build/pcb/jlc_order_REV_O6/`.
