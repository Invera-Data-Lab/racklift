"""Build a single-sided, hand-solderable PCB from a board data module (e.g. pcb/leg_board/leg_board.py) with KiCad.

What it is: run with KiCad's own Python (it needs `pcbnew`); pcb/make_pcb.py does that for you.
  build:  python build_pcb.py build <board.py> <out_dir>     -> <out_dir>/<NAME>.kicad_pcb + pads.json (for the router)
  apply:  python build_pcb.py apply <board.py> <out_dir>     -> adds <out_dir>/routes.json (tracks on B.Cu, wire links
                                                                as 2 pads + an F.Cu wire, air wires on silkscreen) and
                                                                a GND fill on B.Cu, saves
  ses:    python build_pcb.py ses <board.py> <out_dir>       -> imports Freerouting's <NAME>.ses, fills GND, state.json
  finish: python build_pcb.py finish <board.py> <out_dir>    -> adds repair.json (wire links for what DRC found
                                                                unconnected, copper labels), refills GND, saves
What it expects: the board module's PARTS / LIB / NET_W / SIGNAL_W / CLEARANCE / PAD_D / BOARD_W / BOARD_H /
MOUNT_HOLES / NAME / TITLE / REV (see pcb/leg_board/leg_board.py). Footprints come from KiCad's own libraries.
"""
import importlib.util
import json
import math
import os
import sys

import pcbnew

FP_ROOT = os.environ.get("KICAD_FOOTPRINTS", "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints")
MM = pcbnew.FromMM


def load_board_module(path):
    spec = importlib.util.spec_from_file_location("board_data", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def pt(x, y):
    return pcbnew.VECTOR2I(MM(x), MM(y))


def net_of(board, name, cache):
    if name not in cache:
        ni = pcbnew.NETINFO_ITEM(board, name)
        board.Add(ni)
        cache[name] = ni
    return cache[name]


def outline(mod):
    """the board outline (board frame, mm): mod.OUTLINE (a polygon, for odd-shaped boards) or the BOARD_W x BOARD_H rectangle"""
    return [tuple(q) for q in getattr(mod, "OUTLINE", None) or [(0, 0), (mod.BOARD_W, 0), (mod.BOARD_W, mod.BOARD_H), (0, mod.BOARD_H)]]


def inset(poly, m):
    """the polygon moved inward by m mm on every edge (any simple polygon; corners meet where the moved edges cross)"""
    n = len(poly)
    area = sum(poly[i][0] * poly[(i + 1) % n][1] - poly[(i + 1) % n][0] * poly[i][1] for i in range(n))
    sgn = 1.0 if area > 0 else -1.0
    lines = []
    for i in range(n):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % n]
        L = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
        nx, ny = -(y2 - y1) / L * sgn, (x2 - x1) / L * sgn          # inward normal
        lines.append(((x1 + nx * m, y1 + ny * m), (x2 - x1, y2 - y1)))
    out = []
    for i in range(n):
        (p, d), (q, e) = lines[i - 1], lines[i]
        det = d[0] * e[1] - d[1] * e[0]
        if abs(det) < 1e-12:
            out.append(q)
            continue
        t = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / det
        out.append((p[0] + t * d[0], p[1] + t * d[1]))
    return out


def edge_poly(board, poly):
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        s = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pt(x1, y1))
        s.SetEnd(pt(x2, y2))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(MM(0.15))
        board.Add(s)


def fp_load(lib, name):
    """a footprint from KiCad's libraries, or from the repo's own pcb/footprints/<lib>.pretty (e.g. RackLift)"""
    own = os.path.join(os.path.dirname(os.path.abspath(__file__)), "footprints", lib + ".pretty")
    if not os.path.isdir(own):
        return pcbnew.FootprintLoad(os.path.join(FP_ROOT, lib + ".pretty"), name)
    fp = pcbnew.FootprintLoad(own, name)
    step = os.path.join(os.path.dirname(own), lib + ".3dshapes", name + ".step")   # pcb/footprints/make_3d.py
    if fp is not None and os.path.isfile(step):
        m = pcbnew.FP_3DMODEL()
        m.m_Filename = step
        fp.Models().push_back(m)
    return fp


def edge_rect(board, w, h):
    corners = [(0, 0), (w, 0), (w, h), (0, h), (0, 0)]
    for (x1, y1), (x2, y2) in zip(corners, corners[1:]):
        s = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pt(x1, y1))
        s.SetEnd(pt(x2, y2))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(MM(0.15))
        board.Add(s)


