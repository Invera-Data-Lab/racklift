"""Find teardrop holes (round hole + pointed ~45-degree roof) in a mesh and fill the roof back to a perfect circle.

Detection: two planar roof faces (downward, ~45 degrees) facing each other across a horizontal ridge. The round
part is then measured with rays (bottom of the hole and its width at the centre height) and verified on the lower
half of the circle; the roof must poke clearly above the circle. Pointed slot tops without a round hole (U-slot or
gothic gables) fail the circle check and are left alone. Roof planes shared by several holes on one line (e.g. both
prongs of a clevis) are split into separate stretches along the hole axis.

Fill: (real hole cross-section above the centre, grown 0.05 mm into the wall) minus the exact circle, extruded
along the hole over the length of the roof.
"""
import math
import numpy as np
import trimesh
from shapely.geometry import Point, Polygon


def _patches(m):
    """Planar groups of downward ~45-degree faces: list of (normal, face indices)."""
    n = m.face_normals
    sel = np.where((n[:, 2] < -0.6) & (n[:, 2] > -0.8) & (m.area_faces > 1e-4))[0]
    out = []
    if len(sel) == 0:
        return out
    key = np.round(np.c_[n[sel] * 50, (m.triangles_center[sel] * n[sel]).sum(1) * 5])
    _, inv = np.unique(key, axis=0, return_inverse=True)
    inv = np.asarray(inv).ravel()
    for k in range(inv.max() + 1):
        f = sel[inv == k]
        out.append((n[f].mean(0), f))
    return out


def _spans(m, fs, axis):
    segs = sorted(((m.triangles[k] @ axis).min(), (m.triangles[k] @ axis).max()) for k in fs)
    out = []
    for a0, a1 in segs:
        if out and a0 <= out[-1][1] + 0.05:
            out[-1][1] = max(out[-1][1], a1)
        else:
            out.append([a0, a1])
    return out


def _hit(m, o, d):
    loc, idx, _ = m.ray.intersects_location(np.asarray(o, float)[None], np.asarray(d, float)[None], multiple_hits=False)
    return loc[0] if len(idx) else None


def _check(m, axis, perp, va, vb, s0, s1, tol):
    ztop = max(va[:, 2].max(), vb[:, 2].max())
    u_apex = (va[np.argmax(va[:, 2])] @ perp + vb[np.argmax(vb[:, 2])] @ perp) / 2
    base = axis * ((s0 + s1) / 2)

    def P(u, z):
        q = base + perp * u
        return np.array([q[0], q[1], z])

    hb = _hit(m, P(u_apex, ztop - 0.3), [0, 0, -1.0])                  # hole bottom under the apex
    if hb is None:
        return None
    zb = hb[2]
    r0 = (ztop - zb) / (1 + math.sqrt(2))                               # teardrop: apex ~ r*sqrt2 above centre
    if not (0.6 < r0 < 30):
        return None
    hl = _hit(m, P(u_apex, zb + r0), -perp)
    hr = _hit(m, P(u_apex, zb + r0), perp)
    if hl is None or hr is None:
        return None
    ul, ur = hl @ perp, hr @ perp
    r = (ur - ul) / 2
    uc = (ur + ul) / 2
    zc = zb + r
    if not (0.6 < r < 30) or abs(uc - u_apex) > 0.25 * r:
        return None
    c3 = P(uc, zc)
    for ang in (-150, -120, -90, -60, -30, 0, 180):                    # lower half must be the circle
        d = perp * math.cos(math.radians(ang)) + np.array([0, 0, math.sin(math.radians(ang))])
        h = _hit(m, c3, d)
        if h is None or abs(np.linalg.norm(h - c3) - r) > max(tol, 0.06 * r):
            return None
    if ztop - zc < r * 1.15:                                            # no pointed roof -> already a round hole
        return None
    return {"axis": axis.round(5).tolist(), "perp": perp.round(5).tolist(), "s0": float(s0), "s1": float(s1),
            "u": float(uc), "zc": float(zc), "r": float(r), "apex_z": float(ztop),
            "centre_mid": c3.round(3).tolist(), "length": float(s1 - s0)}


