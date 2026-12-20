"""Fully dimensioned machining drawings (A3, PDF + SVG) for the LATHE and CNC parts only, from the CAD's own numbers.

    pixi run python cad/export_machining_drawings.py [--out DIR]

Every hole is located from a datum, with size, depth, thread / counterbore / pocket, every diameter with its fit
(H7 / g6 / h9), every length, chamfers, surface finish on bearing seats, material, quantity and general tolerances.
Values come from generator/params_v3.py (crossing pivot), cad/build_t_slot_option1.py (swivel axle stack) and
cad/build_option1_crossing.py (bracket plate, deadbolt) - so the drawings follow the model.

Output: DIR/<ID>.svg + DIR/<ID>.pdf (rsvg-convert), DIR/ALL_machined_parts.pdf, DIR/<ID>.step (3D, for CAM)
"""
import argparse
import math
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "generator"))
import params_v3 as PV                     # noqa: E402

DATE = "2026-12-14"
ROWS, COLS = 2, 2                          # build size: 2 rows x 2 columns of racks (bays)
RACKS = ROWS * COLS
CROSSINGS = RACKS * 2                      # each bay's vertical rail crosses the lower + upper horizontal rail
PODS = 2                                   # one robot = 2 swivel pods
QTY_X = f"{CROSSINGS} pcs  (1 per crossing x {CROSSINGS} crossings, {ROWS} rows x {COLS} columns = {RACKS} racks)"
QTY_P = f"{PODS} pcs  (1 per pod x {PODS} pods, 1 robot)"
PROJECT = "RackLift5"
GENERAL = ["Dimensions in mm. ISO 3rd-angle projection.",
           "General tolerances ISO 2768-mK unless stated.",
           "Break all sharp edges 0.3 x 45 deg, deburr.",
           "Surface finish Ra 3.2 unless stated."]

# ---------------------------------------------------------------- part data (from the CAD) -------------------------------
H = PV.TT_HOUSING
SPIGOT_L = H["spigot"][1] - H["spigot"][0]           # 9.5
FLANGE_L = H["flange"][1] - H["flange"][0]           # 5.0
BODY_L = H["body"][1] - H["body"][0]                 # 10.0
SEAT_A = H["bore"][0][1] - H["bore"][0][0]           # 8.0
SHOULDER = H["bore"][1][1] - H["bore"][1][0]         # 8.0
SEAT_B = H["bore"][2][1] - H["bore"][2][0]           # 8.5
ROTOR_T, ROTOR_D = PV.TT_ROTOR[1] - PV.TT_ROTOR[0], 2 * PV.TT_ROTOR[2]     # 6, 42
HEX_R = 7.65                                         # hex pocket corner radius (crossing_parts)
HEX_AF = 2 * HEX_R * math.cos(math.radians(30))      # 13.25 across flats
HEX_DEPTH = 5.6
SCREW_X = PV.TT_SCREW_Z                              # 14
CB_D, CB_DEPTH = 2 * PV.TT_ACCESS_R, 3.0             # 10 x 3 counterbore
PLATE = 96.0                                         # FX-BKT 96 x 96 x 10
PLATE_T = 10.0
SPIGOT_HOLE_D = 2 * PV.TT_SPIGOT_HOLE_R              # 27.10
PCD = 2 * PV.TT_M4_R                                 # 36
PIN_R, SLOT_W = 36.0, 2 * (5.0 + 0.2)                # stop-pin slot radius / width 10.4
DEADBOLT_HOLE_D = 5.4


# ---------------------------------------------------------------- SVG sheet helpers -------------------------------------
class Sheet:
    W, Hh = 420.0, 297.0

    def __init__(self):
        self.el = []
        self.crit_end = 24.0

    def add(self, s):
        self.el.append(s)

    def line(self, x1, y1, x2, y2, cls="vis"):
        self.add(f'<line class="{cls}" x1="{x1:.3f}" y1="{y1:.3f}" x2="{x2:.3f}" y2="{y2:.3f}"/>')

    def rect(self, x, y, w, h, cls="vis"):
        self.add(f'<rect class="{cls}" x="{x:.3f}" y="{y:.3f}" width="{w:.3f}" height="{h:.3f}"/>')

    def circle(self, cx, cy, r, cls="vis"):
        self.add(f'<circle class="{cls}" cx="{cx:.3f}" cy="{cy:.3f}" r="{r:.3f}"/>')

    def poly(self, pts, cls="vis", close=True):
        p = " ".join(f"{x:.3f},{y:.3f}" for x, y in pts)
        self.add(f'<{"polygon" if close else "polyline"} class="{cls}" points="{p}"/>')

    def path(self, d, cls="vis"):
        self.add(f'<path class="{cls}" d="{d}"/>')

    def text(self, x, y, s, size=3.0, anchor="start", cls="", rot=0, bold=False):
        tr = f' transform="rotate({rot} {x:.3f} {y:.3f})"' if rot else ""
        w = ' font-weight="700"' if bold else ""
        s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        self.add(f'<text class="{cls}" x="{x:.3f}" y="{y:.3f}" font-size="{size}" text-anchor="{anchor}"{tr}{w}>{s}</text>')

    def arrow(self, x, y, ang):
        a = 2.2
        p1 = (x + a * math.cos(ang + 0.32), y + a * math.sin(ang + 0.32))
        p2 = (x + a * math.cos(ang - 0.32), y + a * math.sin(ang - 0.32))
        self.add(f'<polygon class="arr" points="{x:.3f},{y:.3f} {p1[0]:.3f},{p1[1]:.3f} {p2[0]:.3f},{p2[1]:.3f}"/>')

    def dim_h(self, x1, x2, y_feat1, y_feat2, y_dim, label, size=2.8):
        """horizontal dimension between x1, x2 (features at y_feat*), dimension line at y_dim"""
        for x, yf in ((x1, y_feat1), (x2, y_feat2)):
            s = 1 if y_dim > yf else -1
            self.line(x, yf + s * 0.8, x, y_dim + s * 1.5, "ext")
        self.line(x1, y_dim, x2, y_dim, "dim")
        self.arrow(x1, y_dim, 0.0)
        self.arrow(x2, y_dim, math.pi)
        self.text((x1 + x2) / 2, y_dim - 1.0, label, size, "middle", "dt")

    def dim_v(self, y1, y2, x_feat1, x_feat2, x_dim, label, size=2.8):
        for y, xf in ((y1, x_feat1), (y2, x_feat2)):
            s = 1 if x_dim > xf else -1
            self.line(xf + s * 0.8, y, x_dim + s * 1.5, y, "ext")
        self.line(x_dim, y1, x_dim, y2, "dim")
        self.arrow(x_dim, y1, math.pi / 2)
        self.arrow(x_dim, y2, -math.pi / 2)
        self.text(x_dim - 1.0, (y1 + y2) / 2, label, size, "middle", "dt", rot=-90)

    def leader(self, x, y, tx, ty, label, size=2.8):
        self.line(x, y, tx, ty, "dim")
        ang = math.atan2(ty - y, tx - x)
        self.arrow(x, y, ang)
        ln = max(len(label) * size * 0.50, 8)
        self.line(tx, ty, tx + ln, ty, "dim")
        self.text(tx + 0.5, ty - 1.0, label, size, "start", "dt")

    def svg(self):
        style = """
  text { font-family: Helvetica, Arial, sans-serif; fill: #0f172a; }
  .vis { fill: none; stroke: #0f172a; stroke-width: 0.45; stroke-linejoin: round; }
  .thin { fill: none; stroke: #0f172a; stroke-width: 0.25; }
  .hid { fill: none; stroke: #64748b; stroke-width: 0.25; stroke-dasharray: 1.6,1.0; }
  .ctr { fill: none; stroke: #b91c1c; stroke-width: 0.2; stroke-dasharray: 5,1,1,1; }
  .ext { stroke: #1d4ed8; stroke-width: 0.18; }
  .dim { fill: none; stroke: #1d4ed8; stroke-width: 0.2; }
  .arr { fill: #1d4ed8; }
  .dt { fill: #1d4ed8; }
  .frame { fill: none; stroke: #0f172a; stroke-width: 0.7; }
  .cell { fill: none; stroke: #0f172a; stroke-width: 0.3; }
  .hatch { fill: url(#h); stroke: #0f172a; stroke-width: 0.45; }
  .grey { fill: #64748b; }
  .warn { fill: #b45309; }"""
        defs = ('<defs><pattern id="h" patternUnits="userSpaceOnUse" width="1.6" height="1.6" patternTransform="rotate(45)">'
                '<line x1="0" y1="0" x2="0" y2="1.6" stroke="#0f172a" stroke-width="0.22"/></pattern></defs>')
        return ('<?xml version="1.0" encoding="utf-8"?>\n<svg xmlns="http://www.w3.org/2000/svg" width="420mm" height="297mm" '
                f'viewBox="0 0 420 297"><style>{style}</style>{defs}<rect x="0" y="0" width="420" height="297" fill="#ffffff"/>'
                + "\n".join(self.el) + "</svg>")


