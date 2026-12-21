"""P08 crossing-sensor head: single-sided, hand-solderable PCB under the P08 bracket's tip (2 x 49E linear Hall).

What it is: the board's data for pcb/make_pcb.py (pixi run pcb-p08), same format as pcb/leg_board/leg_board.py.
Position (pod frame of cad/build_option1_dual_legs.py): the board lies flat under the P08 tip, its top face against the
tip at z = -25.2 (P08's tip is cut back by the board's 1.6 mm), x -50.5 .. -32.0, y 36.4 .. 60.0; board frame:
x_board = x_pod + 50.5, y_board = 60.0 - y_pod (KiCad y points down = pod -y).
  * the two 49E ICs lie flat on the COPPER side, branded face down to the crossing magnet (1 mm below, as before),
    at the CAD positions (-46, 42) = HA and (-38, 42) = HB, legs spread to 2.54 mm and lap-soldered onto pads
    (footprint RackLift:TO92S_Flat_Lap_P2.54, pad 1 / 2 / 3 = VCC / GND / OUT, legs pointing +y)
  * JST-XH 4 (upright) on top beside the tip: 1 +5V, 2 GND, 3 HA, 4 HB, the leg board's J8 order (straight cable)
  * 2 x 100 nF on top next to the socket
  * one M2 x 6 screw (brass or nylon: non-magnetic, it sits between the Hall ICs) up into the P08 tip, + a dab of glue
Every volume (board, ICs, socket + plug, caps) was checked free in all four legs poses (climb, travel, both legs).
Rules for this tiny board: 0.6 mm signal / 0.8 mm supply tracks, 0.5 mm clearance, 0.6 mm from the edge.
"""

NAME = "p08_board"
TITLE = "RackLift5 P08 crossing sensors"
REV = "A"
BOARD_W, BOARD_H = 18.5, 23.6
MOUNT_HOLES = [(8.5, 18.5)]              # M2, up into the P08 tip between the two ICs
TITLE_SILK = False
MIN_TEXT_H = 0.6                         # printed pin letters (V G O) are 0.6 mm on this tiny board                       # too small for the title: it is in the silkscreen labels

SIGNAL_W = 0.6
NET_W = {"+5V": 0.8, "GND": 0.8}
CLEARANCE = 0.5
EDGE_CLEARANCE = 0.6
PAD_D = 1.9
PAD_LONG = 2.5

LIB = {
    "hall": "RackLift:TO92S_Flat_Lap_P2.54",
    "xh4": "Connector_JST:JST_XH_B4B-XH-A_1x04_P2.50mm_Vertical",
    "c": "Capacitor_THT:C_Disc_D3.0mm_W1.6mm_P2.50mm",
    "hole": "MountingHole:MountingHole_2.2mm_M2",
}

BOTTOM = {"U1", "U2"}                    # on the copper side: flipped onto the bottom by the builder
PARTS = [
    # ref, footprint, value, x, y, rot, {pad: net}
    ("U1", "hall", "49E HA", 4.5, 14.8, 0, {1: "+5V", 2: "GND", 3: "HA"}),
    ("U2", "hall", "49E HB", 12.5, 14.8, 0, {1: "+5V", 2: "GND", 3: "HB"}),
    ("J1", "xh4", "TO LEG J8", 4.75, 9.5, 0, {1: "+5V", 2: "GND", 3: "HA", 4: "HB"}),   # 1 mm clear of the ICs' leg holes
    ("C1", "c", "100nF", 4.75, 5.4, 0, {1: "+5V", 2: "GND"}),
    ("C2", "c", "100nF", 4.75, 2.6, 0, {1: "+5V", 2: "GND"}),
]

# printed silkscreen (top) letters over each lap pad, so the IC legs go on the right pads (V = VCC, G = GND, O = OUT)
PAD_TEXTS = [(t, x, 16.9, "F.SilkS", 0.8) for x0 in (4.5, 12.5) for t, x in (("V", x0 - 2.54), ("G", x0), ("O", x0 + 2.54))]

LABELS = [("J1", "J1"), ("U1 HA", "U1"), ("U2 HB", "U2")]
LABEL_SIZE = 1.0
SILK_SIZE = 0.8
MODULES = []

PIN_NAMES = {"U1": ["VCC", "GND", "OUT"], "U2": ["VCC", "GND", "OUT"]}
GOES_TO = {
    "J1": ("To the leg board's J8 (P08 HALL 5V G A B), straight 4-wire cable: +5V, GND, HA, HB", "circuit:H49"),
    "U1": ("E03 49E linear Hall A: lies flat under the board, branded face DOWN to the crossing magnet (1 mm gap), legs bent flat onto V G O", "E03"),
    "U2": ("E03 49E linear Hall B: lies flat under the board, branded face DOWN, legs bent flat onto V G O", "E03"),
    "C1": ("H67 100 nF: 49E supply decoupling", "H67"),
    "C2": ("H67 100 nF: 49E supply decoupling", "H67"),
}
