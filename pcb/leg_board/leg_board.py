"""Leg board H1 / H2: single-sided, hand-solderable carrier PCB for the leg node (docs/hardware/electronics.md).

What it is: the data of the board, shared by pcb/build_pcb.py (KiCad's Python: footprints, nets, outline, export) and
pcb/route1layer.py (the single-layer router). Every part: reference, KiCad footprint, value, position (mm, board
top-left = 0,0, y down), rotation (deg, KiCad: counter-clockwise) and the net on each pad. Nothing here imports KiCad.

What goes on the board (modules plug in, so a dead one is swapped, not desoldered):
  * E08 Blue Pill in two 1x20 female headers, USB end at the BOTTOM edge (so its CAN pins face the bus connectors and
    its ADC pins face the Hall dividers). Pinout: stm32-base.org Blue Pill; check it against your board's silkscreen.
  * E09 SN65HVD230 CAN module in a 1x4 (3V3, GND, CTX, CRX) + 1x2 (CANH, CANL) female header: check the order on yours.
  * the 49E dividers (10 k / 20 k + 100 nF), the 0.5 ohm current-sense resistor + 1 k / 1 uF filter, the NTC divider,
    1000 uF at the servo header, 100 nF decoupling.
  * JST-XH sockets for the bus (in / out), encoder, P08 Hall head, P09 switches, NTC; a 3-pin servo header; the ID strap.
  * 3.5 mm screw terminals for the off-board modules (one shared GND each): E12 5 V buck (VBAT, GND, 5V), E13 6 V buck
    (VBAT, GND, 6V), E11 L298N (VBAT, GND, SENSE), + a JST-XH 3 for the L298N's control wires (IN2, IN1, ENA).
  * compact: resistors stand upright (2.54 mm), small 2.5 mm ceramic capacitors, connectors packed round the Blue Pill.
Board rules (home etching): signal 0.8 mm, 5 V / 3V3 1.0 mm, VBAT / 6 V / GND / SENSE 1.5 mm, 0.6 mm clearance.
"""

NAME = "leg_board"
TITLE = "RackLift5 leg board (H1 / H2)"
REV = "A"
BOARD_W, BOARD_H = 102.3, 76.0           # mm (the hand-edited board in kicad/)
MOUNT_HOLES = [(5.35, 72.53), (96.95, 72.53), (96.95, 3.47)]   # symmetric: 5.35 mm from the sides, 3.47 mm from top / bottom

# track width per net (mm); anything not listed uses SIGNAL_W
SIGNAL_W = 0.8
# VBAT = the 4S battery on the bus cable (13.2-16.8 V; was called +12V before the 4S pack): never a 12 V-only part on it
NET_W = {"VBAT": 1.5, "GND": 1.5, "+6V": 1.5, "SENSE": 1.5, "+5V": 1.0, "+3V3": 1.0, "+3V3B": 1.0}
CLEARANCE = 0.6
EDGE_CLEARANCE = 1.0
PAD_D = 1.9                              # THT pad width on every 2.54 / 2.5 mm pin (home etching)
PAD_LONG = 2.5                           # ... and length, across the row of pins (oval: more copper round a hand-drilled hole)

LIB = {
    "sock20": "Connector_PinSocket_2.54mm:PinSocket_1x20_P2.54mm_Vertical",
    "sock6": "Connector_PinSocket_2.54mm:PinSocket_1x06_P2.54mm_Vertical",
    # upright JST-XH (what tronic.lk sells, TA0935 / TA0009 with pre-wired plugs); rot "left" / "right" / "top" /
    # "bottom" turns the housing's open side to that board edge, so the cable bends straight out
    "xh2": "Connector_JST:JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical",
    "xh3": "Connector_JST:JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical",
    "xh4": "Connector_JST:JST_XH_B4B-XH-A_1x04_P2.50mm_Vertical",
    "tb3": "TerminalBlock_Phoenix:TerminalBlock_Phoenix_PT-1,5-3-3.5-H_1x03_P3.50mm_Horizontal",
    "hdr2": "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
    "hdr3": "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical",
    "r": "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P2.54mm_Vertical",
    # lying resistors with long legs: the body bridges over tracks like a wire link (no jumper needed)
    "r7": "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal",
    "r10": "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal",
    "r2w": "Resistor_THT:R_Axial_DIN0414_L11.9mm_D4.5mm_P5.08mm_Vertical",
    "c": "Capacitor_THT:C_Disc_D3.0mm_W1.6mm_P2.50mm",
    "cp10": "Capacitor_THT:CP_Radial_D10.0mm_P5.00mm",
    "hole": "MountingHole:MountingHole_3.2mm_M3",
}