def find(m, tol=0.15):
    pats = _patches(m)
    holes = []
    for i in range(len(pats)):
        na, fa = pats[i]
        for j in range(i + 1, len(pats)):
            nb, fb = pats[j]
            if np.linalg.norm(na[:2] + nb[:2]) > 0.08:                   # roof faces must face each other
                continue
            axis = np.cross(na, nb)
            axis[2] = 0
            if np.linalg.norm(axis) < 0.5:
                continue
            axis /= np.linalg.norm(axis)
            perp = np.cross([0, 0, 1.0], axis)
            for a0, a1 in _spans(m, fa, axis):
                for b0, b1 in _spans(m, fb, axis):
                    s0, s1 = max(a0, b0), min(a1, b1)
                    if s1 - s0 < 0.5:
                        continue
                    inA = [k for k in fa if (m.triangles[k] @ axis).max() > s0 + 0.01 and (m.triangles[k] @ axis).min() < s1 - 0.01]
                    inB = [k for k in fb if (m.triangles[k] @ axis).max() > s0 + 0.01 and (m.triangles[k] @ axis).min() < s1 - 0.01]
                    if not inA or not inB:
                        continue
                    h = _check(m, axis, perp, m.triangles[inA].reshape(-1, 3), m.triangles[inB].reshape(-1, 3), s0, s1, tol)
                    if h and not any(np.linalg.norm(np.subtract(h["centre_mid"], o["centre_mid"])) < 0.5 for o in holes):
                        holes.append(h)
    return holes


def fill_solid(m, h, grow=0.05):
    """Solid that turns the pointed roof back into the circle: (real hole cross-section above the centre) - circle."""
    ax = np.array(h["axis"]); pe = np.array(h["perp"]); r = h["r"]
    smid = (h["s0"] + h["s1"]) / 2
    sec = m.section(plane_origin=ax * smid, plane_normal=ax)
    if sec is None:
        return None
    probe = Point(h["u"], h["zc"] + 0.5 * r)
    loop = None
    for d in sec.discrete:
        q = Polygon(np.c_[d @ pe, d[:, 2]]).buffer(0)
        if q.area > 0 and q.contains(probe) and q.area < 30 * r * r:
            if loop is None or q.area < loop.area:
                loop = q                                                  # smallest loop around it = the hole
    if loop is None:
        return None
    circle = Point(h["u"], h["zc"]).buffer(r, 256)
    upper = Polygon([(h["u"] - 3 * r, h["zc"]), (h["u"] + 3 * r, h["zc"]),
                     (h["u"] + 3 * r, h["zc"] + 4 * r), (h["u"] - 3 * r, h["zc"] + 4 * r)])
    reg = loop.buffer(grow, join_style=2).intersection(upper).difference(circle)
    parts = []
    L = h["s1"] - h["s0"]
    for g in (reg.geoms if hasattr(reg, "geoms") else [reg]):
        if g.area < 1e-3:
            continue
        p = trimesh.creation.extrude_polygon(g, height=L + 0.02)          # (u, z) in XY, along +Z = axis
        M = np.eye(4)
        M[:3, 0] = pe; M[:3, 1] = [0, 0, 1.0]; M[:3, 2] = ax; M[:3, 3] = ax * (h["s0"] - 0.01)
        p.apply_transform(M)
        if p.volume < 0:
            p.invert()
        parts.append(p)
    return trimesh.util.concatenate(parts) if parts else None


def insert_solid(m, h, wall=0.6, gap=0.2, neck=0.5, neck_h=0.4, pin=0.8, pin_pitch=3.0, step=0.5):
    """Tear-off insert for a round horizontal hole: thin fin(s) along the hole axis, from the hole floor to just
    under the round top, attached only by necked snap pins at both ends (pull it out along the hole)."""
    ax = np.array(h["axis"]); pe = np.array(h["perp"]); r = h["r"]
    offs = [0.0] if r <= 6 else [0.0, -0.5 * r, 0.5 * r]               # big holes: side fins keep bridges short
    parts = []
    s = h["s0"] + 0.3
    run = pin_pitch
    while s < h["s1"] - 0.3:
        for u in offs:
            c = ax * s + pe * (h["u"] + u)
            half = math.sqrt(max(r * r - u * u, 0))
            top = h["zc"] + half; bot = h["zc"] - half
            z0 = bot + gap + neck_h; z1 = top - gap - neck_h
            if z1 - z0 < 0.8:
                continue
            b = trimesh.creation.box(extents=[wall, step + 0.02, z1 - z0])
            R = np.eye(4); R[:3, 0] = pe; R[:3, 1] = ax; R[:3, 2] = [0, 0, 1.0]
            R[:3, 3] = [c[0], c[1], (z0 + z1) / 2]
            b.apply_transform(R); parts.append(b)
            if run >= pin_pitch:                                          # necked pins: top and bottom
                for zz0, zz1 in ((z1 - 0.3, z1 + 0.01), (z0 - 0.01, z0 + 0.3)):
                    p = trimesh.creation.box(extents=[pin, pin, zz1 - zz0]); T = R.copy(); T[:3, 3] = [c[0], c[1], (zz0 + zz1) / 2]
                    p.apply_transform(T); parts.append(p)
                for zz0, zz1 in ((z1, top + 0.1), (bot - 0.1, z0)):
                    p = trimesh.creation.box(extents=[neck, neck, zz1 - zz0]); T = R.copy(); T[:3, 3] = [c[0], c[1], (zz0 + zz1) / 2]
                    p.apply_transform(T); parts.append(p)
        run = 0.0 if run >= pin_pitch else run + step
        s += step
    return trimesh.util.concatenate(parts) if parts else None


