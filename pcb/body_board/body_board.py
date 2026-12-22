"""Body (main) board: single-sided, hand-solderable carrier PCB for the body node (docs/hardware/electronics.md).

What it is: the board's data for pcb/make_pcb.py (pixi run pcb-body), same format as pcb/leg_board/leg_board.py. Every
part: reference, KiCad footprint, value, position (mm, board top-left = 0,0, y down), rotation and the net on each pad.

What goes on the board (modules plug in, so a dead one is swapped, not desoldered):
  * E07 ESP32-S3-DevKitC-1 (N16R8) on female headers, antenna overhanging the top edge (copper keep-out under it), its
    two USB-C at the bottom edge (USB = diagnostic port + firmware upload). EVERY signal and power pin is on its left
    row J1 (GPIO 4 / 5 / 6 / 7 / 15 / 16 / 17 / 18 / 8 / 9 / 10 / 13 / 14, 3V3, 5V, GND): the right row J3 only holds the
    board (GND at its USB end), and has TWO socket positions, 22.86 mm (Espressif's footprint) and 25.4 mm (measured on some boards)
    from J1: fit the socket where your board's pins land.
  * E14 TMC2209 V2.0 (StepStick 2 x 8: EN MS1 MS2 PDN PDN CLK STEP DIR / VM GND 2B 2A 1A 1B VIO GND): UART address 0
    (MS1 = MS2 = GND), internal clock (CLK = GND), single-wire UART through 1 k, EN pulled up by 10 k (driver OFF while
    the ESP32 boots), 100 uF 35 V at VM. DIAG is a pin on the module's top edge: a jumper wire to the 1-pin header JP2.
  * E09 CJMCU-230 CAN module (1 x 6: 3V3 GND CTX CRX CANH CANL), keeps its 120 ohm (the body is one end of the bus).
  * battery sense divider 100 k / 15 k + 100 nF into GPIO 10 (ADC1: still readable while the radio is on). The GPIOs are
    assigned in the order the parts sit round the board (table at ESP_X below), so the single layer routes cleanly.
  * screw terminals: VBAT in (from F1 / main switch) and the E12 5 V buck (VBAT, GND, 5V); JST-XH: bus out to
    H1 (VBAT GND CANH CANL, the legs' J1 order), stepper (1B 1A 2A 2B: the TMC's pin order), HX711 (3V3 GND DT SCK: the HX711 sits next to
    the load cell, short analog wires), fork switches (GND HOME REACH), ENABLE button (BTN GND).
Board rules (home etching): signal 0.8 mm, 5 V / 3V3 / motor 1.0 mm, VBAT / GND 2.0 mm, 0.6 mm clearance.
"""

NAME = "body_board"
TITLE = "RackLift5 body board"
REV = "A"
BOARD_W, BOARD_H = 100.0, 74.0
LEFT = 20.0          # the layout below is drawn with the board's left edge at x = LEFT (shifted to 0 at the end)
MOUNT_HOLES = [(LEFT + 3.5, 3.5), (62.0, 3.5), (LEFT + 3.5, 28.0), (97.0, 70.5)]

SIGNAL_W = 0.8
# VBAT = the 4S battery (13.2-16.8 V): in from the main switch, out to both legs on the bus cable + the fork stepper
NET_W = {"VBAT": 2.0, "GND": 2.0, "+5V": 1.0, "+3V3": 1.0, "M_1A": 1.0, "M_1B": 1.0, "M_2A": 1.0, "M_2B": 1.0}
CLEARANCE = 0.6
EDGE_CLEARANCE = 1.0
PAD_D = 1.9
PAD_LONG = 2.5

