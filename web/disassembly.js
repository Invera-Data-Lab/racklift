// Disassembly - reusable step-by-step exploded view for the RackLift5 THREE.js viewers.
//
// An exploded view that follows how the robot really comes apart: an ordered list of steps (service / disassembly
// order; read backwards it is the assembly order). Each step removes one part or group along its real removal
// direction, fasteners first; parts removed in earlier steps stay out. Served by the dashboard at /web/disassembly.js.
//
//   import { Disassembly } from '/racklift/web/disassembly.js';
//   const dis = new Disassembly([
//     { title: 'R58 shroud', detail: '4x M2 x 14 top + 2x M3 x 10 front screws', zone: 'robot', moves: [
//         { objs: [screwsHolder], dir: [0, 0, 1], at: [0, 0.5] },    // screws out first (first half of the step)
//         { objs: [shroudHolder], dir: [0, 0, 1], at: [0.35, 1] },
//     ] },
//     ...
//   ]);
//   dis.set(t);          // t = 0 (assembled) .. dis.length (fully apart); fractions animate inside a step
//   dis.step(t)          // -> { index, step } of the step that t is in
//
// How far each part travels is worked out from the real part sizes (layout()), so the explode never breaks the order:
//   - every part moves at least far enough to clear its own seat (its size along the direction + a gap)
//   - a part never ends up past a part that was removed after it on the same path: the steps are laid out from the
//     last one backwards, and each earlier part is pushed out beyond the later ones it would otherwise travel through.
//     Inside one step the move that starts first (the fasteners) ends outermost.
//   - `zone` keeps unrelated groups apart: only parts of the same zone stack (a zone-less step stacks against all)
//   - an optional `dist` (mm) is a minimum travel for that move
// Until every part's mesh has loaded the moves use their `dist` (or 40 mm); layout() runs by itself once they have.
//
// Expects: every obj is a THREE.Object3D that is already in the scene. Each one is wrapped once in an extra group
// (inserted between it and its parent) and only that group is moved, in the parent's frame: the object's own position
// / rotation stay free for animations (fork travel, swivel, pinion spin). dir is a unit vector in that parent frame;
// an object can move in several steps (e.g. a whole leg, then parts of it) and the offsets add up.
import * as THREE from 'three';

const clamp01 = (v) => Math.min(1, Math.max(0, v));
const ease = (v) => v * v * (3 - 2 * v);
const GAP = 14;                                       // mm between stacked parts

export function explodeWrap(obj) {
  if (obj.userData.exWrap) return obj.userData.exWrap;
  const g = new THREE.Group();
  g.name = 'explode:' + (obj.name || '');
  obj.parent.add(g);
  g.add(obj);
  obj.userData.exWrap = g;
  return g;
}

const isAncestor = (a, b) => { for (let p = b.parent; p; p = p.parent) if (p === a) return true; return false; };
const hasMesh = (o) => { let m = false; o.traverse((c) => { if (c.isMesh && c.geometry) m = true; }); return m; };

export class Disassembly {
  constructor(steps) {
    this.steps = steps;
    this.wraps = new Set();
    for (const s of steps)
      for (const m of s.moves) {
        m.wraps = (m.objs || []).filter(Boolean).map(explodeWrap);
        m.wraps.forEach((w) => this.wraps.add(w));
        m.dists = new Map();                          // wrap -> travel (in its parent's units), from layout()
      }
    this.t = 0;
    this.laidOut = false;
  }

  get length() { return this.steps.length; }

  ready() { for (const w of this.wraps) if (!hasMesh(w)) return false; return true; }

  // work out every move's travel from the part sizes (see the header). Call again if the scene changes.
  layout() {
    for (const w of this.wraps) w.position.set(0, 0, 0);
    const placed = [];                                // { wrap, zone, box } of moves already laid out (later steps)
    const box = new THREE.Box3(), swept = new THREE.Box3(), tmp = new THREE.Box3();
    const proj = (b, d, pick) => {                    // min / max of a box along direction d
      let v = pick === 'max' ? -Infinity : Infinity;
      for (let i = 0; i < 8; i++) {
        const p = d.x * (i & 1 ? b.max.x : b.min.x) + d.y * (i & 2 ? b.max.y : b.min.y) + d.z * (i & 4 ? b.max.z : b.min.z);
        v = pick === 'max' ? Math.max(v, p) : Math.min(v, p);
      }
      return v;
    };
    const root = [...this.wraps][0];
    let top = root; while (top && top.parent) top = top.parent;
    for (let i = this.steps.length - 1; i >= 0; i--) {
      const st = this.steps[i];
      const moves = [...st.moves].sort((a, b) => (b.at ? b.at[0] : 0) - (a.at ? a.at[0] : 0));   // later-starting first
      for (const m of moves) {
        for (const w of m.wraps) {
          top.updateMatrixWorld(true);
          box.setFromObject(w);
          if (box.isEmpty()) { m.dists.set(w, m.dist || 40); continue; }
          const pm = w.parent.matrixWorld;
          const dl = new THREE.Vector3(...m.dir);
          const dw = dl.clone().transformDirection(pm);                 // unit direction in world
          const scale = new THREE.Vector3(...m.dir).applyMatrix3(new THREE.Matrix3().setFromMatrix4(pm)).length() || 1;
          const lo = proj(box, dw, 'min'), hi = proj(box, dw, 'max');
          let s = Math.max((m.dist || 0) * scale, hi - lo + GAP);       // clear its own seat
          swept.copy(box).union(tmp.copy(box).translate(dw.clone().multiplyScalar(1e5)));
          for (const p of placed) {                                     // never end up past a later-removed part
            if (p.wrap === w || isAncestor(p.wrap, w) || isAncestor(w, p.wrap)) continue;
            if (st.zone && p.zone && st.zone !== p.zone) continue;
            if (!swept.intersectsBox(p.box)) continue;
            const need = proj(p.box, dw, 'max') - lo + GAP;
            if (need > s) s = need;
          }
          m.dists.set(w, s / scale);
          w.position.addScaledVector(dl, s / scale);
          const shift = dw.clone().multiplyScalar(s);
          for (const p of placed) if (isAncestor(w, p.wrap)) p.box.translate(shift);   // children move with it
          const own = placed.find((p) => p.wrap === w);
          const moved = box.clone().translate(shift);
          if (own) own.box = moved; else placed.push({ wrap: w, zone: st.zone, box: moved });
        }
      }
    }
    this.laidOut = true;
    this.set(this.t);
  }

  set(t) {
    if (!this.laidOut && this.ready()) { this.t = t; this.layout(); return; }
    this.t = Math.min(this.steps.length, Math.max(0, Number(t) || 0));
    const off = new Map();
    this.steps.forEach((s, i) => {
      const f = clamp01(this.t - i);
      if (f <= 0) return;
      for (const m of s.moves) {
        const [a, b] = m.at || [0, 1];
        const g = ease(clamp01((f - a) / Math.max(1e-6, b - a)));
        for (const w of m.wraps) {
          const d = (m.dists.get(w) ?? (m.dist || 40)) * g;
          const v = off.get(w) || new THREE.Vector3();
          v.x += m.dir[0] * d; v.y += m.dir[1] * d; v.z += m.dir[2] * d;
          off.set(w, v);
        }
      }
    });
    for (const w of this.wraps) {
      const v = off.get(w);
      if (v) w.position.copy(v); else w.position.set(0, 0, 0);
    }
  }

  step(t = this.t) {
    const index = Math.min(this.steps.length - 1, Math.max(0, Math.ceil(t) - 1));
    return { index, step: this.steps[index] };
  }
}