def text(board, s, x, y, layer, size=1.5, mirror=False, angle=0):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(s)
    t.SetPosition(pt(x, y))
    t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(MM(size), MM(size)))
    t.SetTextThickness(MM(size * 0.15))
    if mirror:
        t.SetMirrored(True)
    if angle:
        t.SetTextAngleDegrees(angle)
    board.Add(t)


def face_edge(fp, edge, x, y):
    """turn a connector so its wire entry faces the board edge `edge` (top / bottom / left / right) and centre its row of
    pins on (x, y). The entry side of a KiCad terminal block is its footprint's +y side; for other parts (horizontal JST-XH) it is
    the side where the body reaches further from the pins."""
    want = {"top": (0, -1), "bottom": (0, 1), "left": (-1, 0), "right": (1, 0)}[edge]
    best = None
    if fp.GetFPID().GetLibItemName().wx_str().startswith("TerminalBlock"):
        # KiCad draws every terminal block with its wire entry on the footprint's +y side (the body is not always deeper
        # there: the MKDS 5.08 reaches further back), so turn that side to the edge. At orientation a (degrees, counter-
        # clockwise on screen) the local +y side points along (sin a, cos a).
        best = max((math.sin(math.radians(a)) * want[0] + math.cos(math.radians(a)) * want[1], a) for a in (0, 90, 180, 270))
    for a in ((0, 90, 180, 270) if best is None else ()):
        fp.SetOrientationDegrees(a)
        fp.BuildCourtyardCaches()
        bb = fp.GetCourtyard(pcbnew.F_CrtYd).BBox()
        px = sum(pcbnew.ToMM(p.GetPosition().x) for p in fp.Pads()) / len(fp.Pads())
        py = sum(pcbnew.ToMM(p.GetPosition().y) for p in fp.Pads()) / len(fp.Pads())
        dx = (pcbnew.ToMM(bb.GetX()) + pcbnew.ToMM(bb.GetRight())) / 2 - px
        dy = (pcbnew.ToMM(bb.GetY()) + pcbnew.ToMM(bb.GetBottom())) / 2 - py
        score = dx * want[0] + dy * want[1]
        if best is None or score > best[0]:
            best = (score, a)
    fp.SetOrientationDegrees(best[1])
    px = sum(pcbnew.ToMM(p.GetPosition().x) for p in fp.Pads()) / len(fp.Pads())
    py = sum(pcbnew.ToMM(p.GetPosition().y) for p in fp.Pads()) / len(fp.Pads())
    pos = fp.GetPosition()
    fp.SetPosition(pcbnew.VECTOR2I(pos.x + MM(x - px), pos.y + MM(y - py)))


def oval_pads(fp, mod):
    if fp.GetReference() in getattr(mod, "ROUND_PADS", ()):  # keep round (e.g. two socket rows only 2.54 mm apart)
        return
    """home etching + hand drilling: every small THT pad becomes PAD_D wide and PAD_LONG long (oval; pin 1 stays
    square-ish), the long side across the row of pins, so a drill that wanders still leaves copper round the hole."""
    # Never distort PTH thermal vias or shield mounting slots on SMD/hybrid parts (USB-C, QFN/HSOP ThermalVias);
    # bump micro thermal-via drills (<0.30 mm) up to 0.30 mm (Seeed Studio free standard tier, zero micro-drill fee).
    if any(p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD for p in fp.Pads()):
        for p in fp.Pads():
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH and p.GetDrillSize().x < MM(0.30):
                p.SetDrillSize(pcbnew.VECTOR2I(MM(0.30), MM(0.30)))
                sz = p.GetSize(pcbnew.F_Cu)
                if sz.x < MM(0.55) or sz.y < MM(0.55):
                    p.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I(max(sz.x, MM(0.55)), max(sz.y, MM(0.55))))
        return
    pads = [p for p in fp.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]
    if not pads:
        return
    xs = [pcbnew.ToMM(p.GetPosition().x) for p in pads]
    ys = [pcbnew.ToMM(p.GetPosition().y) for p in pads]
    row_along_x = (max(xs) - min(xs)) >= (max(ys) - min(ys))      # the pins run along x: stretch the pads along y
    d, L = MM(mod.PAD_D), MM(getattr(mod, "PAD_LONG", mod.PAD_D))
    for p in pads:
        sz = p.GetSize(pcbnew.F_Cu)
        if min(sz.x, sz.y) >= MM(2.0):                            # terminal blocks etc. are big enough already
            continue
        bx, by = (d, L) if row_along_x else (L, d)                # wanted size in the board frame
        a = p.GetOrientation().AsDegrees() % 180
        sx, sy = (by, bx) if 45 < a < 135 else (bx, by)           # pad sizes are in the pad's own frame
        if p.GetShape(pcbnew.F_Cu) == pcbnew.PAD_SHAPE_RECT:
            p.SetShape(pcbnew.F_Cu, pcbnew.PAD_SHAPE_ROUNDRECT)
            p.SetRoundRectRadiusRatio(pcbnew.F_Cu, 0.15)
        else:
            p.SetShape(pcbnew.F_Cu, pcbnew.PAD_SHAPE_OVAL)
        p.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I(sx, sy))