LIB = {
    "sock22": "Connector_PinSocket_2.54mm:PinSocket_1x22_P2.54mm_Vertical",
    "sock8": "Connector_PinSocket_2.54mm:PinSocket_1x08_P2.54mm_Vertical",
    "sock6": "Connector_PinSocket_2.54mm:PinSocket_1x06_P2.54mm_Vertical",
    "xh2": "Connector_JST:JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical",
    "xh3": "Connector_JST:JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical",
    "xh4": "Connector_JST:JST_XH_B4B-XH-A_1x04_P2.50mm_Vertical",
    "tb2": "TerminalBlock_Phoenix:TerminalBlock_Phoenix_PT-1,5-2-3.5-H_1x02_P3.50mm_Horizontal",
    "tb3": "TerminalBlock_Phoenix:TerminalBlock_Phoenix_PT-1,5-3-3.5-H_1x03_P3.50mm_Horizontal",
    "hdr1": "Connector_PinHeader_2.54mm:PinHeader_1x01_P2.54mm_Vertical",
    "r7": "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal",
    "c": "Capacitor_THT:C_Disc_D3.0mm_W1.6mm_P2.50mm",
    "c5": "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm",
    "cp8": "Capacitor_THT:CP_Radial_D8.0mm_P3.50mm",
    "hole": "MountingHole:MountingHole_3.2mm_M3",
}

# ESP32-S3-DevKitC-1, pin 1 (3V3) at the antenna end (top); J1 = the left row. The GPIOs are assigned in the order the
# parts sit round the board (top -> bottom), so the single layer routes: J1 pin -> GPIO -> function
#   1,2 3V3 | 4 IO4 BTN | 5 IO5 REACH | 6 IO6 HOME | 7 IO7 HX_SCK | 8 IO15 HX_DT | 9 IO16 DIAG | 10 IO17 DIR |
#   11 IO18 STEP | 12 IO8 UART (1 k) | 15 IO9 EN | 16 IO10 VSENSE (ADC1) | 19 IO13 CAN_TX | 20 IO14 CAN_RX | 21 5V | 22 GND
# (13 IO3 / 14 IO46 are strapping pins, 17 IO11 / 18 IO12 spare)
ESP_X, ESP_Y = 70.0, 8.0
J3_A, J3_B = ESP_X + 22.86, ESP_X + 25.4
J1_NETS = {1: "+3V3", 2: "+3V3", 4: "BTN", 5: "REACH", 6: "HOME", 7: "HX_SCK", 8: "HX_DT", 9: "DIAG", 10: "DIR",
           11: "STEP", 12: "UART", 15: "EN_M", 16: "VSENSE", 19: "CAN_TX", 20: "CAN_RX", 21: "+5V", 22: "GND"}
J3_NETS = {21: "GND", 22: "GND"}          # (its pin 1 GND sits in a sliver of pour under the antenna keep-out: left open)
PIN = lambda n: ESP_Y + 2.54 * (n - 1)          # y of ESP32 J1 pin n

# TMC2209 StepStick turned 180 deg: its control row (EN .. DIR) is the RIGHT row facing the ESP32 (DIR at the top, level
# with J1 pin 10), its power row (VM .. GND) the left row facing the stepper connector
TMC_XR, TMC_T = 44.0, PIN(10)
TMC_XL = TMC_XR - 12.7
TMC_B = TMC_T + 7 * 2.54                         # EN / VM (pin 1 of each row)