# Blue Pill, USB end at the bottom: row "A" (B12 ... 3V3) is on the RIGHT, row "B" (GND, GND, 3V3 ... VBAT) on the LEFT;
# pin 1 of both rows is at the bottom (USB) end, so the sockets are rotated 180 deg. Pin n is at y = BP_YBOT - (n-1)*2.54.
BP_XL, BP_XR, BP_YBOT = 42.0, 57.24, 66.26

PARTS = [
    # ref, footprint, value, x, y, rot, {pad: net}
    # rot: degrees, or an edge name (top / bottom / left / right): the connector turns its wire entry to that edge and
    # (x, y) is then the centre of its row of pins
    ("U1A", "sock20", "Blue Pill B12..3V3", BP_XR, BP_YBOT, 180,
     {1: "IN1", 2: "IN2", 3: "S0", 4: "S90", 5: "PWM", 14: "ENC_A", 15: "ENC_B", 16: "CAN_RX", 17: "CAN_TX",
      18: "+5V", 19: "GND", 20: "+3V3"}),
    ("U1B", "sock20", "Blue Pill GND..VBAT", BP_XL, BP_YBOT, 180,
     {1: "GND", 2: "GND", 3: "+3V3B", 6: "STRAP", 10: "SERVO", 13: "NTC", 14: "ISENSE", 15: "HB_ADC", 16: "HA_ADC"}),

    # top strip: the off-board modules' screw terminals (3.5 mm, one GND each)
    ("J6", "tb3", "L298N: VBAT GND SENSE", 15.5, 6.0, "top", {1: "VBAT", 2: "GND", 3: "SENSE"}),
    ("J4", "tb3", "6V BUCK: VBAT GND 6V", 29.5, 6.0, "top", {1: "VBAT", 2: "GND", 3: "+6V"}),
    ("J3", "tb3", "5V BUCK: VBAT GND 5V", 46.0, 6.0, "top", {1: "VBAT", 2: "GND", 3: "+5V"}),

    # top right: bus in / out (H60 cable: 1 VBAT, 2 GND, 3 CANH, 4 CANL), stacked so each wire runs straight from J1 to
    # J2 (H2 leaves J2 empty); the CAN module (E09) beside the Blue Pill's B9 / B8
    ("J1", "xh4", "BUS IN", 66.0, 11.0, "top", {1: "VBAT", 2: "GND", 3: "CANH", 4: "CANL"}),
    ("J2", "xh4", "BUS OUT", 81.0, 11.0, "top", {1: "VBAT", 2: "GND", 3: "CANH", 4: "CANL"}),
    # E09 CAN module = the CJMCU-230 board sold here: one row of 6 pins, 3V3 GND CTX CRX CANH CANL; its body (16 x 14
    # mm, 2 holes) reaches down from the row over the low parts, on its 8.5 mm female header; the row runs
    # left to right: 3V3 GND CTX CRX line up with the Blue Pill's 3V3 GND B9 B8, CANH / CANL sit next to J2's
    ("U2", "sock6", "CAN: 3V3 GND CTX CRX CANH CANL", 65.0, 18.0, 90,
     {1: "+3V3", 2: "GND", 3: "CAN_TX", 4: "CAN_RX", 5: "CANH", 6: "CANL"}),
    ("C7", "c", "100nF", 69.0, 34.0, 90, {1: "+3V3", 2: "GND"}),

    # right edge: encoder, P09 switches (5V and GND first, then the signals level with their Blue Pill pins), L298N control
    ("J7", "xh4", "ENC 5V GND B A", 87.0, 30.0, "right", {1: "+5V", 2: "GND", 3: "ENC_B", 4: "ENC_A"}),
    ("J9", "xh4", "P09 5V GND S90 S0", 87.0, 55.0, "right", {1: "+5V", 2: "GND", 3: "S90", 4: "S0"}),
    ("J5", "xh3", "L298N IN2 IN1 ENA", 74.0, 64.5, "bottom", {1: "IN2", 2: "IN1", 3: "PWM"}),
    ("C6", "c", "100nF", 80.0, 44.0, 90, {1: "+5V", 2: "GND"}),

    # left edge: P08 Hall head, NTC, servo
    ("J8", "xh4", "P08 5V GND A B", 11.0, 21.0, "left", {1: "+5V", 2: "GND", 3: "HA", 4: "HB"}),
    ("J10", "xh2", "NTC", 11.0, 33.5, "left", {1: "NTC", 2: "GND"}),
    ("J11", "hdr3", "SERVO GND 6V SIG", 4.0, 41.0, 0, {1: "GND", 2: "+6V", 3: "SERVO"}),

    # 49E dividers: HA -> 10 k -> PA0 with 20 k + 100 nF to GND (HB -> PA1 the same)
    ("R1", "r", "10k", 18.0, 19.0, 0, {1: "HA", 2: "HA_ADC"}),
    ("R2", "r", "20k", 25.5, 19.0, 0, {1: "HA_ADC", 2: "GND"}),
    ("R3", "r", "10k", 18.0, 25.5, 0, {1: "HB", 2: "HB_ADC"}),
    ("R4", "r", "20k", 25.5, 25.5, 0, {1: "HB_ADC", 2: "GND"}),
    ("C1", "c", "100nF", 33.0, 19.0, 0, {1: "HA_ADC", 2: "GND"}),
    ("C2", "c", "100nF", 33.0, 25.5, 0, {1: "HB_ADC", 2: "GND"}),

    # current sense: SENSE -> 0.5 ohm 2 W -> GND, SENSE -> 10 k -> PA2 with 100 nF to GND (1 ms; the 10 k also limits the
    # current into PA2 to ~1.3 mA if R5 ever goes open and SENSE rises to the battery voltage)
    ("R5", "r2w", "0.5R 2W", 14.0, 52.0, 0, {1: "SENSE", 2: "GND"}),
    ("R6", "r", "10k", 20.0, 32.5, 0, {1: "SENSE", 2: "ISENSE"}),
    ("C3", "c", "100nF", 28.5, 32.5, 0, {1: "ISENSE", 2: "GND"}),

    # NTC: 3V3 -> 10 k -> PA3 -> NTC (off board, J10) -> GND
    ("R7", "r", "10k", 20.0, 39.0, 0, {1: "+3V3B", 2: "NTC"}),
    ("C4", "c", "100nF", 28.5, 39.0, 0, {1: "NTC", 2: "GND"}),

    # servo supply buffer + ID strap
    ("C5", "cp10", "1000uF 16V", 14.0, 64.0, 0, {1: "+6V", 2: "GND"}),
    ("JP1", "hdr2", "ID: fit = H1", 34.0, 53.56, 0, {1: "STRAP", 2: "GND"}),

    # L298N input pull-downs: PWM / IN1 / IN2 -> 10 k -> GND, so the motor is off while the Blue Pill resets or is flashed
    ("R8", "r7", "10k", 84.0, 67.0, 0, {1: "PWM", 2: "GND"}),        # lying flat, body away from the Blue Pill
    # R9 / R10 lie flat with long legs (10.16 / 7.62 mm) so their bodies bridge the tracks between IN1 / IN2 and GND
    ("R9", "r10", "10k", 86.6, 67.0, 90, {1: "IN1", 2: "GND"}),
    ("R10", "r7", "10k", 89.2, 67.0, 90, {1: "IN2", 2: "GND"}),
]