def build(mod, out_dir):
    board = pcbnew.BOARD()
    board.SetCopperLayerCount(2)
    ds = board.GetDesignSettings()
    ds.m_TrackMinWidth = MM(mod.SIGNAL_W)
    ds.m_MinClearance = MM(mod.CLEARANCE)
    ds.m_CopperEdgeClearance = MM(mod.EDGE_CLEARANCE)
    if hasattr(mod, "MIN_TEXT_H"):                             # tiny boards: smaller printed letters allowed
        ds.m_MinSilkTextHeight = MM(mod.MIN_TEXT_H)
    nets = {}
    pads_out = []
    for ref, key, value, x, y, rot, padnets in mod.PARTS:
        lib, name = mod.LIB[key].split(":")
        fp = fp_load(lib, name)
        if fp is None:
            raise SystemExit(f"footprint not found: {mod.LIB[key]}")
        # Attach matching KiCad 3D STEP models when a footprint variant lacks its own bundled .step file
        _MODEL_FALLBACKS = {
            "HSOP-8-1EP_3.9x4.9mm_P1.27mm_EP2.3x2.3mm": ("Package_SO.3dshapes/HSOP-8-1EP_3.9x4.9mm_P1.27mm_EP2.41x3.1mm.step", (1, 1, 1)),
            "QFN-28-1EP_5x5mm_P0.5mm_EP2.7x2.7mm": ("Package_DFN_QFN.3dshapes/QFN-28-1EP_5x5mm_P0.5mm_EP3.35x3.35mm.step", (1, 1, 1)),
            "L_12x12mm_H8mm": ("Inductor_SMD.3dshapes/L_Bourns_SRR1260.step", (1, 1, 1.23)),
            "Buzzer_CUI_CPT-9019S-SMT": ("Buzzer_Beeper.3dshapes/Buzzer_Murata_PKMCS0909E.step", (1, 1, 1)),
            "USB_C_Receptacle_HRO_TYPE-C-31-M-12": ("Connector_USB.3dshapes/USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal.step", (1, 1, 1)),
        }
        for stem, (rel_step, scl) in _MODEL_FALLBACKS.items():
            if name.startswith(stem):
                fp.Models().clear()
                m3d = pcbnew.FP_3DMODEL()
                m3d.m_Filename = f"${{KICAD10_3DMODEL_DIR}}/{rel_step}"
                m3d.m_Scale = pcbnew.VECTOR3D(*scl)
                fp.Add3DModel(m3d)
                break
        fp.SetReference(ref)
        fp.SetValue(value)
        fp.SetPosition(pt(x, y))
        board.Add(fp)                                         # (KiCad's Flip needs the part on a board)
        if ref in getattr(mod, "BOTTOM", ()):                 # a part on the copper side (e.g. a lap-soldered Hall IC)
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_TOP_BOTTOM)
        if isinstance(rot, str):
            face_edge(fp, rot, x, y)
        else:
            fp.SetOrientationDegrees(rot)
        assigned_keys = set()
        for pad in fp.Pads():
            num = pad.GetNumber()
            if num in padnets:
                netname = padnets[num]
                assigned_keys.add(num)
            elif num.isdigit() and int(num) in padnets:
                netname = padnets[int(num)]
                assigned_keys.add(int(num))
            else:
                netname = None
            if netname:
                pad.SetNet(net_of(board, netname, nets))
        missing_keys = [k for k in padnets if k not in assigned_keys]
        if missing_keys:
            fp_pads = sorted(set(p.GetNumber() for p in fp.Pads()))
            raise SystemExit(f"ERROR: {ref} ({mod.LIB[key]}) has unmapped pad keys {missing_keys}; footprint pads={fp_pads}")
        oval_pads(fp, mod)
        if ref in getattr(mod, "SOLID_POUR", ()):             # pads in a narrow spot: joined to the pour solid, not by spokes
            for pad in fp.Pads():
                pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
        if ref in getattr(mod, "SECOND_POSITION", ()):        # an alternative position of another part's socket: no
            for g in [g for g in fp.GraphicalItems() if g.GetLayer() in (pcbnew.F_CrtYd, pcbnew.F_SilkS)]:
                fp.Remove(g)                                  # courtyard / outline of its own (they would overlap)
    for i, (x, y) in enumerate(mod.MOUNT_HOLES):
        lib, name = mod.LIB["hole"].split(":")
        fp = fp_load(lib, name)
        fp.SetReference(f"H{i + 1}")
        fp.SetPosition(pt(x, y))
        board.Add(fp)
    for netname, w_mm, x1, y1, x2, y2 in getattr(mod, "PRE_TRACKS", []):
        tr = pcbnew.PCB_TRACK(board)
        is_1l = getattr(mod, "LAYERS", 1) == 1
        tr.SetLayer(pcbnew.B_Cu if is_1l else pcbnew.F_Cu)
        tr.SetWidth(MM(w_mm))
        tr.SetStart(pt(x1, y1))
        tr.SetEnd(pt(x2, y2))
        tr.SetNet(net_of(board, netname, nets))
        if is_1l:
            tr.SetLocked(True)
        board.Add(tr)
    edge_poly(board, outline(mod))
    keepouts(board, mod)
    for t, x, y, layer, size in getattr(mod, "PAD_TEXTS", []):          # fixed letters (e.g. V G O over lap pads)
        lid = {"F.SilkS": pcbnew.F_SilkS, "B.SilkS": pcbnew.B_SilkS, "F.Cu": pcbnew.F_Cu, "B.Cu": pcbnew.B_Cu,
               "F.Fab": pcbnew.F_Fab, "B.Fab": pcbnew.B_Fab}.get(layer, pcbnew.F_SilkS)
        text(board, t, x, y, lid, size, mirror=(lid in (pcbnew.B_Cu, pcbnew.B_SilkS)))
    if getattr(mod, "TITLE_SILK", True):
        tx, ty = getattr(mod, "TITLE_POS", (mod.BOARD_W / 2, mod.BOARD_H - 2.2))
        text(board, f"{mod.TITLE} rev {mod.REV}", tx, ty, pcbnew.F_SilkS, getattr(mod, "TITLE_SIZE", 1.6))

    # part bodies on the component side (courtyards): no wire link may land on or run under them
    courtyards = []
    for fp in board.GetFootprints():
        fp.BuildCourtyardCaches()
        cy = fp.GetCourtyard(pcbnew.F_CrtYd)
        if cy.OutlineCount():
            bb = cy.BBox()
            courtyards.append([pcbnew.ToMM(bb.GetX()), pcbnew.ToMM(bb.GetY()), pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom())])
    # pad geometry for the router (board frame, mm)
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            if not pad.IsOnLayer(pcbnew.B_Cu):
                continue
            pos = pad.GetPosition()
            bb = pad.GetBoundingBox()
            shape = pad.GetShape(pcbnew.B_Cu)
            pads_out.append({
                "ref": fp.GetReference(), "pad": pad.GetNumber(), "net": pad.GetNetname(),
                "x": pcbnew.ToMM(pos.x), "y": pcbnew.ToMM(pos.y),
                "bbox": [pcbnew.ToMM(bb.GetX()), pcbnew.ToMM(bb.GetY()), pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom())],
                "round": shape == pcbnew.PAD_SHAPE_CIRCLE,
                "drill": pcbnew.ToMM(pad.GetDrillSize().x),
            })
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, mod.NAME + ".kicad_pcb")
    board.Save(path)
    dsn = os.path.join(out_dir, mod.NAME + ".dsn")
    pcbnew.ExportSpecctraDSN(board, dsn)
    with open(os.path.join(out_dir, "pads.json"), "w") as f:
        wmax = max([mod.SIGNAL_W] + list(mod.NET_W.values()))
        json.dump({"w": mod.BOARD_W, "h": mod.BOARD_H, "clearance": mod.CLEARANCE, "edge": mod.EDGE_CLEARANCE,
                   "outline": outline(mod), "boundary": inset(outline(mod), mod.EDGE_CLEARANCE + wmax / 2 + 0.05),
                   "keepouts": getattr(mod, "KEEPOUTS", []),
                   "signal_w": mod.SIGNAL_W, "net_w": mod.NET_W, "pads": pads_out, "courtyards": courtyards}, f, indent=1)
    print(f"built {path}: {len(board.GetFootprints())} footprints, {len(pads_out)} pads, {len(nets)} nets")