PARTS = [
    # ref, footprint, value, x, y, rot, {pad: net}
    ("U1", "sock22", "ESP32-S3 J1 (3V3 .. GND)", ESP_X, ESP_Y, 0, J1_NETS),
    ("U1A", "sock22", "ESP32-S3 J3 at 22.86 mm", J3_A, ESP_Y, 0, J3_NETS),
    ("U1B", "sock22", "ESP32-S3 J3 at 25.4 mm", J3_B, ESP_Y, 0, J3_NETS),
    # rot 180: pin 1 at (x, y) and the row runs UP (-y); EN = pin 1 at the bottom, DIR = pin 8 at the top
    ("U2", "sock8", "TMC2209 EN MS1 MS2 PDN PDN CLK STEP DIR", TMC_XR, TMC_B, 180,
     {1: "EN_M", 2: "GND", 3: "GND", 5: "PDN", 6: "GND", 7: "STEP", 8: "DIR"}),   # pins 4 / 5 are joined on the module
    ("U3", "sock8", "TMC2209 VM GND 2B 2A 1A 1B VIO GND", TMC_XL, TMC_B, 180,
     {1: "VBAT", 2: "GND", 3: "M_2B", 4: "M_2A", 5: "M_1A", 6: "M_1B", 7: "+3V3", 8: "GND"}),
    # CAN module upright beside the ESP32's pins 19 / 20 (CTX / CRX level with them), body to the left
    ("U4", "sock6", "CAN: 3V3 GND CTX CRX CANH CANL", 62.0, PIN(17), 0,
     {1: "+3V3", 2: "GND", 3: "CAN_TX", 4: "CAN_RX", 5: "CANH", 6: "CANL"}),
    ("C1", "cp8", "100uF 35V", 28.3, 55.0, 180, {1: "VBAT", 2: "GND"}),      # at the TMC's VM
    ("R1", "r7", "1k", 60.0, PIN(12), 180, {1: "UART", 2: "PDN"}),            # single-wire UART
    ("R2", "r7", "10k", TMC_XR, 52.0, 180, {1: "EN_M", 2: "+3V3"}),           # EN pull-up: driver off at boot
    ("R3", "r7", "100k", 47.0, 59.62, 90, {1: "VBAT", 2: "VSENSE"}),         # battery sense (the 3V3 track runs between its pads)
    ("R4", "r7", "15k", 50.0, 51.0, 270, {1: "VSENSE", 2: "GND"}),
    ("C2", "c5", "100nF", 53.0, 52.0, 270, {1: "VSENSE", 2: "GND"}),     # 5 mm pitch: the 3V3 track runs between its pads
    ("C3", "c", "100nF", 73.5, PIN(21), 0, {1: "+5V", 2: "GND"}),             # at the ESP32's 5V pin
    ("JP2", "hdr1", "TMC DIAG (wire to the module's DIAG pin)", 50.0, PIN(9), 0, {1: "DIAG"}),

    # top row (cables plug in from above), right to left in J1 pin order: ENABLE button, fork switches, HX711
    ("J7", "xh2", "ENABLE BTN GND", 62.0, 13.0, 180, {1: "BTN", 2: "GND"}),
    ("J6", "xh3", "FORK SW GND HOME REACH", 48.5, 13.0, 0, {1: "GND", 2: "HOME", 3: "REACH"}),
    ("J5", "xh4", "HX711 3V3 GND DT SCK", 35.0, 13.0, 0, {1: "+3V3", 2: "GND", 3: "HX_DT", 4: "HX_SCK"}),
    # left edge: stepper level with the TMC's motor pins, power in at the bottom; bottom edge: bus out + 5 V buck
    ("J4", "xh4", "STEPPER 1B 1A 2A 2B", 25.5, TMC_T + 5.08, 270, {1: "M_1B", 2: "M_1A", 3: "M_2A", 4: "M_2B"}),
    ("J1", "tb2", "VBAT IN: GND VBAT", 26.0, 66.5, "bottom", {1: "GND", 2: "VBAT"}),   # entry facing the edge: pin 1 on the left
    ("J3", "xh4", "BUS OUT TO H1", 44.0, 67.0, 0, {1: "VBAT", 2: "GND", 3: "CANH", 4: "CANL"}),
    ("J2", "tb3", "5V BUCK: VBAT GND 5V", 61.5, 68.0, "bottom", {1: "VBAT", 2: "GND", 3: "+5V"}),
]
SOLID_POUR = {"U2", "U3", "J2"}                  # GND pads with pour on one side only (too few thermal spokes)
SECOND_POSITION = {"U1B"}                 # J3 socket position 2: shares U1A's outline
TITLE_POS = (42.5, 3.0)
ROUND_PADS = {"U1A", "U1B"}                # the two J3 rows are 2.54 mm apart: round pads keep them clear

