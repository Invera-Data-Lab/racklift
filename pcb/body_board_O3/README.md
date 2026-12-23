# Body board REV O3: REV O2 + filtered 3.3 V for the load cell

Made from REV O2 by `add_filter.py`; printed "rev O3". New parts: RF1 10R and CF1 10uF (filter), C8 100nF (HX711 digital supply).
The filtered net `+3V3_LC` feeds only J5 pin 1 (E+) and HX711 pins 1 and 3 (with C7). Every other pad is wired as in REV O2.
`sim_filter.py` (ngspice): 400 kHz ripple at the HX711 analog pin is about 240 times smaller than on O2; that supply is 3.25 V.
Checks: DRC 0 errors, 0 unconnected; `pcb/power_check.py` 33/33 OK.
`pcb/body_board/body_board.py` still describes REV O, so do not run `pixi run pcb-body --regenerate` for this board.