def _fit_circle(P):
    """Algebraic least-squares circle (u, z) -> (cu, cz, r, rms)."""
    A = np.c_[2 * P[:, 0], 2 * P[:, 1], np.ones(len(P))]
    b = (P ** 2).sum(1)
    sol, *_ = np.linalg.lstsq(A, b, rcond=None)
    cu, cz = sol[0], sol[1]
    r = math.sqrt(max(sol[2] + cu * cu + cz * cz, 1e-9))
    rms = float(np.sqrt(np.mean((np.hypot(P[:, 0] - cu, P[:, 1] - cz) - r) ** 2)))
    return cu, cz, r, rms


def find_any(m, step=1.0, min_r=0.8, max_r=30.0):
    """Pointed-top round holes of ANY roof shape, with a horizontal axis along X or Y. Each section loop whose lower
    part is a circle (rms < 3 % of r) and whose top pokes > 15 % of r above that circle is a candidate; candidates
    with the same circle in consecutive sections form one hole."""
    found = []
    for ax in (0, 1):
        axis = np.zeros(3); axis[ax] = 1.0
        perp = np.cross([0, 0, 1.0], axis)
        lo, hi = m.bounds[0][ax], m.bounds[1][ax]
        cands = []
        for s in np.arange(lo + step / 2, hi, step):
            sec = m.section(plane_origin=axis * s, plane_normal=axis)
            if sec is None:
                continue
            for d in sec.discrete:
                if len(d) < 16:
                    continue
                P = np.c_[d @ perp, d[:, 2]]
                poly = Polygon(P)
                if not poly.is_valid or poly.area < math.pi * min_r ** 2 * 0.8:
                    continue
                zmin, zmax = P[:, 1].min(), P[:, 1].max()
                w = np.ptp(P[:, 0])
                low = P[P[:, 1] < zmin + 0.75 * w / 2 + 1e-6]
                if len(low) < 8:
                    continue
                cu, cz, r, rms = _fit_circle(low)
                if not (min_r < r < max_r) or rms > 0.03 * r + 0.02 or abs(w / 2 - r) > 0.1 * r + 0.05:
                    continue
                if zmax - cz < 1.15 * r:
                    continue                                              # round (or flat) top: fine
                if poly.area > math.pi * r * r * 1.6:
                    continue                                              # much bigger than a teardrop: slot/pocket
                cands.append((s, cu, cz, r))
        cands.sort()
        used = [False] * len(cands)
        for i, (s, cu, cz, r) in enumerate(cands):
            if used[i]:
                continue
            grp = [i]; used[i] = True; last = s
            for j in range(i + 1, len(cands)):
                s2, cu2, cz2, r2 = cands[j]
                if used[j] or s2 - last > step * 1.5:
                    continue
                if abs(cu2 - cu) < 0.2 and abs(cz2 - cz) < 0.2 and abs(r2 - r) < 0.15:
                    grp.append(j); used[j] = True; last = s2
            if len(grp) < 2:
                continue
            ss = [cands[k][0] for k in grp]
            s0, s1 = min(ss) - step / 2, max(ss) + step / 2
            c3 = axis * ((s0 + s1) / 2) + perp * cu; c3[2] = cz
            found.append({"axis": axis.round(5).tolist(), "perp": perp.round(5).tolist(), "s0": float(s0), "s1": float(s1),
                          "u": float(cu), "zc": float(cz), "r": float(r), "centre_mid": c3.round(3).tolist(),
                          "length": float(s1 - s0), "detector": "section"})
    return found