# Hand routes (one copper layer, B.Cu). The board's planar order: the 3V3 track runs ESP32 pin 1 -> along the top ->
# J5 -> down between the TMC2209's rows (VIO) -> R2 -> under R3 / R4 -> CAN module; every other net stays on its side.
# The GND pour inside that loop (top connectors, TMC MS1 / MS2 / CLK straps, C2) reaches the rest through W1.
S, P = 0.8, 1.0
J1_VBAT = 27.75        # x of J1's VBAT pin (bottom edge, right pin)
ROUTE_PATHS = [
    # +3V3
    ("+3V3", P, [(ESP_X, PIN(1)), (ESP_X, PIN(2))]),
    ("+3V3", P, [(ESP_X, PIN(1)), (35.0, PIN(1)), (35.0, 13.0)]),
    ("+3V3", P, [(35.0, 13.0), (35.0, 15.0), (36.5, 16.5), (36.5, TMC_T + 2.54), (TMC_XL, TMC_T + 2.54)]),
    ("+3V3", P, [(36.5, TMC_T + 2.54), (36.5, 52.0), (TMC_XR - 7.62, 52.0), (TMC_XR - 7.62, 54.5), (57.0, 54.5),
                 (57.0, PIN(17)), (62.0, PIN(17))]),
    # top connectors (a staircase: the higher the J1 pin, the further right its connector pin)
    ("BTN", S, [(ESP_X, PIN(4)), (62.0, PIN(4)), (62.0, 13.0)]),
    ("REACH", S, [(ESP_X, PIN(5)), (53.5, PIN(5)), (53.5, 13.0)]),
    ("HOME", S, [(ESP_X, PIN(6)), (51.0, PIN(6)), (51.0, 13.0)]),
    ("HX_SCK", S, [(ESP_X, PIN(7)), (42.5, PIN(7)), (42.5, 13.0)]),
    ("HX_DT", S, [(ESP_X, PIN(8)), (40.0, PIN(8)), (40.0, 13.0)]),
    # TMC2209
    ("DIAG", S, [(ESP_X, PIN(9)), (50.0, PIN(9))]),
    ("DIR", S, [(ESP_X, PIN(10)), (TMC_XR, TMC_T)]),
    ("STEP", S, [(ESP_X, PIN(11)), (TMC_XR, TMC_T + 2.54)]),
    ("UART", S, [(ESP_X, PIN(12)), (60.0, PIN(12))]),
    ("PDN", S, [(52.38, PIN(12)), (49.84, TMC_T + 7.62), (TMC_XR, TMC_T + 7.62)]),
    ("EN_M", S, [(ESP_X, PIN(15)), (51.1, PIN(15)), (46.0, TMC_B), (TMC_XR, TMC_B), (TMC_XR, 52.0)]),
    ("M_1B", P, [(TMC_XL, TMC_T + 5.08), (25.5, TMC_T + 5.08)]),
    ("M_1A", P, [(TMC_XL, TMC_T + 7.62), (25.5, TMC_T + 7.58)]),
    ("M_2A", P, [(TMC_XL, TMC_T + 10.16), (25.5, TMC_T + 10.08)]),
    ("M_2B", P, [(TMC_XL, TMC_T + 12.7), (25.5, TMC_T + 12.58)]),
    # GND stubs: a pad whose thermal spokes cannot all reach the pour gets a short track into it
    ("GND", S, [(TMC_XR, TMC_T + 12.7), (40.5, TMC_T + 12.7)]),
    ("GND", S, [(TMC_XR, TMC_T + 15.24), (40.5, TMC_T + 15.24)]),
    ("GND", S, [(TMC_XL, TMC_T + 15.24), (27.8, TMC_T + 15.24)]),
    ("GND", S, [(ESP_X, PIN(22)), (73.5, PIN(22))]),
    # battery sense
    ("VSENSE", S, [(ESP_X, PIN(16)), (53.5, PIN(16)), (50.0, 49.6), (50.0, 51.0), (48.5, 52.5), (47.0, 52.5)]),
    ("VSENSE", S, [(50.0, 51.0), (53.0, 52.0)]),
    ("GND", S, [(50.0, 58.62), (50.0, 61.0), (46.5, 64.5), (46.5, 67.0)]),     # R4 -> J3 GND (R4's pad is boxed in by tracks)
    ("GND", S, [(62.0, PIN(18)), (59.6, PIN(18)), (59.6, 57.2), (53.0, 57.2), (50.0, 58.62)]),   # CAN GND -> C2 -> R4
    # CAN
    ("CAN_TX", S, [(62.0, PIN(19)), (ESP_X, PIN(19))]),
    ("CAN_RX", S, [(62.0, PIN(20)), (ESP_X, PIN(20))]),
    ("CANH", S, [(62.0, PIN(17) + 5 * 2.54 - 2.54), (55.0, 58.8), (49.0, 64.8), (49.0, 67.0)]),
    ("CANL", S, [(62.0, PIN(17) + 5 * 2.54), (56.84, 61.34), (51.5, 66.68), (51.5, 67.0)]),
    # power: VBAT along the bottom edge, 5 V from the buck up to J1 pin 21
    ("VBAT", 2.0, [(J1_VBAT, 66.5), (J1_VBAT, 72.0), (58.0, 72.0), (58.0, 68.0)]),
    ("VBAT", 1.5, [(TMC_XL, TMC_B), (TMC_XL, 72.0)]),
    ("VBAT", 1.5, [(28.3, 55.0), (TMC_XL, 55.0)]),
    ("VBAT", 1.5, [(44.0, 67.0), (44.0, 72.0)]),
    ("VBAT", S, [(47.0, 59.62), (44.0, 62.62), (44.0, 67.0)]),
    ("+5V", P, [(65.0, 68.0), (66.0, 67.0), (66.0, PIN(21)), (ESP_X, PIN(21)), (73.5, PIN(21))]),
]
ROUTE_HOPS = [("GND", (66.5, 10.5), (66.5, 5.0))]   # W1: the GND pour inside the 3V3 loop -> the top edge