# pin names for the schematic (pad 1 first): the Blue Pill's rows as printed on it (pin 1 at the USB end), the CAN module
PIN_NAMES = {
    "U1A": ["PB12", "PB13", "PB14", "PB15", "PA8", "PA9", "PA10", "PA11", "PA12", "PA15", "PB3", "PB4", "PB5", "PB6",
            "PB7", "PB8", "PB9", "5V", "GND", "3V3"],
    "U1B": ["GND", "GND", "3V3", "RST", "PB11", "PB10", "PB1", "PB0", "PA7", "PA6", "PA5", "PA4", "PA3", "PA2", "PA1",
            "PA0", "PC15", "PC14", "PC13", "VBAT"],
    "U2": ["3V3", "GND", "CTX", "CRX", "CANH", "CANL"],
}

# copper labels on the bottom (a home-made board has no silkscreen): text, part it belongs to. The router puts each in
# free copper next to its part; the GND fill keeps clear of it, so it reads after etching.
LABELS = [
    ("J8 HALL 5V G A B", "J8"), ("J10 NTC", "J10"), ("J11 SERVO G 6V S", "J11"), ("J6 L298N VBAT G SNS", "J6"),
    ("J4 6V BUCK VBAT G 6V", "J4"), ("J3 5V BUCK VBAT G 5V", "J3"), ("J1 BUS IN", "J1"), ("J2 BUS OUT", "J2"),
    ("J7 ENC 5V G B A", "J7"), ("J9 SW 5V G 90 0", "J9"), ("J5 L298 IN2 IN1 EN", "J5"), ("CAN", "U2"),
    ("C5 +", "C5"), ("JP1 FIT=H1", "JP1"), ("BLUE PILL USB", "U1A.1"),
    ("RACKLIFT5 LEG BOARD H1/H2 REV A", [22.0, 66.0, 76.0, 74.0]),
]
LABEL_SIZE = 1.2                                    # mm text height
SILK_SIZE = 0.8                                     # mm: printed silkscreen (campus printer), refs + connector labels

