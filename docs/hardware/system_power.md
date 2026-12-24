# All boards + cables as one circuit (REV O6 body board, leg hub REV D, P08 / P09 REV A)

Made by `pcb/system_power.py` from the real copper of every board (`pcb/copper_solver.py`), the cable lengths of
`cad/build_wire_harness.py` and the assumptions below. Estimates: check against the real robot.

Assumptions: wire gauges {'umbilical': 24, 'servo_lead': 22, 'motor': 20, 'sensor': 26} AWG, contacts {'xh': 0.01, 'jr': 0.02, 'kf': 0.005} ohm each, pin ratings {'xh': 3.0, 'jr': 3.0, 'kf': 8.0} A, 6 V rail 6.125 V, 5 V rail 5.1 V.

| scenario | leg | servo A | servo V (min 4.8) | servo loop mOhm | motor A | motor loop mOhm | 49E 5 V (min 4.5) | XH pin 9 A (3 A rating) |
|---|---|---|---|---|---|---|---|---|
| Normal: 6 V 1 A, motors 0.6 A, stepper 1.0 A | H1 | 0.50 | 6.03 | 188 | 0.60 | 130 | 5.075 | 0.50 |
| Normal: 6 V 1 A, motors 0.6 A, stepper 1.0 A | H2 | 0.50 | 6.03 | 195 | 0.60 | 136 | 5.077 | 0.50 |
| One servo jammed: 6 V 3 A, motors 1.0 A, stepper 1.2 A | H1 | 1.50 | 5.85 | 186 | 1.00 | 130 | 5.071 | 1.50 |
| One servo jammed: 6 V 3 A, motors 1.0 A, stepper 1.2 A | H2 | 1.50 | 5.83 | 194 | 1.00 | 136 | 5.073 | 1.50 |
| 6 V 4 A continuous | H1 | 2.00 | 5.75 | 185 | 1.00 | 130 | 5.071 | 2.00 |
| 6 V 4 A continuous | H2 | 2.00 | 5.74 | 194 | 1.00 | 136 | 5.073 | 2.00 |
| Stepper set to 1.7 A (don't): 6 V 1 A, motors 0.6 A | H1 | 0.50 | 6.03 | 188 | 0.60 | 130 | 5.075 | 0.50 |
| Stepper set to 1.7 A (don't): 6 V 1 A, motors 0.6 A | H2 | 0.50 | 6.03 | 195 | 0.60 | 136 | 5.077 | 0.50 |
| Both servos jammed: 6 V 6 A, motors stalled 1.4 A | H1 | 3.00 | 5.57 | 185 | 1.40 | 130 | 5.071 | 3.00 |
| Both servos jammed: 6 V 6 A, motors stalled 1.4 A | H2 | 3.00 | 5.54 | 194 | 1.40 | 136 | 5.073 | 3.00 |

Loop resistances for `sim3d/config/robot.json`: {'servo_path_ohm': 0.194, 'motor_path_ohm': 0.136}

Where the servo's 6 V goes, both servos jammed (worst leg):

- body +6V copper: 201 mV
- XH pin 9 contacts (2): 60 mV
- umbilical +6V wire: 55 mV
- leg hub +6V copper: 14 mV
- servo plug + lead (+): 97 mV
- servo lead + plug (-): 97 mV
- leg hub GND copper: 8 mV
- umbilical GND (3 wires) + contacts: 39 mV
- body GND copper: 9 mV