def frame_and_title(s, pid, name, material, qty, process, scale, notes, critical):
    s.rect(8, 8, 404, 281, "frame")
    # title block (bottom right)
    x0, y0, w, h = 252, 216, 160, 73
    s.rect(x0, y0, w, h, "cell")
    for yy in (y0 + 14, y0 + 24, y0 + 34, y0 + 44, y0 + 54, y0 + 64):
        s.line(x0, yy, x0 + w, yy, "cell")
    s.line(x0 + 80, y0 + 14, x0 + 80, y0 + h, "cell")
    s.text(x0 + 3, y0 + 6.5, f"{pid}  {name}", 4.4, bold=True)
    s.text(x0 + 3, y0 + 11.5, f"{PROJECT} - machining drawing", 2.6, cls="grey")
    cells = [("PART ID", pid), ("PROCESS", process), ("MATERIAL", material), ("QTY TO MAKE", qty), ("SCALE", scale),
             ("UNITS / PROJ.", "mm / ISO 3rd angle"), ("DATE", DATE), ("GEN. TOL.", "ISO 2768-mK"),
             ("SHEET", "1 / 1"), ("DRAWN FROM", "RackLift5 CAD (exact model values)")]
    for i, (k, v) in enumerate(cells):
        cx = x0 + (0 if i % 2 == 0 else 80)
        cy = y0 + 14 + (i // 2) * 10
        s.text(cx + 2, cy + 3.6, k, 2.0, cls="grey")
        s.text(cx + 2, cy + 8.2, v, 2.9 if len(v) < 34 else 2.4, cls="warn" if k == "QTY TO MAKE" else "", bold=(k == "QTY TO MAKE"))
    # notes (bottom left)
    s.rect(12, 216, 236, 73, "cell")
    s.text(15, 222, "NOTES", 3.0, bold=True)
    yy = 227.5
    for n in GENERAL + notes:
        s.text(15, yy, "- " + n, 2.55)
        yy += 4.1
    # critical (right column above title block)
    s.rect(252, 12, 160, 200, "cell")
    s.text(255, 18, "CRITICAL FEATURES / CHECK", 3.0, bold=True)
    yy = 24
    for c in critical:
        for k, ln in enumerate(wrap(c, 62)):
            s.text(255, yy, ("- " if k == 0 else "  ") + ln, 2.55, cls="warn" if c.startswith("!") else "")
            yy += 4.0
        yy += 0.6
    s.crit_end = yy


def wrap(t, n):
    out, cur = [], ""
    for w in t.split():
        if len(cur) + len(w) + 1 > n:
            out.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    return out + ([cur] if cur else [])


# ---------------------------------------------------------------- turned parts (axis horizontal) ------------------------
def turned(s, ox, oy, k, outer, bores, label_outer, label_bore, ends=None, title="SECTION A-A (half section)"):
    """outer: [(length, dia)], bores: [(length, dia)] from the left end (dia 0 = solid).  Top half sectioned.
    label_outer / label_bore: labels per segment (None = no label).  ends: callouts for the end features."""
    L = sum(l for l, _ in outer)
    s.text(ox, oy - max(d for _, d in outer) / 2 * k - 8 - 5 * sum(1 for lab in label_outer if lab), title, 2.8, bold=True)
    s.line(ox - 6, oy, ox + L * k + 6, oy, "ctr")
    # outline (both halves) + bore (hidden lower half, section upper half)
    def prof(segs):
        pts, x = [], 0.0
        for l, d in segs:
            pts += [(x, d / 2), (x + l, d / 2)]
            x += l
        return pts
    po, pb = prof(outer), prof(bores)
    # upper half section polygon: outer top, back along bore top
    up = [(ox + x * k, oy - r * k) for x, r in po]
    bb = [(ox + x * k, oy - r * k) for x, r in reversed(pb)]
    s.poly(up + bb, "hatch")
    # lower half: outside view, bore hidden
    lo = [(ox + x * k, oy + r * k) for x, r in po]
    s.poly([(ox, oy)] + lo + [(ox + L * k, oy)], "vis", close=False)
    if any(d > 0 for _, d in bores):
        s.poly([(ox + x * k, oy + r * k) for x, r in pb], "hid", close=False)
    for x, _ in po[::2][1:]:
        pass
    # step lines in lower half
    x = 0.0
    for i, (l, d) in enumerate(outer[:-1]):
        x += l
        d2 = outer[i + 1][1]
        s.line(ox + x * k, oy, ox + x * k, oy + max(d, d2) / 2 * k, "vis")
    s.line(ox, oy, ox, oy + outer[0][1] / 2 * k, "vis")
    s.line(ox + L * k, oy, ox + L * k, oy + outer[-1][1] / 2 * k, "vis")
    # diameters (outer) above the part, stacked; bore diameters below the length dimensions, stacked
    top = max(d for _, d in outer) / 2
    n_out = sum(1 for lab in label_outer if lab)
    x, j = 0.0, 0
    for (l, d), lab in zip(outer, label_outer):
        if lab:
            xc = ox + (x + l / 2) * k
            s.leader(xc, oy - d / 2 * k, xc + 5, oy - top * k - 6 - 5 * (n_out - 1 - j), lab)
            j += 1
        x += l
    x, j = 0.0, 0
    bot0 = max(d for _, d in outer) / 2 * k + (24 if len(outer) > 1 else 16)
    for (l, d), lab in zip(bores, label_bore):
        if lab and d > 0:
            xc = ox + (x + l / 2) * k
            s.leader(xc, oy + d / 2 * k, xc + 5, oy + bot0 + 5 * j, lab, 2.6)
            j += 1
        x += l
    # chain of lengths (outer) below, then overall
    bot = max(d for _, d in outer) / 2 * k
    x = 0.0
    for i, (l, d) in enumerate(outer):
        if len(outer) > 1:
            s.dim_h(ox + x * k, ox + (x + l) * k, oy + d / 2 * k, oy + d / 2 * k, oy + bot + 8, f"{l:g}")
        x += l
    s.dim_h(ox, ox + L * k, oy + outer[0][1] / 2 * k, oy + outer[-1][1] / 2 * k, oy + bot + (16 if len(outer) > 1 else 8),
            f"{L:g}" + ("" if len(outer) > 1 else ""))
    return L


# ---------------------------------------------------------------- the parts ---------------------------------------------
def m11(out):
    s = Sheet()
    k = 2.8
    ox, oy = 45, 105
    outer = [(SPIGOT_L, 27.0), (FLANGE_L, 45.0), (BODY_L, 27.0)]
    bores = [(SEAT_A - 0.0, 22.0), (SHOULDER, 18.0), (SEAT_B, 22.0)]
    # bore runs from the spigot end: seat A starts at the spigot face
    turned(s, ox, oy, k, outer, bores,
           ["Ø27 g6 (-0.007/-0.020)", "Ø45", "Ø27"], ["Ø22 H7 (+0.021/0) Ra 0.8", "Ø18", "Ø22 H7 (+0.021/0) Ra 0.8"])
    # bore depths along the top
    yb = oy - 22 / 2 * k
    s.dim_h(ox, ox + SEAT_A * k, yb, yb, oy - 4, f"{SEAT_A:g} (seat A)", 2.4)
    s.dim_h(ox + SEAT_A * k, ox + (SEAT_A + SHOULDER) * k, oy - 9 * k, oy - 9 * k, oy - 14, f"{SHOULDER:.2f} ±0.02", 2.4)
    s.dim_h(ox + (SEAT_A + SHOULDER) * k, ox + (SEAT_A + SHOULDER + SEAT_B) * k, yb, yb, oy - 4, f"{SEAT_B:g} (seat B)", 2.4)
    s.text(ox - 30, oy + 3, "spigot end", 2.4, cls="grey")
    s.text(ox - 30, oy + 6.5, "(into bracket)", 2.4, cls="grey")
    # end view: flange with 4 holes on PCD
    cx, cy, ke = 195, 95, 1.5
    s.text(cx - 40, cy - 44, "VIEW B (from the body end) - scale 1.5:1", 2.8, bold=True)
    s.circle(cx, cy, 22.5 * ke)
    s.circle(cx, cy, 13.5 * ke, "thin")
    s.circle(cx, cy, 11.0 * ke)
    s.circle(cx, cy, PCD / 2 * ke, "ctr")
    s.line(cx - 38, cy, cx + 38, cy, "ctr")
    s.line(cx, cy - 38, cx, cy + 38, "ctr")
    for a in (45, 135, 225, 315):
        hx, hy = cx + PCD / 2 * ke * math.cos(math.radians(a)), cy - PCD / 2 * ke * math.sin(math.radians(a))
        s.circle(hx, hy, 2.25 * ke)
    hx, hy = cx + PCD / 2 * ke * math.cos(math.radians(45)), cy - PCD / 2 * ke * math.sin(math.radians(45))
    hx3, hy3 = cx - PCD / 2 * ke * 0.7071, cy + PCD / 2 * ke * 0.7071
    s.leader(hx3 - 2, hy3 + 2, cx - 46, cy + 45, "4x Ø4.5 THRU, PCD Ø36, at 45/135/225/315 deg")
    s.leader(cx - 22.5 * ke * 0.7071, cy + 22.5 * ke * 0.7071, cx - 46, cy + 51, "Ø45 flange OD")
    s.dim_h(cx - 13.5 * ke, cx + 13.5 * ke, cy, cy, cy - 40, "Ø27 (body)", 2.4)
    frame_and_title(s, "M11", "Crossing pivot housing (608ZZ duplex)", "6061-T6 aluminium, Ø50 bar", QTY_X,
                    "LATHE (+ drill PCD)", "2.8:1 / 1.5:1",
                    ["Bearing seats: 2x 608ZZ (8 x 22 x 7), light press fit.", "Drill the 4 flange holes after turning, use a PCD jig.",
                     "Mark M11 + serial on the flange (scribe / letter punch)."],
                    ["! Ø22 H7 seats (+0.021/0), Ra 0.8, coaxial to each other within 0.01 (turn both in one setup if possible).",
                     "! Ø27 g6 spigot (-0.007/-0.020): fits the Ø27.10 H7 bore of the bracket (FX-BKT).",
                     "! Shoulder length 8.00 ±0.02 between the two seats: MEASURE it and record it - the inner-race spacer M14 is "
                     "made 0.05 shorter than this measured value (sets the bearing preload).",
                     "Shoulder faces square to the axis within 0.01.",
                     "Flange face square to the axis within 0.02 (it bolts flat on the bracket).",
                     "Seat A 8.0 deep from the spigot face, seat B 8.5 deep from the body end: the bearing pair (centres 15 apart) is centred on the flange.",
                     "Overall length 24.5 = spigot 9.5 + flange 5 + body 10."])
    return s


def m01(out):
    s = Sheet()
    k = 3.0
    ox, oy = 25, 95
    L = 69.0
    turned(s, ox, oy, k, [(L, 8.0)], [(L, 0.0)], ["Ø8 h9 (0/-0.036)"], [None], title="VIEW (full length)")
    for x0, sgn in ((0.0, 1), (L, -1)):
        xa = ox + x0 * k
        s.line(xa, oy - 1.65 * k, xa + sgn * 12 * k, oy - 1.65 * k, "hid")
        s.line(xa, oy + 1.65 * k, xa + sgn * 12 * k, oy + 1.65 * k, "hid")
        s.line(xa + sgn * 12 * k, oy - 1.65 * k, xa + sgn * 12 * k, oy + 1.65 * k, "hid")
        s.line(xa, oy - 2.0 * k, xa + sgn * 10 * k, oy - 2.0 * k, "thin")
    s.leader(ox + 4 * k, oy - 1.65 * k, ox + 40, oy - 34, "M4-6H x 10 deep, tap drill Ø3.3 x 12 deep - BOTH ENDS")
    s.dim_h(ox, ox + 12 * k, oy + 1.65 * k, oy + 1.65 * k, oy + 22, "12 (drill)")
    s.dim_h(ox + (L - 10) * k, ox + L * k, oy + 2 * k, oy + 2 * k, oy + 22, "10 (thread)")
    s.leader(ox + L * k, oy - 4 * k, ox + L * k - 30, oy - 26, "C0.5 x 45 deg, both ends")
    frame_and_title(s, "M01", "Common swivel axle (P04-AX1)", "Bright mild steel or silver steel Ø8 (NOT hardened rod)",
                    QTY_P, "LATHE (face, chamfer, drill, tap)", "3:1",
                    ["Cut from Ø8 h9 ground bar, face both ends to length.", "Tap both ends M4 (6H), thread 10 deep, drill 12 deep.",
                     "The 2x 608ZZ (8 mm bore) slide on it: keep the h9 diameter clean, no burrs."],
                    ["! Ø8 h9 (0/-0.036) over the full length (608ZZ bore fit).",
                     "Length 69.0 ±0.05, faces square to the axis.",
                     "! M4 threads on the axis (concentric within 0.1) - the end screws clamp the bearing stack.",
                     "Material must be soft enough to tap: bright mild steel / silver steel, not a hardened linear rod."])
    return s


def spacer(pid, name, length, qty, extra, tol="±0.05"):
    s = Sheet()
    k = 6.0
    ox, oy = 50, 100
    turned(s, ox, oy, k, [(length, 12.0)], [(length, 8.2)], ["Ø12 (-0.05/-0.15)"], ["Ø8.2 (+0.1/0) bore"])
    s.text(ox, oy + 76, f"LENGTH {length:g} {tol}", 3.6, bold=True)
    # end view
    cx, cy = ox + length * k + 70, oy
    s.text(cx - 40, cy - 45, "END VIEW - 6:1", 2.8, bold=True)
    s.circle(cx, cy, 6.0 * k)
    s.circle(cx, cy, 4.1 * k)
    s.line(cx - 45, cy, cx + 45, cy, "ctr")
    s.line(cx, cy - 45, cx, cy + 45, "ctr")
    s.dim_h(cx - 6 * k, cx + 6 * k, cy, cy, cy + 44, "Ø12", 2.6)
    s.dim_h(cx - 4.1 * k, cx + 4.1 * k, cy, cy, cy + 52, "Ø8.2", 2.6)
    frame_and_title(s, pid, name, "Steel tube 12 x 8.2 (or turned from Ø12 bar)", qty, "LATHE (part off, face)", "6:1",
                    ["Faces flat and parallel; deburr the bore (it slides on the Ø8 axle / M8 bolt)."] + extra,
                    [f"! Length {length:g} {tol}, faces parallel within 0.02 and square to the bore.",
                     "Bore Ø8.2 (+0.1/0): slip fit on Ø8 h9.",
                     "OD Ø12: bears on the 608ZZ inner race only (inner race OD ~12.1) - do not make the OD larger."])
    return s


def m17(out):
    s = Sheet()
    k = 8.0
    ox, oy = 40, 100
    # from build_deadbolt_parts: Ø5 x 12.5 pin, collar Ø7.6 x 1.6 at 5.5 .. 7.1 from the bottom (lower) end
    outer = [(5.5, 5.0), (1.6, 7.6), (12.5 - 7.1, 5.0)]
    turned(s, ox, oy, k, outer, [(12.5, 0.0)], ["Ø5 h8 (0/-0.018)", "Ø7.6", "Ø5 h8"], [None, None, None], title="VIEW")
    s.leader(ox, oy + 2.5 * k, ox + 10, oy + 64, "C0.5 x 45 deg lead-in (bottom end, enters the Ø5.4 hole)")
    s.text(ox, oy + 74, "Bottom end = LEFT: drops 5.0 into the bracket's Ø5.4 hole.  Top end: C0.3.", 2.6, cls="grey")
    # top (end) view, looking down the axis from the top end
    cx, cy = ox + 12.5 * k + 75, oy
    s.text(cx - 40, cy - 45, "TOP VIEW (from the top end) - 8:1", 2.8, bold=True)
    s.circle(cx, cy, 3.8 * k)                       # collar Ø7.6
    s.circle(cx, cy, 2.5 * k, "hid")                # pin Ø5 below the collar
    s.line(cx - 40, cy, cx + 40, cy, "ctr")
    s.line(cx, cy - 40, cx, cy + 40, "ctr")
    s.dim_h(cx - 3.8 * k, cx + 3.8 * k, cy, cy, cy + 40, "Ø7.6 collar", 2.6)
    s.dim_h(cx - 2.5 * k, cx + 2.5 * k, cy, cy, cy + 48, "Ø5 h8 pin", 2.6)
    frame_and_title(s, "M17", "Crossing deadbolt pin (centre-presence lock)", "Silver steel Ø8 (turned), harden + temper optional",
                    QTY_X, "LATHE", "8:1",
                    ["Turned from Ø8 bar in one piece (collar integral).", "Light compression spring sits on the collar (upper side)."],
                    ["! Ø5 h8 (0/-0.018): slides in the Ø5.4 bracket holes (0.4 mm clearance) and its printed guide.",
                     "Collar Ø7.6 x 1.6 at 5.5 from the bottom end (spring seat + lift point).",
                     "Total length 12.5 ±0.05; bottom end C0.5 lead-in."])
    return s


def m10(out):
    s = Sheet()
    k = 2.6
    cx, cy = 80, 95
    s.text(20, 26, "VIEW A (bracket side, counterbores visible) - scale 2.6:1", 2.8, bold=True)
    s.circle(cx, cy, ROTOR_D / 2 * k)
    s.circle(cx, cy, 4.1 * k)
    pts = [(cx + HEX_R * k * math.cos(math.radians(60 * i)), cy - HEX_R * k * math.sin(math.radians(60 * i))) for i in range(6)]
    s.poly(pts, "hid")
    for x in (-SCREW_X, SCREW_X):
        s.circle(cx + x * k, cy, 2.75 * k)
        s.circle(cx + x * k, cy, CB_D / 2 * k)
    s.line(cx - 62, cy, cx + 62, cy, "ctr")
    s.line(cx, cy - 62, cx, cy + 62, "ctr")
    s.dim_h(cx - SCREW_X * k, cx + SCREW_X * k, cy, cy, cy + 64, f"{2 * SCREW_X:g} (hole centres, ±0.05)")
    s.dim_h(cx - ROTOR_D / 2 * k, cx + ROTOR_D / 2 * k, cy, cy, cy + 72, f"Ø{ROTOR_D:g} OD")
    # hex across-flats dimension (flats are horizontal: corners on the hole axis)
    af = HEX_AF / 2 * k
    s.dim_v(cy - af, cy + af, cx - HEX_R * k * 0.5, cx - HEX_R * k * 0.5, cx - 30, f"{HEX_AF:.2f} AF", 2.4)
    s.leader(cx + SCREW_X * k + 2.75 * k * 0.7, cy - 2.75 * k * 0.7, cx + 60, cy - 42, "2x Ø5.5 THRU")
    s.leader(cx + SCREW_X * k + CB_D / 2 * k * 0.7, cy - CB_D / 2 * k * 0.7, cx + 60, cy - 34, "CBORE Ø10 x 3.0 deep (this side)")
    s.leader(cx + 3, cy - 3, cx + 60, cy - 26, "Ø8.2 THRU (centre)")
    s.leader(cx + HEX_R * k * 0.5, cy - HEX_R * k * 0.87, cx + 60, cy - 18, f"HEX POCKET {HEX_AF:.2f} AF x {HEX_DEPTH:g} deep")
    s.text(cx + 61, cy - 14, "(from the RAIL side = far face)", 2.4, cls="dt")
    s.text(20, cy + 84, "Hex: two corners on the hole axis (flats parallel to it); pocket on the face opposite the counterbores.", 2.4, cls="grey")
    # section through the thickness
    sx, sy, ks = 160, 150, 2.0
    s.text(sx, sy - 22, "SECTION B-B (through the holes) - 2:1", 2.8, bold=True)
    w = ROTOR_D / 2 * ks
    t = ROTOR_T * ks
    s.rect(sx, sy, 2 * w, t, "hatch")
    # cut-outs: centre hole + hex pocket (rail side = bottom), counterbore holes (bracket side = top)
    s.rect(sx + w - HEX_AF / 2 * ks, sy + t - HEX_DEPTH * ks, HEX_AF * ks, HEX_DEPTH * ks, "thin")
    s.add(f'<rect x="{sx + w - HEX_AF / 2 * ks:.3f}" y="{sy + t - HEX_DEPTH * ks:.3f}" width="{HEX_AF * ks:.3f}" height="{HEX_DEPTH * ks:.3f}" fill="#fff" stroke="#0f172a" stroke-width="0.4"/>')
    s.add(f'<rect x="{sx + w - 4.1 * ks:.3f}" y="{sy:.3f}" width="{8.2 * ks:.3f}" height="{t:.3f}" fill="#fff" stroke="#0f172a" stroke-width="0.4"/>')
    for x in (-SCREW_X, SCREW_X):
        hx = sx + w + x * ks
        s.add(f'<rect x="{hx - CB_D / 2 * ks:.3f}" y="{sy:.3f}" width="{CB_D * ks:.3f}" height="{CB_DEPTH * ks:.3f}" fill="#fff" stroke="#0f172a" stroke-width="0.4"/>')
        s.add(f'<rect x="{hx - 2.75 * ks:.3f}" y="{sy:.3f}" width="{5.5 * ks:.3f}" height="{t:.3f}" fill="#fff" stroke="#0f172a" stroke-width="0.4"/>')
    s.dim_v(sy, sy + t, sx, sx, sx - 6, f"{ROTOR_T:g}")
    s.dim_v(sy, sy + CB_DEPTH * ks, sx + w + SCREW_X * ks + 5 * ks, sx + w + SCREW_X * ks + 5 * ks, sx + 2 * w + 5, f"{CB_DEPTH:g}", 2.4)
    s.dim_v(sy + t - HEX_DEPTH * ks, sy + t, sx + w - HEX_AF / 2 * ks, sx + w - HEX_AF / 2 * ks, sx + w - 22, f"{HEX_DEPTH:g}", 2.4)
    s.text(sx, sy + t + 6, "top = bracket side (counterbores), bottom = rail side (hex pocket)", 2.4, cls="grey")
    frame_and_title(s, "M10 (XP-ROT)", "Crossing rotor disc", "6061-T6 aluminium plate 6 mm", QTY_X,
                    "CNC MILL (or laser + mill the pocket)", "2.6:1 / 2:1",
                    ["Datum: centre of the Ø8.2 hole. Hole centres on the diameter that runs along the rail.",
                     "Screws: 2x M5 x 10 button head (ISO 7380) into V-slot T-nuts; M8 x 45 hex bolt head sits in the pocket."],
                    [f"! Hex pocket {HEX_AF:.2f} AF (+0.10/0) x {HEX_DEPTH:g} deep: holds the M8 bolt head (13 AF) so it cannot turn.",
                     "! Ø8.2 centre hole concentric to the Ø42 OD within 0.05.",
                     f"2x Ø5.5 THRU at ±{SCREW_X:g} from centre, counterbore Ø10 x 3.0 from the bracket side (button heads flush).",
                     "Faces flat within 0.05 (it clamps the rail piece)."])
    return s


def fx_bkt(out):
    s = Sheet()
    k = 1.45
    cx, cy = 95, 100
    s.text(18, 22, "TOP VIEW - scale 1.45:1   (datum: centre of the Ø27.10 bore; X right, Y up)", 2.8, bold=True)
    h = PLATE / 2 * k
    s.rect(cx - h, cy - h, 2 * h, 2 * h)
    s.line(cx - h - 5, cy, cx + h + 5, cy, "ctr")
    s.line(cx, cy - h - 5, cx, cy + h + 5, "ctr")
    s.circle(cx, cy, SPIGOT_HOLE_D / 2 * k)
    s.circle(cx, cy, PCD / 2 * k, "ctr")
    holes = []
    for a in (45, 135, 225, 315):
        x, y = PCD / 2 * math.cos(math.radians(a)), PCD / 2 * math.sin(math.radians(a))
        s.circle(cx + x * k, cy - y * k, 1.65 * k)
        holes.append((x, y))
    ro, ri, re = (PIN_R + SLOT_W / 2) * k, (PIN_R - SLOT_W / 2) * k, SLOT_W / 2 * k

    def pt(r, a):
        return cx + r * math.cos(math.radians(a)), cy - r * math.sin(math.radians(a))
    p1, p2, p3, p4 = pt(ro, 180), pt(ro, 270), pt(ri, 270), pt(ri, 180)
    s.path(f"M {p1[0]:.3f} {p1[1]:.3f} A {ro:.3f} {ro:.3f} 0 0 0 {p2[0]:.3f} {p2[1]:.3f} "
           f"A {re:.3f} {re:.3f} 0 0 0 {p3[0]:.3f} {p3[1]:.3f} A {ri:.3f} {ri:.3f} 0 0 1 {p4[0]:.3f} {p4[1]:.3f} "
           f"A {re:.3f} {re:.3f} 0 0 0 {p1[0]:.3f} {p1[1]:.3f} Z")
    s.circle(cx, cy, PIN_R * k, "ctr")
    for x, y in ((36.0, 0.0), (0.0, 36.0)):
        s.circle(cx + x * k, cy - y * k, DEADBOLT_HOLE_D / 2 * k)
    # tags on the drawing (match the hole table)
    s.text(cx + 3, cy - 3, "A", 3.0, cls="dt", bold=True)
    for i, (x, y) in enumerate(holes):
        s.text(cx + x * k + 2.6, cy - y * k - 2.0, f"B{i + 1}", 2.6, cls="dt", bold=True)
    s.text(cx + 36 * k + 4, cy - 3, "C1", 2.6, cls="dt", bold=True)
    s.text(cx + 2.5, cy - 36 * k - 4, "C2", 2.6, cls="dt", bold=True)
    sx_, sy_ = pt(PIN_R * k, 225)
    s.text(sx_ - 12, sy_ + 2, "S", 3.0, cls="dt", bold=True)
    s.dim_h(cx - h, cx + h, cy + h, cy + h, cy + h + 8, f"{PLATE:g}")
    s.dim_v(cy - h, cy + h, cx - h, cx - h, cx - h - 8, f"{PLATE:g}")
    # slot dimensions
    s.dim_h(cx - (PIN_R + SLOT_W / 2) * k, cx - (PIN_R - SLOT_W / 2) * k, cy + 2, cy + 2, cy + 12, "10.4", 2.4)
    s.text(cx - (PIN_R + SLOT_W / 2) * k, cy + 18, "slot R36 (on centre)", 2.4, cls="dt")
    # hole table (right of the plate)
    tx, ty = 172, 28
    s.text(tx, ty, "HOLE TABLE  (X, Y from datum A)", 2.9, bold=True)
    cols = (tx, tx + 9, tx + 52, tx + 66)
    for c, txt in zip(cols, ("TAG", "SIZE / TYPE", "X", "Y")):
        s.text(c, ty + 6, txt, 2.3, cls="grey")
    rows = [("A", "Ø27.10 H7 THRU", "0.000", "0.000")] + \
           [(f"B{i + 1}", "M4 THRU (drill Ø3.3)", f"{x:+.3f}", f"{y:+.3f}") for i, (x, y) in enumerate(holes)] + \
           [("C1", "Ø5.4 THRU", "+36.000", "0.000"), ("C2", "Ø5.4 THRU", "0.000", "+36.000")]
    yy = ty + 6
    for r in rows:
        yy += 4.2
        for c, txt in zip(cols, r):
            s.text(c, yy, txt, 2.4)
    yy += 7
    s.text(tx, yy, "SLOT S (THRU)", 2.9, bold=True)
    for ln in ("Arc on R36 about A, from 180 deg to 270 deg", "(from X -36, Y 0  to  X 0, Y -36)",
               "Width 10.4 (R31.8 inner / R41.2 outer)", "Full-round ends R5.2, centres at", "(-36, 0) and (0, -36)  +-0.05"):
        yy += 4.0
        s.text(tx, yy, ln, 2.4)
    # side view
    yy += 12
    s.text(tx, yy, "SIDE VIEW (1:1)", 2.6, bold=True)
    s.rect(tx, yy + 4, PLATE * 0.75, PLATE_T, "hatch")
    s.dim_v(yy + 4, yy + 4 + PLATE_T, tx + PLATE * 0.75, tx + PLATE * 0.75, tx + PLATE * 0.75 + 5, f"{PLATE_T:g}", 2.4)
    frame_and_title(s, "FX-BKT", "Crossing bracket plate (Option 1 crossing)", "6061-T6 aluminium plate 10 mm",
                    QTY_X, "CNC MILL", "1.45:1",
                    ["Datum A = centre of the Ø27.10 bore; all positions from it (hole table).",
                     "All holes and the slot go THRU the 10 mm plate.",
                     "Fixing of this plate to the rails / rack posts depends on the installation (not drawn)."],
                    ["! A: Ø27.10 H7 (+0.021/0): receives the M11 housing spigot Ø27 g6.",
                     "! B1-B4: M4 on PCD Ø36 at 45 deg, true position 0.1 (they line up with the M11 flange holes).",
                     "! Slot S: R36 x 10.4 wide, 180..270 deg. The stop pin (Ø10 sleeve) runs in it; the slot ENDS are the 0 / 90 deg "
                     "hard stops - end radii R5.2 at (-36, 0) and (0, -36), +-0.05.",
                     "! C1, C2: Ø5.4 deadbolt holes at (36, 0) and (0, 36): the M17 pin (Ø5) drops into them at 0 / 90 deg.",
                     "Plate flat within 0.1; faces parallel."])
    return s


def xp_rck(out):
    s = Sheet()
    P = math.pi * 1.5
    half = PV.SEG_V3
    n = 36
    L = 2 * half
    tanpa = math.tan(math.radians(20))
    st = P / 2 - 0.30                                  # tooth thickness at the pitch line
    H_root, H_pitch, H_tip = 1.3, 1.3 + 1.875, 1.3 + 1.875 + 1.2      # heights above the bottom face
    w_tip, w_root = st - 2 * 1.2 * tanpa, st + 2 * 1.875 * tanpa
    # side view (overall)
    k = 1.3
    ox, oy = 22, 50
    s.text(ox, oy - 14, "SIDE VIEW (teeth up) - 1.3:1", 2.8, bold=True)
    s.rect(ox, oy, L * k, 5 * k, "vis")
    for i in range(n):
        xc = (i - n / 2 + 0.5) * P + half
        s.line(ox + xc * k, oy, ox + xc * k, oy - 1.0, "thin")
    s.line(ox + half * k, oy - 6, ox + half * k, oy + 12, "ctr")
    s.dim_h(ox, ox + L * k, oy + 5 * k, oy + 5 * k, oy + 16, f"{L:.2f} ±0.05 (36 teeth)")
    s.text(ox + half * k + 2, oy - 4, "datum = middle of a tooth SPACE", 2.3, cls="dt")
    # tooth detail, 10:1
    kd = 8.0
    dx, dy = 22, 150                                   # bottom face at dy, centre of tooth space at dx + P*kd
    s.text(dx, dy - 58, "DETAIL D - two teeth, profile in the X-Z plane - 8:1", 2.8, bold=True)
    x_sp = dx + P * kd
    pts = [(dx - 2, dy - H_root * kd)]
    for c in (-0.5, 0.5):
        xc = x_sp + c * P * kd
        pts += [(xc - w_root / 2 * kd, dy - H_root * kd), (xc - w_tip / 2 * kd, dy - H_tip * kd),
                (xc + w_tip / 2 * kd, dy - H_tip * kd), (xc + w_root / 2 * kd, dy - H_root * kd)]
    pts += [(x_sp + 1.5 * P * kd, dy - H_root * kd), (x_sp + 1.5 * P * kd, dy), (dx - 2, dy)]
    s.poly(pts, "hatch")
    s.line(dx - 4, dy - H_pitch * kd, x_sp + 1.6 * P * kd, dy - H_pitch * kd, "ctr")
    s.text(x_sp + 1.6 * P * kd + 1, dy - H_pitch * kd + 1, "pitch line", 2.3, cls="dt")
    xr = x_sp + 1.5 * P * kd + 8
    s.dim_v(dy - H_tip * kd, dy, x_sp + 0.5 * P * kd, x_sp + 1.5 * P * kd, xr, f"{H_tip:.3f} (tip)", 2.4)
    s.dim_v(dy - H_pitch * kd, dy, x_sp, x_sp + 1.5 * P * kd, xr + 9, f"{H_pitch:.3f} (pitch)", 2.4)
    s.dim_v(dy - H_root * kd, dy, x_sp, x_sp + 1.5 * P * kd, xr + 18, f"{H_root:.3f} (root)", 2.4)
    xa = x_sp - 0.5 * P * kd
    xb = x_sp + 0.5 * P * kd
    s.dim_h(xa, xb, dy - H_tip * kd, dy - H_tip * kd, dy - H_tip * kd - 12, f"{P:.4f} pitch", 2.4)
    s.dim_h(xb - w_tip / 2 * kd, xb + w_tip / 2 * kd, dy - H_tip * kd, dy - H_tip * kd, dy - H_tip * kd - 5, f"{w_tip:.3f}", 2.4)
    s.dim_h(xa - st / 2 * kd, xa + st / 2 * kd, dy - H_pitch * kd, dy - H_pitch * kd, dy + 8, f"{st:.3f} @ pitch line", 2.4)
    s.dim_h(xa - w_root / 2 * kd, xa + w_root / 2 * kd, dy - H_root * kd, dy - H_root * kd, dy + 15, f"{w_root:.3f} @ root", 2.4)
    s.text(x_sp - 9, dy - H_tip * kd + 30, "20 deg flanks", 2.4, cls="dt")
    s.line(x_sp, dy + 2, x_sp, dy - H_tip * kd - 3, "ctr")
    s.text(x_sp + 1, dy + 22, "tooth SPACE centre (= part centre)", 2.2, cls="dt")
    # cross-section Y-Z, 10:1
    kc = 7.0
    cx0, cyb = 203, 150                                 # Y = 0 at cx0, bottom face at cyb
    s.text(cx0 - 40, cyb - 62, "SECTION E-E (across the rack) - 7:1", 2.8, bold=True)
    sec = [(-1.7, 0.0), (1.7, 0.0), (5.2, 3.574), (5.2, 5.0), (2.9, 5.0), (2.9, H_root), (2.6, H_root), (2.6, H_tip),
           (-2.6, H_tip), (-2.6, H_root), (-2.9, H_root), (-2.9, 5.0), (-5.2, 5.0), (-5.2, 3.574)]
    s.poly([(cx0 + y * kc, cyb - z * kc) for y, z in sec], "hatch")
    s.line(cx0, cyb + 4, cx0, cyb - 56, "ctr")
    s.dim_h(cx0 - 5.2 * kc, cx0 + 5.2 * kc, cyb - 5 * kc, cyb - 5 * kc, cyb - 5 * kc - 6, "10.4 (wings)", 2.4)
    s.dim_h(cx0 - 2.9 * kc, cx0 + 2.9 * kc, cyb - 5 * kc, cyb - 5 * kc, cyb - 5 * kc - 12, "5.8 (channel)", 2.4)
    s.dim_h(cx0 - 2.6 * kc, cx0 + 2.6 * kc, cyb - H_tip * kc, cyb - H_tip * kc, cyb - 5 * kc - 18, "5.2 (tooth band)", 2.4)
    s.dim_h(cx0 - 1.7 * kc, cx0 + 1.7 * kc, cyb, cyb, cyb + 7, "3.4 (bottom)", 2.4)
    s.dim_v(cyb - 5 * kc, cyb, cx0 + 5.2 * kc, cx0 + 1.7 * kc, cx0 + 5.2 * kc + 6, "5.0", 2.4)
    s.dim_v(cyb - 3.574 * kc, cyb, cx0 - 5.2 * kc, cx0 - 1.7 * kc, cx0 - 5.2 * kc - 6, "3.574", 2.4)
    s.text(cx0 - 40, cyb + 16, "Wing sides taper from 10.4 wide (at 3.574) to 3.4 at the bottom.", 2.3, cls="grey")
    s.text(cx0 - 40, cyb + 20, "Tooth tip 4.375 / root 1.3 high: see detail D. Wings sit under the slot lips.", 2.3, cls="grey")
    frame_and_title(s, "XP-RCK", "Crossing turntable rack segment", "Delrin (POM-C) - or print in PETG 100 %", QTY_X,
                    "CNC MILL (Ø1 mm cutter) or 3D print", "1.3:1 / 8:1 / 7:1",
                    ["All heights from the flat BOTTOM face (it sits on the T-slot floor).",
                     "Gear: module 1.5, pressure angle 20 deg, straight flanks, 36 teeth, pitch 4.7124.",
                     "Tooth thickness 2.056 at the pitch line includes 0.30 backlash.",
                     "Slides into the turning rail piece's top slot; one drop of CA glue."],
                    ["! Tooth phase: the CENTRE of the part is the middle of a tooth SPACE - teeth must line up with the fixed racks "
                     "across the 1.0 mm gaps at both ends (end face 1.856 past the last tooth centre).",
                     "! Length 168.65 ±0.05 = 2 x (17.5 pitches + 1.856).",
                     "Tooth: tip 1.183 wide at height 4.375; 2.056 at the pitch line (3.175); 3.421 at the root (1.3).",
                     "Section: wings 10.4 x 5.0 high, channel 5.8 open down to the root, tooth band 5.2 wide."])
    return s


# ---------------------------------------------------------------- 3D views + DXF (as the old auto drawings had) ----------
def model_shape(pid, step, folder):
    """the part's B-rep: the exported STEP, or (parts with no STEP) built from the drawing's own numbers"""
    import build123d as bd
    if step:
        src = os.path.join(ROOT, "models", "components", folder, step)
        if os.path.isfile(src):
            return bd.import_step(src)
    tubes = {"M13": 3.5, "M14": 7.95, "M15": 2.0}
    if pid in tubes:
        return bd.Cylinder(6.0, tubes[pid]) - bd.Cylinder(4.1, tubes[pid] + 1)
    if pid == "M17":
        pin = bd.Pos(0, 0, 12.5 / 2) * bd.Cylinder(2.5, 12.5)
        return pin + bd.Pos(0, 0, 5.5 + 0.8) * bd.Cylinder(3.8, 1.6)
    return None


def _project(shape, eye, up):
    import build123d as bd
    bb = shape.bounding_box()
    c = bb.center()
    sh = shape.moved(bd.Location((-c.X, -c.Y, -c.Z)))
    d = max(250.0, bb.diagonal * 3)
    vis, hid = sh.project_to_viewport(tuple(d * v for v in eye), up, look_at=(0, 0, 0))
    return vis, hid


def _poly(e, n=24):
    try:
        if e.geom_type.name == "LINE":
            n = 1
    except Exception:
        pass
    return [(e @ (i / n)).X for i in range(n + 1)], [(e @ (i / n)).Y for i in range(n + 1)]


def iso_view(s, shape, x0, y0, w, h, title="ISOMETRIC 3D (for reference, not to scale)"):
    vis, hid = _project(shape, (1, -1, 0.78), (0, 0, 1))
    pts = [_poly(e) for e in vis + hid]
    xs = [x for p in pts for x in p[0]]
    ys = [y for p in pts for y in p[1]]
    if not xs:
        return
    sc = min((w - 8) / max(1e-3, max(xs) - min(xs)), (h - 12) / max(1e-3, max(ys) - min(ys)))
    cx, cy = x0 + w / 2, y0 + 6 + (h - 6) / 2
    mx, my = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    s.rect(x0, y0, w, h, "cell")
    s.text(x0 + 3, y0 + 5, title, 2.8, bold=True)
    bb = shape.bounding_box()
    s.text(x0 + 3, y0 + h - 2.5, f"Envelope {bb.size.X:.2f} x {bb.size.Y:.2f} x {bb.size.Z:.2f} mm, volume {shape.volume / 1000:.2f} cm3",
           2.4, cls="grey")
    for group, cls in ((hid, "hid"), (vis, "vis")):
        for e in group:
            px, py = _poly(e)
            s.poly([(cx + (x - mx) * sc, cy - (y - my) * sc) for x, y in zip(px, py)], cls, close=False)


def export_dxf(shape, path):
    """1:1 top view (looking down the part's thinnest axis) for CNC / laser CAM"""
    import build123d as bd
    bb = shape.bounding_box()
    sz = (bb.size.X, bb.size.Y, bb.size.Z)
    ax = sz.index(min(sz))
    eye, up = [(1, 0, 0), (0, 1, 0), (0, 0, 1)][ax], [(0, 0, 1), (0, 0, 1), (0, 1, 0)][ax]
    vis, hid = _project(shape, eye, up)
    dxf = bd.ExportDXF()
    dxf.add_layer("VISIBLE", line_weight=0.35)
    dxf.add_layer("HIDDEN", line_weight=0.18, line_type=bd.LineType.HIDDEN)
    for e in vis:
        dxf.add_shape(e, layer="VISIBLE")
    for e in hid:
        dxf.add_shape(e, layer="HIDDEN")
    dxf.write(path)


PARTS = [
    ("M11", m11, "fx_pivot_housing.step", "t_slot_option1_crossing"),
    ("M10", m10, "xp_rotor.step", "t_slot_option1_crossing"),
    ("FX-BKT", fx_bkt, "fx_bracket.step", "t_slot_option1_crossing"),
    ("XP-RCK", xp_rck, "xp_rack.step", "t_slot_option1_crossing"),
    ("M01", m01, "P04-AX1_axle_rod.step", "t_slot_option1"),
    ("M02", lambda o: spacer("M02", "Axle spacer, bottom (P04-SP1)", 12.0, QTY_P, []), "P04-SP1_axle_spacer_bot.step", "t_slot_option1"),
    ("M03", lambda o: spacer("M03", "Axle spacer, top-bearing (P04-SP2)", 4.5, QTY_P,
                             ["Make 4.7 long, trim on assembly so the top bearing stack is snug."], "+0.2/0 (trim to fit)"),
     "P04-SP2_axle_spacer_mid.step", "t_slot_option1"),
    ("M04", lambda o: spacer("M04", "Axle spacer, boss (P04-SP3)", 1.5, QTY_P, []), "P04-SP3_axle_spacer_top.step", "t_slot_option1"),
    ("M13", lambda o: spacer("M13", "Crossing front spacer", 3.5, QTY_X, []), None, None),
    ("M14", lambda o: spacer("M14", "Crossing inner-race spacer (PRELOAD)", 7.95, QTY_X,
                             ["!! Make it to (measured M11 shoulder length) - 0.05. Nominal 7.95.",
                              "Grind / lap both faces."], "±0.01 (= M11 shoulder - 0.05)"), None, None),
    ("M15", lambda o: spacer("M15", "Crossing preload collar", 2.0, QTY_X, []), None, None),
    ("M17", m17, None, None),
]


CNC = ("M10", "FX-BKT", "XP-RCK")      # flat / profile parts: also get a 1:1 DXF for CAM


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "docs", "drawings", "machining"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    pdfs = []
    for pid, fn, step, folder in PARTS:
        sheet = fn(a.out)
        shape = model_shape(pid, step, folder)
        if shape is not None:
            y0 = max(sheet.crit_end + 4, 112.0)
            iso_view(sheet, shape, 255, y0, 154, 210 - y0)
            if pid in CNC:
                export_dxf(shape, os.path.join(a.out, f"{pid}.dxf"))
            if not step:
                import build123d as bd
                bd.export_step(shape, os.path.join(a.out, f"{pid}.step"))
        svg = os.path.join(a.out, f"{pid}.svg")
        with open(svg, "w") as f:
            f.write(sheet.svg())
        pdf = os.path.join(a.out, f"{pid}.pdf")
        subprocess.run(["rsvg-convert", "-f", "pdf", "-o", pdf, svg], check=True)
        pdfs.append(svg)
        if step:
            src = os.path.join(ROOT, "models", "components", folder, step)
            if os.path.isfile(src):
                shutil.copy(src, os.path.join(a.out, f"{pid}.step"))
        print(f"  {pid:7s} -> {pdf}")
    subprocess.run(["rsvg-convert", "-f", "pdf", "-o", os.path.join(a.out, "ALL_machined_parts.pdf")] + pdfs, check=True)
    print(f"{len(pdfs)} drawings -> {a.out}")


if __name__ == "__main__":
    main()