# copper keep-out under the ESP32-S3's antenna (it overhangs the top edge)
KEEPOUTS = [(69.0, 0.0, 99.0, ESP_Y - 1.5)]   # the antenna itself

COPPER_LABELS = False   # copper text would cut the GND pour into islands on this dense board: labels go on the silkscreen
LABELS = [
    ("J1 VBAT", "J1"), ("J2 BUCK", "J2"), ("J3 BUS", "J3"), ("J4 STEP", "J4"), ("J5 HX711", "J5"), ("J6 SW", "J6"),
    ("J7 BTN", "J7"), ("TMC2209", "U2"), ("CAN", "U4"), ("DIAG", "JP2"), ("ESP32 USB", "U1.22"), ("22.86", "U1A"),
    ("25.4", "U1B"),
]
LABEL_SIZE = 1.2
SILK_SIZE = 0.8

# plug-in modules for the 3D view (approximate shapes) and the gap check
MODULES = [
    {"kind": "esp32s3", "label": "E07 ESP32-S3-DevKitC-1", "refs": ["U1", "U1A"], "size": [25.4, 63.0], "offset": [0, 1.0],
     "usb": "+y", "color": "#1f2937"},
    {"kind": "stepstick", "label": "E14 TMC2209 V2.0", "refs": ["U2", "U3"], "size": [15.24, 20.32], "color": "#18181b"},
    {"kind": "can", "label": "E09 CJMCU-230 CAN module", "refs": ["U4"], "body": "-x", "size": [16.0, 14.0],
     "pin_inset": 1.3, "holes": [[-5.7, 10.7], [5.7, 10.7]], "hole_d": 3.0},
]
MODULE_GAP = 2.0

