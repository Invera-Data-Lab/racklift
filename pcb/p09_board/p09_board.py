"""P09 swivel end-stop head: single-sided, hand-solderable L-shaped PCB under P04 (2 x A3144 Hall switches, 0 / 90 deg).

What it is: the board's data for pcb/make_pcb.py (pixi run pcb-p09), same format as pcb/leg_board/leg_board.py.
It replaces the printed P09 bridge: the board itself carries the A3144s at the CAD positions and is glued (thin VHB tape
or a dab of epoxy) to P04's underside where P09 sat. Pod frame (cad/build_option1_dual_legs.py): board top face at
z = 78.4 (P04's underside), bottom at 76.8; board frame x_board = x_pod + 18, y_board = 17.5 - y_pod.
  * the outline follows the free space under P04 for the whole 0-90 deg swivel sweep (checked every 15 deg against the
    exact solids): a block round each IC (to x -6.5, clear of the M4 nuts), a 6.8 mm neck past P04's bearing boss
    between them (|y| < 9.6), and a foot past P04's edge (y -16 .. -34) for the socket
  * the two A3144 lie flat on the COPPER side, branded face down to the swivel magnet, at (-11, +11) = 0 deg (S0) and
    (-11, -11) = 90 deg (S90), in the CAD orientation (4 mm along x); legs spread to 2.54 mm and lap-soldered onto pads
    (RackLift:TO92S_Flat_Lap_P2.54): S0's legs point +y (pads V G O from west to east), S90's point -y (O G V). The
    board's top stays flat (no solder joints) against P04
  * the foot sits under the leg hood (P10), only 1.4 mm below its inner wall, so nothing stands on top: the 4-wire cable
    lap-solders onto 4 copper-side pads (pin 1 east: 1 +5V, 2 GND, 3 S90, 4 S0, the leg board's J9 order) and leaves
    downward into free space (hot-glue strain relief); its other end has the JST-XH plug for J9. That order lines up with
    the ICs' pins, so only one crossing is left
  * 1 x 100 nF lying flat on copper-side pads too, right on the +5V / GND pair (one is plenty for two digital switches
    30 mm apart; there is no flat room for a second) The outputs are open collector: pulled up to
    3.3 V by the STM32's internal pull-ups
  * hand-routed (ROUTE_PATHS): one wire link, +5V over GND, as an insulated wire on the copper side (the top is
    against P04 there)
Rules for this tiny board: 0.6 mm signal / 0.8 mm supply tracks, 0.5 mm clearance, 0.6 mm from the edge.
"""

NAME = "p09_board"
TITLE = "RackLift5 P09 swivel end-stops"
REV = "A"
BOARD_W, BOARD_H = 15.0, 51.5
# pod (-18 .. -6.5, 9.6 .. 17.5) top block, a neck to x -11.2 past P04's bearing boss (|y| < 9.6), (-18 .. -6.5, -16 ..
# -9.6) bottom block, foot (-18 .. -3, -34 .. -16): all checked free for the whole swivel sweep
OUTLINE = [(0, 0), (11.5, 0), (11.5, 7.9), (6.8, 7.9), (6.8, 27.1), (11.5, 27.1), (11.5, 33.5), (15.0, 33.5),
           (15.0, 51.5), (0, 51.5)]
MOUNT_HOLES = []                         # glued to P04's underside (no room for a screw in the channel)
TITLE_SILK = False
MIN_TEXT_H = 0.6                         # printed pin letters (V G O) are 0.6 mm on this tiny board

SIGNAL_W = 0.6
NET_W = {"+5V": 0.8, "GND": 0.8}
CLEARANCE = 0.5
EDGE_CLEARANCE = 0.6
PAD_D = 1.9
PAD_LONG = 2.5

LIB = {
    "hall": "RackLift:TO92S_Flat_Lap_P2.54",
    # no room above the foot (the leg hood P10 is 1.4 mm over it): the cable's wires and the capacitors lap-solder onto
    # copper-side pads; the JST-XH is only at the leg board's end (J9)
    "cable": "RackLift:CableLap_1x04_P2.50",
    "c": "RackLift:C_Flat_Lap_P2.50",
    "hole": "MountingHole:MountingHole_2.2mm_M2",
}