def keepouts(board, mod):
    """copper-free rule areas (board frame boxes, mod.KEEPOUTS), e.g. under a radio module's antenna"""
    for x0, y0, x1, y1 in getattr(mod, "KEEPOUTS", []):
        z = pcbnew.ZONE(board)
        z.SetIsRuleArea(True)
        z.SetDoNotAllowTracks(True)
        z.SetDoNotAllowVias(True)
        z.SetDoNotAllowPads(False)
        z.SetDoNotAllowZoneFills(True)
        z.SetLayerSet(pcbnew.LSET.AllCuMask())
        ol = z.Outline()
        ol.NewOutline()
        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            ol.Append(MM(x), MM(y))
        board.Add(z)


def gnd_zone(board, mod, netmap):
    """GND fill over B.Cu (and F.Cu on 2-layer factory boards); preserves antenna keepout rule areas."""
    for z in [z for z in list(board.Zones()) if not z.GetIsRuleArea()]:
        board.Delete(z)
    if "GND" not in netmap:
        return
    layers = int(getattr(mod, "LAYERS", 1))
    is_2l = layers >= 2
    z = pcbnew.ZONE(board)
    z.SetLayer(pcbnew.B_Cu)
    z.SetNet(netmap["GND"])
    z.SetLocalClearance(MM(0.20 if is_2l else (mod.CLEARANCE + 0.2)))
    z.SetMinThickness(MM(0.20 if is_2l else 0.8))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    ol = z.Outline()
    ol.NewOutline()
    for x, y in inset(outline(mod), mod.EDGE_CLEARANCE):
        ol.Append(MM(x), MM(y))
    board.Add(z)
    # power pours from the board data: POWER_POURS = [(net, layer, [(x, y), ...], priority), ...] (over the GND fill)
    lid = {"F.Cu": pcbnew.F_Cu, "B.Cu": pcbnew.B_Cu}
    for net, layer, poly, prio in getattr(mod, "POWER_POURS", []):
        if net not in netmap:
            continue
        p = pcbnew.ZONE(board)
        p.SetLayer(lid[layer])
        p.SetNet(netmap[net])
        p.SetAssignedPriority(prio)
        p.SetLocalClearance(MM(0.20))
        p.SetMinThickness(MM(0.25))
        p.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
        p.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        po = p.Outline()
        po.NewOutline()
        for x, y in poly:
            po.Append(MM(x), MM(y))
        board.Add(p)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())