PIN_NAMES = {
    "U1": ["3V3", "3V3", "RST", "IO4", "IO5", "IO6", "IO7", "IO15", "IO16", "IO17", "IO18", "IO8", "IO3", "IO46",
           "IO9", "IO10", "IO11", "IO12", "IO13", "IO14", "5V", "GND"],
    "U2": ["EN", "MS1", "MS2", "PDN", "PDN", "CLK", "STEP", "DIR"],
    "U3": ["VM", "GND", "2B", "2A", "1A", "1B", "VIO", "GND"],
    "U4": ["3V3", "GND", "CTX", "CRX", "CANH", "CANL"],
}
GOES_TO = {
    "J1": ("VBAT in from the F1 10 A fuse + main switch (4S battery, 13.2-16.8 V): 3.5 mm screw terminal (H71)", "circuit:MAIN"),
    "J2": ("E12 buck module VBAT -> 5 V for the ESP32: pin 1 VBAT (IN+), pin 2 GND (IN- and OUT-), pin 3 its OUT+ (5 V). Set it to 5.0 V with a meter BEFORE connecting it", "circuit:BBUCK"),
    "J3": ("Bus cable to the H1 leg board's J1: VBAT, GND, CANH, CANL (straight 4-wire cable, H60)", "circuit:BUS"),
    "J4": ("Fork stepper 17HS4401, pins 1B 1A 2A 2B: coil A = 1A / 1B (black / green), coil B = 2A / 2B (red / blue)", "circuit:STEP"),
    "J5": ("E06 HX711 board, mounted next to the load cell (short analog wires): 3V3, GND, DT, SCK", "circuit:HX"),
    "J6": ("Fork home + reach switches (KW4-3Z-3), each to GND (the ESP32's internal pull-ups)", "circuit:FSW"),
    "J7": ("ENABLE push button to GND: must be pressed to start motion from the radio link", "circuit:BTN"),
    "U1": ("E07 ESP32-S3-DevKitC-1 N16R8, left row J1: every signal and power pin is on this row", "circuit:ESP"),
    "U1A": ("ESP32-S3 right row J3, position for 22.86 mm row spacing (Espressif's footprint): support only (GND)", "circuit:ESP"),
    "U1B": ("ESP32-S3 right row J3, position for 25.4 mm row spacing: fit the socket in whichever matches your board", "circuit:ESP"),
    "U2": ("E14 TMC2209 V2.0 (StepStick), left row", "circuit:TMC"),
    "U3": ("E14 TMC2209 V2.0 (StepStick), right row: VM from VBAT, VIO from 3.3 V", "circuit:TMC"),
    "U4": ("E09 CJMCU-230 CAN transceiver: keeps its 120 ohm (the body is one end of the bus)", "circuit:BCAN"),
    "JP2": ("TMC2209 DIAG: a female-female jumper wire from the module's top-edge DIAG pin (StallGuard stall -> FRK-402)", "circuit:TMC"),
    "C1": ("100 uF 35 V at the TMC2209's VM (motor supply spikes)", None),
}


# shift the whole layout so the board's left edge (drawn at x = LEFT) is at x = 0
BOARD_W -= LEFT
MOUNT_HOLES = [(x - LEFT, y) for x, y in MOUNT_HOLES]
PARTS = [(r, f, v, x - LEFT, y, rot, n) for r, f, v, x, y, rot, n in PARTS]
ROUTE_PATHS = [(n, w, [(x - LEFT, y) for x, y in pts]) for n, w, pts in ROUTE_PATHS]
ROUTE_HOPS = [(n, (a[0] - LEFT, a[1]), (b[0] - LEFT, b[1])) for n, a, b in ROUTE_HOPS]
KEEPOUTS = [(x1 - LEFT, y1, x2 - LEFT, y2) for x1, y1, x2, y2 in KEEPOUTS]
TITLE_POS = (TITLE_POS[0] - LEFT, TITLE_POS[1])