BOTTOM = {"U1", "U2", "J1", "C1"}        # all on the copper side: flipped onto the bottom by the builder
PARTS = [
    ("U1", "hall", "A3144 S0", 7.0, 3.3, 0, {1: "+5V", 2: "GND", 3: "S0"}),
    ("U2", "hall", "A3144 S90", 7.0, 31.7, 180, {1: "+5V", 2: "GND", 3: "S90"}),
    ("J1", "cable", "CABLE TO LEG J9", 10.75, 45.6, 180, {1: "+5V", 2: "GND", 3: "S90", 4: "S0"}),
    ("C1", "c", "100nF", 7.04, 37.0, 0, {1: "GND", 2: "+5V"}),    # lies flat, body to the south (non-polar: pads swapped)
]

# Hand-routed (the autorouter leaves the middle pads stranded): every track, board frame, mm. The pin orders force one
# crossing: +5V jumps over GND with one wire link, clear of the IC bodies (no hole under a lap-soldered body).
SIG, PWR = 0.6, 0.8
ROUTE_PATHS = [
    # S0: top IC OUT north, along the top edge, down the west edge to J1 pin 4 (west end)
    ("S0", SIG, [(9.54, 3.3), (9.54, 1.1), (0.9, 1.1), (0.9, 42.0), (3.25, 44.35), (3.25, 45.6)]),
    # +5V: top IC VCC into the neck's west-middle lane, past the S90 IC's west side, down to the wire link
    ("+5V", PWR, [(4.46, 3.3), (4.46, 4.6), (2.6, 6.46), (2.6, 33.5), (2.75, 34.3)]),
    # GND: top IC GND under its body into the neck's east lane, down to the bottom IC's GND pad from the north
    ("GND", PWR, [(7.0, 3.3), (7.0, 5.6), (5.2, 7.4), (5.2, 28.6), (7.0, 30.4), (7.0, 31.7)]),
    # bottom row down to the socket pads (J1 turned: pin 4 S0 west .. pin 1 +5V east); S90 jogs east under its pad
    ("S90", SIG, [(4.46, 31.7), (4.46, 33.0), (5.2, 33.74), (5.2, 42.0), (5.75, 42.55), (5.75, 45.6)]),
    ("GND", PWR, [(7.0, 31.7), (7.0, 42.0), (8.25, 43.25), (8.25, 45.6)]),
    ("+5V", PWR, [(9.54, 31.7), (9.54, 42.0), (10.75, 43.21), (10.75, 45.6)]),
]
HOP_SIDE = "bottom"                       # the wire link runs on the copper side (the top is against P04)
# the one wire link: +5V jumps east over the S90 and GND tracks in the free strip between the S90 IC's pads (y < 33)
# and the capacitor (y > 35.7), so it touches no part body (an insulated wire lying on the copper side)
ROUTE_HOPS = [("+5V", (2.75, 34.3), (9.54, 34.3))]

PAD_TEXTS = ([(t, 7.0 + dx, 6.0, "F.SilkS", 0.8) for t, dx in (("V", -2.54), ("G", 0.0), ("O", 2.54))] +
             [(t, 7.0 + dx, 29.6, "F.SilkS", 0.6) for t, dx in (("O", -2.54), ("G", 0.0), ("V", 2.54))])

LABELS = [("J1", "J1"), ("S0", "U1"), ("S90", "U2")]
LABEL_SIZE = 1.0
SILK_SIZE = 0.8
MODULES = []

PIN_NAMES = {"U1": ["VCC", "GND", "OUT"], "U2": ["VCC", "GND", "OUT"]}
GOES_TO = {
    "J1": ("Cable pads (no room for a socket under the leg hood): the 4 wires lap-solder here; the cable's other end has the JST-XH plug for the leg board's J9 (P09 SW 5V G 90 0): +5V, GND, S90, S0", "circuit:H31"),
    "U1": ("E04 A3144 at 0 deg: lies flat under the board, branded face DOWN to the swivel magnet, legs bent flat onto V G O", "E04"),
    "U2": ("E04 A3144 at 90 deg: lies flat under the board, branded face DOWN, legs bent flat onto V G O", "E04"),
    "C1": ("H67 100 nF: A3144 supply decoupling", "H67"),
}