def nets_of(board):
    netmap = {}
    for code in range(board.GetNetCount()):
        n = board.FindNet(code)
        if n:
            netmap[n.GetNetname()] = n
    return netmap


def state(board, mod, out_dir):
    """pads + existing tracks + courtyards + label requests for the router's repair pass (state.json)."""
    d = json.load(open(os.path.join(out_dir, "pads.json")))
    d["segments"] = []
    for tr in board.GetTracks():
        if tr.GetClass() == "PCB_TRACK" and tr.GetLayer() == pcbnew.B_Cu:
            s, e = tr.GetStart(), tr.GetEnd()
            d["segments"].append([pcbnew.ToMM(s.x), pcbnew.ToMM(s.y), pcbnew.ToMM(e.x), pcbnew.ToMM(e.y),
                                  pcbnew.ToMM(tr.GetWidth()), tr.GetNetname()])
    centres = {fp.GetReference(): (pcbnew.ToMM(fp.GetPosition().x), pcbnew.ToMM(fp.GetPosition().y)) for fp in board.GetFootprints()}
    bodies = {}
    for fp in board.GetFootprints():
        fp.BuildCourtyardCaches()
        cy = fp.GetCourtyard(pcbnew.F_CrtYd)
        if cy.OutlineCount():
            bb = cy.BBox()
            bodies[fp.GetReference()] = [pcbnew.ToMM(bb.GetX()), pcbnew.ToMM(bb.GetY()), pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom())]
    d["labels"] = []
    for s, r in getattr(mod, "LABELS", []):                    # r: a part's reference, or a box [x0, y0, x1, y1] in mm
        if isinstance(r, (list, tuple)):
            d["labels"].append({"text": s, "ref": None, "near": list(r)})
        elif r in centres:
            d["labels"].append({"text": s, "ref": r, "near": bodies.get(r) or [*centres[r], *centres[r]]})
        elif "." in r:                                         # "U1A.1": next to that pad (e.g. the USB end of a module)
            q = [p for p in d["pads"] if f'{p["ref"]}.{p["pad"]}' == r]
            if q:
                d["labels"].append({"text": s, "ref": r.split(".")[0], "near": [q[0]["x"], q[0]["y"], q[0]["x"], q[0]["y"]]})
    d["label_size"] = getattr(mod, "LABEL_SIZE", 1.2)
    d["fill"] = []                                             # KiCad's real GND fill (outlines, mm) for the repair pass
    for z in board.Zones():
        if z.GetIsRuleArea() or z.GetLayer() != pcbnew.B_Cu:
            continue
        polys = z.GetFilledPolysList(pcbnew.B_Cu)
        for k in range(polys.OutlineCount()):
            o = polys.Outline(k)
            d["fill"].append([[pcbnew.ToMM(o.CPoint(i).x), pcbnew.ToMM(o.CPoint(i).y)] for i in range(o.PointCount())])
    json.dump(d, open(os.path.join(out_dir, "state.json"), "w"), indent=1)


