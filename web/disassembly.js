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
    for (const w of this.wraps) w.updateWorldMatrix(true, true);
    for (let i = this.steps.length - 1; i >= 0; i--) {
      const st = this.steps[i];
      const moves = [...st.moves].sort((a, b) => (b.at ? b.at[0] : 0) - (a.at ? a.at[0] : 0));   // later-starting first
      for (const m of moves) {
        if (m.by != null) {                             // exact travel: the whole group as one piece
          const dl = new THREE.Vector3(...m.dir);
          for (const w of m.wraps) {
            m.dists.set(w, m.by);
            const shift = dl.clone().multiplyScalar(m.by).applyMatrix3(new THREE.Matrix3().setFromMatrix4(w.parent.matrixWorld));
            w.position.addScaledVector(dl, m.by);
            for (const p of placed) if (p.wrap === w || isAncestor(w, p.wrap)) p.box.translate(shift);
          }
          continue;
        }
        for (const w of m.wraps) {
          w.updateWorldMatrix(true, true);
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
          const d = (m.dists.get(w) ?? m.by ?? (m.dist || 40)) * g;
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