# plug-in modules drawn on their headers in the dashboard's 3D view (approximate shapes: board, chips, connectors)
MODULES = [
    {"kind": "bluepill", "label": "E08 Blue Pill", "refs": ["U1A", "U1B"], "usb": "+y", "size": [22.9, 53.0], "swd": "straight"},
    # CJMCU-230, measured from the seller's photo with a ruler: 16 mm along the pins x 14 mm deep, pins 1.3 mm from the
    # edge, two 3 mm holes 2.3 mm from each end and 10.7 mm from the pin edge
    {"kind": "can", "label": "E09 CJMCU-230 CAN module", "refs": ["U2"], "body": "+y", "size": [16.0, 14.0],
     "pin_inset": 1.3, "holes": [[-5.7, 10.7], [5.7, 10.7]], "hole_d": 3.0},
]
MODULE_GAP = 2.0                                     # mm: plug-in module boards keep at least this apart (checked by make_pcb)

# what each connector / plug-in part goes to: shown in the dashboard's 3D view when the mouse is over it, with a photo
# ("circuit:KEY" = that part's picture on the Circuit page, "E11" = that item's Buy list photo)
GOES_TO = {
    "J1": ("Bus cable IN: from the body (ESP32-S3 main board) or the leg before. 4-core cable (H60): VBAT (4S battery, 13.2-16.8 V), GND, CANH, CANL", "circuit:BUS"),
    "J2": ("Bus cable OUT: on to the next leg (H2), same order pin for pin. Last node on the bus: no cable, 120 ohm left on its CAN module", "circuit:BUS"),
    "J3": ("E12 buck module VBAT -> 5 V: its IN+ from pin 1 (VBAT, up to 16.8 V), GND, and its OUT+ back on pin 3 (5 V for the board). Set it to 5.0 V with a meter BEFORE connecting it", "circuit:LBUCK5"),
    "J4": ("E13 XL4015 buck set to 6.0 V (CC ~3 A): VBAT in (up to 16.8 V), 6 V out for the servo. Set it to 6.0 V with a meter BEFORE connecting the servo", "circuit:LBUCK6"),
    "J5": ("E11 L298N control header: IN2, IN1 (direction) and ENA (speed PWM), each held low by a 10 k pull-down on this board (R8-R10) so the motor stays off while the Blue Pill resets. Both channels run the one motor in parallel: on the module join IN1+IN4, IN2+IN3, ENA+ENB (ENA / ENB jumpers off)", "circuit:L298"),
    "J6": ("E11 L298N power: VBAT (motor supply, PWM-capped to 12 V at the motor), GND, and SENSE A+B joined (motor current, through R5 0.5 ohm instead of the GND jumpers). Motor on OUT1+OUT4 / OUT2+OUT3", "circuit:L298"),
    "J7": ("E01 worm motor's Hall encoder: 5 V, GND, B, A", "circuit:MOT"),
    "J8": ("P08 sensor mount: 2 x E03 49E linear Hall (crossing detection): 5 V, GND, HA, HB", "circuit:H49"),
    "J9": ("P09 sensor mount: 2 x E04 A3144 Hall switches (swivel end stops at 90 and 0 degrees): 5 V, GND, S90, S0", "circuit:H31"),
    "J10": ("10k NTC on the worm motor's can (motor temperature): NTC, GND", "circuit:NTC"),
    "J11": ("E02 TD-8125MG swivel servo: GND (brown), 6 V (red), signal (orange)", "circuit:SERVO"),
    "JP1": ("ID strap: jumper fitted = this board is H1, open = H2 (same firmware on both)", "circuit:STRAP"),
    "U1A": ("E08 Blue Pill (STM32F103C8T6), plugged into two 1x20 female headers: the leg controller", "circuit:BP"),
    "U1B": ("E08 Blue Pill (STM32F103C8T6), plugged into two 1x20 female headers: the leg controller", "circuit:BP"),
    "U2": ("E09 CJMCU-230 (SN65HVD230) CAN transceiver, plugged into a 1x6 female header", "circuit:LCAN"),
    "C5": ("H65 1000 uF 16 V: smooths the servo's 6 V (servo current spikes)", "H65"),
}

