"""Passive leg hub PCB: compact 2-layer zero-MCU breakout board mounted on each leg (H1 and H2).

What it is: a compact 2-layer passive board (`40 x 27 mm`) that terminates the single 14-pin JST-XH (B14B-XH-A, H72)
swivel cable from `body_board` (`J8` for H1, `J9` for H2) and fans out locally to all 5 leg devices:
  * J1 (`xh14`): 14-pin JST-XH from body_board REV O (5V, GND sensors, 49A, 49B, EA, EB, S0, S90, 6V, GND servo, PWM,
    GND servo, MOT+, MOT-): the same pin order as the body board's J8 / J9
  * J2 (`xh4`):  P08 crossing Hall PCB (5V, GND, 49A, 49B)
  * J3 (`xh4`):  P09 swivel end-stop PCB (5V, GND, S90, S0)
  * J4 (`xh4`):  E01 DIY Hall encoder (5V, GND, EA, EB)
  * J5 (`hdr3`): E02 TD-8125MG servo (GND, 6V, PWM — standard JR Brown/Red/Orange order) + C1 (1000 uF H65)
  * J6 (`tb2`):  E01 4632-370 motor (MOT+, MOT-)

No microcontroller, no CAN, no buck converter, no firmware — 5V and GND are distributed on copper traces.
"""

NAME = "leg_hub"
TITLE = "RackLift5 Passive Leg Hub (H1 / H2)"
REV = "C"
LAYERS = 2
BOARD_W, BOARD_H = 54.0, 35.0
MOUNT_HOLES = [(3.5, 3.5), (50.5, 3.5)]

SIGNAL_W = 0.5
NET_W = {"+5V": 0.8, "+6V": 1.2, "GND": 1.0, "MOT_A": 1.2, "MOT_B": 1.2}
CLEARANCE = 0.35
EDGE_CLEARANCE = 0.6
PAD_D = 1.8
PAD_LONG = 2.4

LIB = {
    "xh14": "Connector_JST:JST_XH_B14B-XH-A_1x14_P2.50mm_Vertical",
    "xh4": "Connector_JST:JST_XH_B4B-XH-A_1x04_P2.50mm_Vertical",
    "hdr3": "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical",
    "tb2": "TerminalBlock_Phoenix:TerminalBlock_Phoenix_PT-1,5-2-3.5-H_1x02_P3.50mm_Horizontal",
    "cp10": "Capacitor_THT:CP_Radial_D10.0mm_P5.00mm",
    "hole": "MountingHole:MountingHole_3.2mm_M3",
}

PARTS = [
    # Main 14-pin JST-XH swivel umbilical along the bottom edge (pin 1..14 left -> right; separate Sensor & Servo GND)
    ("J1", "xh14", "FROM BODY J8/J9 14P", 10.75, 30.5, 0, {
        1: "+5V", 2: "GND", 3: "H_49A", 4: "H_49B", 5: "H_EA", 6: "H_EB",
        7: "H_S0", 8: "H_S90", 9: "+6V", 10: "GND", 11: "SRV_PWM", 12: "GND",
        13: "MOT_A", 14: "MOT_B",
    }),
    # Top row: P08, Enc, P09 (left -> right, clear of mounting holes and each other)
    ("J2", "xh4", "P08 49E", 7.0, 10.5, 0, {1: "+5V", 2: "GND", 3: "H_49A", 4: "H_49B"}),
    ("J4", "xh4", "E01 ENC", 22.0, 10.5, 0, {1: "+5V", 2: "GND", 3: "H_EA", 4: "H_EB"}),
    ("J3", "xh4", "P09 A3144", 37.0, 10.5, 0, {1: "+5V", 2: "GND", 3: "H_S90", 4: "H_S0"}),
    # Middle row: 1000 uF cap + Servo 3-pin + Motor 2-pin screw terminal
    ("C1", "cp10", "1000uF 10V", 9.5, 20.0, 0, {1: "+6V", 2: "GND"}),
    ("J5", "hdr3", "SERVO G 6V PWM", 25.5, 20.0, 0, {1: "GND", 2: "+6V", 3: "SRV_PWM"}),
    ("J6", "tb2", "MOTOR M+ M-", 39.0, 20.0, 0, {1: "MOT_A", 2: "MOT_B"}),
]

TITLE_POS = (27.0, 2.5)
COPPER_LABELS = False
LABELS = [
    ("J1 BODY 14P", "J1"), ("J2 P08", "J2"), ("J3 P09", "J3"),
    ("J4 ENC", "J4"), ("J5 SERVO", "J5"), ("J6 MOT", "J6"),
]
LABEL_SIZE = 0.9
SILK_SIZE = 0.65

GOES_TO = {
    "J1": ("12-pin JST-XH (TA0417) umbilical from body_board J8 (H1) or J9 (H2)", "circuit:ESP"),
    "J2": ("P08 crossing Hall PCB (2x 49E): 5V, GND, HA, HB", "circuit:H49"),
    "J3": ("P09 swivel end-stop PCB (2x A3144): 5V, GND, S90, S0", "circuit:H31"),
    "J4": ("E01 4632-370 DIY Hall encoder: 5V, GND, A, B", "circuit:MOT"),
    "J5": ("E02 TD-8125MG swivel servo: GND, 6V, PWM (with 1000 uF H65 cap)", "circuit:SERVO"),
    "J6": ("E01 4632-370 worm-gear motor: M+, M-", "circuit:MOT"),
}