def ses(mod, out_dir):
    """import Freerouting's session, fill GND, write state.json for the repair pass."""
    path = os.path.join(out_dir, mod.NAME + ".kicad_pcb")
    board = pcbnew.LoadBoard(path)
    if not pcbnew.ImportSpecctraSES(board, os.path.join(out_dir, mod.NAME + ".ses")):
        raise SystemExit("ImportSpecctraSES failed")
    gnd_zone(board, mod, nets_of(board))
    board.Save(path)
    state(board, mod, out_dir)
    print(f"imported {sum(1 for t in board.GetTracks() if t.GetClass() == 'PCB_TRACK')} track segments -> {path}")


def add_hops(board, hops, netmap):
    for i, h in enumerate(hops):                              # wire link: 2 holes + an insulated wire on the component side
        fp = pcbnew.FOOTPRINT(board)
        fp.SetReference(f"W{i + 1}")
        fp.SetValue("wire link")
        fp.SetPosition(pt(h["x1"], h["y1"]))
        fp.Reference().SetLayer(pcbnew.F_SilkS)
        fp.Reference().SetTextSize(pcbnew.VECTOR2I(MM(1.0), MM(1.0)))
        fp.Reference().SetPosition(pt((h["x1"] + h["x2"]) / 2, (h["y1"] + h["y2"]) / 2 - 1.3))
        fp.Value().SetVisible(False)
        for k, (x, y) in enumerate([(h["x1"], h["y1"]), (h["x2"], h["y2"])]):
            pad = pcbnew.PAD(fp)
            pad.SetNumber(str(k + 1))
            pad.SetAttribute(pcbnew.PAD_ATTRIB_PTH)
            pad.SetLayerSet(pad.PTHMask())
            pad.SetShape(pcbnew.F_Cu, pcbnew.PAD_SHAPE_CIRCLE)
            pad.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I(MM(1.9), MM(1.9)))
            pad.SetDrillSize(pcbnew.VECTOR2I(MM(0.8), MM(0.8)))
            pad.SetPosition(pt(x, y))
            pad.SetNet(netmap[h["net"]])
            fp.Add(pad)
        board.Add(fp)
        t = pcbnew.PCB_TRACK(board)                           # the wire itself, so DRC sees the link connected
        t.SetStart(pt(h["x1"], h["y1"]))
        t.SetEnd(pt(h["x2"], h["y2"]))
        t.SetWidth(MM(0.8))
        t.SetLayer(pcbnew.F_Cu)
        t.SetNet(netmap[h["net"]])
        board.Add(t)


def finish(mod, out_dir):
    """add the repair pass's tracks, wire links, air wires and copper labels (repair.json), refill GND, save."""
    path = os.path.join(out_dir, mod.NAME + ".kicad_pcb")
    board = pcbnew.LoadBoard(path)
    netmap = nets_of(board)
    rep_ = json.load(open(os.path.join(out_dir, "repair.json")))
    for x1, y1, x2, y2, w, net in rep_["segments"]:
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(pt(x1, y1))
        t.SetEnd(pt(x2, y2))
        t.SetWidth(MM(w))
        t.SetLayer(pcbnew.B_Cu)
        t.SetNet(netmap[net])
        board.Add(t)
    add_hops(board, rep_["hops"], netmap)
    for i, j in enumerate(x for x in rep_.get("airwires", []) if not x.get("open")):
        s = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pt(j["x1"], j["y1"]))
        s.SetEnd(pt(j["x2"], j["y2"]))
        s.SetLayer(pcbnew.F_SilkS)
        s.SetWidth(MM(0.3))
        board.Add(s)
        text(board, f"A{i + 1}", (j["x1"] + j["x2"]) / 2, (j["y1"] + j["y2"]) / 2 - 1.0, pcbnew.F_SilkS, 1.0)
    for lb in rep_.get("labels", []):                          # copper text, mirrored: reads right from the copper side
        text(board, lb["text"], lb["x"], lb["y"], pcbnew.B_Cu, lb["size"], mirror=True, angle=lb.get("angle", 0))
    gnd_zone(board, mod, netmap)
    board.Save(path)
    print(f"finished: {len(rep_['hops'])} wire links, {len(rep_.get('airwires', []))} air wires, "
          f"{len(rep_.get('labels', []))} copper labels -> {path}")


def apply(mod, out_dir):
    path = os.path.join(out_dir, mod.NAME + ".kicad_pcb")
    board = pcbnew.LoadBoard(path)
    routes = json.load(open(os.path.join(out_dir, "routes.json")))
    netmap = {n.GetNetname(): n for n in board.GetNetInfo().NetsByName().values()} if hasattr(board.GetNetInfo(), "NetsByName") else {}
    if not netmap:
        for code in range(board.GetNetCount()):
            n = board.FindNet(code)
            if n:
                netmap[n.GetNetname()] = n
    for x1, y1, x2, y2, w, net in routes["segments"]:
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(pt(x1, y1))
        t.SetEnd(pt(x2, y2))
        t.SetWidth(MM(w))
        t.SetLayer(pcbnew.B_Cu)
        t.SetNet(netmap[net])
        board.Add(t)
    for i, h in enumerate(routes.get("hops", [])):           # wire link: 2 holes + an insulated wire on the component side
        fp = pcbnew.FOOTPRINT(board)
        fp.SetReference(f"W{i + 1}")
        fp.SetValue("wire link")
        fp.SetPosition(pt(h["x1"], h["y1"]))
        fp.Reference().SetLayer(pcbnew.F_SilkS)
        fp.Reference().SetTextSize(pcbnew.VECTOR2I(MM(1.0), MM(1.0)))
        fp.Reference().SetPosition(pt((h["x1"] + h["x2"]) / 2, (h["y1"] + h["y2"]) / 2 - 1.3))
        fp.Value().SetVisible(False)
        for k, (x, y) in enumerate([(h["x1"], h["y1"]), (h["x2"], h["y2"])]):
            pad = pcbnew.PAD(fp)
            pad.SetNumber(str(k + 1))
            pad.SetAttribute(pcbnew.PAD_ATTRIB_PTH)
            pad.SetLayerSet(pad.PTHMask())
            pad.SetShape(pcbnew.F_Cu, pcbnew.PAD_SHAPE_CIRCLE)
            pad.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I(MM(1.9), MM(1.9)))
            pad.SetDrillSize(pcbnew.VECTOR2I(MM(0.8), MM(0.8)))
            pad.SetPosition(pt(x, y))
            pad.SetNet(netmap[h["net"]])
            fp.Add(pad)
        board.Add(fp)
        t = pcbnew.PCB_TRACK(board)                           # the wire itself, so DRC sees the link connected
        t.SetStart(pt(h["x1"], h["y1"]))
        t.SetEnd(pt(h["x2"], h["y2"]))
        t.SetWidth(MM(0.8))
        t.SetLayer(pcbnew.F_Cu)
        t.SetNet(netmap[h["net"]])
        board.Add(t)
    for i, j in enumerate(routes.get("airwires", [])):       # left over: insulated wire from pad to pad
        s = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pt(j["x1"], j["y1"]))
        s.SetEnd(pt(j["x2"], j["y2"]))
        s.SetLayer(pcbnew.F_SilkS)
        s.SetWidth(MM(0.3))
        board.Add(s)
        text(board, f"A{i + 1}", (j["x1"] + j["x2"]) / 2, (j["y1"] + j["y2"]) / 2 - 1.0, pcbnew.F_SilkS, 1.0)
    if routes.get("gnd_fill", True) and "GND" in netmap:
        z = pcbnew.ZONE(board)
        z.SetLayer(pcbnew.B_Cu)
        z.SetNet(netmap["GND"])
        z.SetLocalClearance(MM(mod.CLEARANCE + 0.2))
        z.SetMinThickness(MM(0.8))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(MM(0.6))
        z.SetThermalReliefSpokeWidth(MM(1.0))
        ol = z.Outline()
        ol.NewOutline()
        for x, y in inset(outline(mod), mod.EDGE_CLEARANCE):
            ol.Append(MM(x), MM(y))
        board.Add(z)
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    board.Save(path)
    print(f"applied {len(routes['segments'])} track segments, {len(routes.get('hops', []))} wire links, "
          f"{len(routes.get('airwires', []))} air wires -> {path}")


def read(pcb_path, out_json, layers=1):
    """what a board edited by hand in KiCad really holds (board frame: mm from the outline's top-left corner): outline
    size + origin, every footprint with its pads, and the F.Cu wire links. The export uses it instead of the data file."""
    board = pcbnew.LoadBoard(pcb_path)
    mm = pcbnew.ToMM
    # the outline's own corners (the edges' bounding box would add half the line width on every side)
    pts = [q for d in board.GetDrawings() if d.GetLayer() == pcbnew.Edge_Cuts for q in (d.GetStart(), d.GetEnd())]
    xs, ys = [mm(q.x) for q in pts], [mm(q.y) for q in pts]
    ox, oy = min(xs), min(ys)
    P = lambda p: [round(mm(p.x) - ox, 3), round(mm(p.y) - oy, 3)]
    parts, pads, hops = [], [], []
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        fpads = [pd for pd in fp.Pads() if pd.IsOnLayer(pcbnew.B_Cu)]
        for pd in fpads:
            pads.append({"ref": ref, "pad": pd.GetNumber(), "net": pd.GetNetname(), "x": P(pd.GetPosition())[0], "y": P(pd.GetPosition())[1]})
        if ref:
            x, y = P(fp.GetPosition())
            parts.append({"ref": ref, "value": fp.GetValue(), "footprint": fp.GetFPID().GetUniStringLibItemName(),
                          "x": x, "y": y, "rot": fp.GetOrientationDegrees(),
                          "nets": {pd.GetNumber(): pd.GetNetname() for pd in fpads if pd.GetNetname()},
                          "pads": [P(pd.GetPosition()) for pd in fpads]})
    # one wire link = F.Cu pieces joined end to end (a link drawn in several pieces is still one wire)
    # (only on a single-sided board: on a 2-layer board F.Cu tracks are ordinary copper, not links)
    fcu = [(t.GetNetname(), P(t.GetStart()), P(t.GetEnd())) for t in board.GetTracks()
           if t.GetClass() == "PCB_TRACK" and t.GetLayer() == pcbnew.F_Cu and layers < 2]
    key = lambda q: (round(q[0], 2), round(q[1], 2))
    group = list(range(len(fcu)))
    def root(i):
        while group[i] != i:
            group[i] = group[group[i]]
            i = group[i]
        return i
    at = {}
    for i, (_, a, c) in enumerate(fcu):
        for q in (a, c):
            j = at.setdefault(key(q), i)
            group[root(i)] = root(j)
    links = {}
    for i, (net, a, c) in enumerate(fcu):
        links.setdefault(root(i), []).append((net, a, c))
    for segs in links.values():
        deg = {}
        for _, a, c in segs:
            for q in (a, c):
                deg[key(q)] = deg.get(key(q), 0) + 1
        tips = [q for q, n in deg.items() if n == 1] or [key(segs[0][1]), key(segs[0][2])]
        (x1, y1), (x2, y2) = tips[0], tips[-1]
        length = sum(math.hypot(c[0] - a[0], c[1] - a[1]) for _, a, c in segs)
        if length > 0.5:                                       # skip lone snap stubs
            hops.append({"net": segs[0][0], "x1": x1, "y1": y1, "x2": x2, "y2": y2, "length": round(length, 2)})
    ntr = sum(1 for t in board.GetTracks() if t.GetClass() == "PCB_TRACK" and t.GetLayer() == pcbnew.B_Cu)
    json.dump({"origin": [ox, oy], "w": round(max(xs) - ox, 2), "h": round(max(ys) - oy, 2), "tracks": ntr,
               "parts": parts, "pads": pads, "hops": hops}, open(out_json, "w"), indent=1)


if __name__ == "__main__":
    step = sys.argv[1]
    if step == "read":
        read(sys.argv[2], sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 1)
        sys.exit()
    board_py, out_dir = sys.argv[2:4]
    m = load_board_module(board_py)
    {"build": build, "apply": apply, "ses": ses, "finish": finish}[step](m, out_dir)
