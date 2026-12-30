import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';

const TOOL = { driver: 'long hex key', 'L-key': 'short L-key only' };

export class AssemblyGuide {
  static async load({ url, parent, material }) {
    const [data, gl] = await Promise.all([
      fetch(url + 'steps.json').then((r) => { if (!r.ok) throw new Error('no steps.json'); return r.json(); }),
      new GLTFLoader().loadAsync(url + 'parts.glb')]);
    return new AssemblyGuide(data, gl.scene, parent, material);
  }

  constructor(data, scene, parent, material) {
    this.data = data;
    this.group = new THREE.Group();
    this.group.name = 'assembly-guide';
    this.group.visible = false;
    parent.add(this.group);
    this.items = [];
    this.byName = new Map();
    this.lit = [];
    this.hi = new Map();                               // material uuid -> its brighter copy
    scene.updateMatrixWorld(true);
    const geoms = new Map();
    scene.traverse((o) => { if (o.isMesh) { const g = o.geometry.toNonIndexed(); g.applyMatrix4(o.matrixWorld); g.computeVertexNormals(); geoms.set(o.name, g); if (o.parent) geoms.set(o.parent.name, g); } });
    for (const [name, it] of Object.entries(data.items)) {
      const holder = new THREE.Group(), g = geoms.get(it.node);
      if (!g) { console.warn('assembly guide: no mesh for', name); continue; }
      const mesh = new THREE.Mesh(g, material(it.src, it));
      holder.add(mesh);
      this.group.add(holder);
      const rec = { name, ...it, holder, mesh };
      this.items.push(rec);
      this.byName.set(name, rec);
    }
    this.count = data.steps.length;
    this.offAt = new Map();                            // item -> step in which it comes off on its own
    data.steps.forEach((s, i) => s.waves.flat().forEach((q) => this.offAt.set(q.item, i)));
  }

  steps() {
    return this.data.steps.map((s) => {
      const moves = [], h = (n) => this.byName.get(n)?.holder;
      if (s.group) {
        const objs = s.group.items.map(h), legs = [...s.group.path], n = legs.length + (s.group.carry ? 1 : 0);
        legs.forEach((l, i) => moves.push({ objs, dir: l.dir, by: l.by, at: [i / n, (i + 1) / n] }));
        if (s.group.carry) {
          const v = new THREE.Vector3(...s.group.carry), d = v.length(); v.normalize();
          moves.push({ objs, dir: v.toArray(), by: d, at: [(n - 1) / n, 1] });
        }
      }
      const w = s.waves.length;
      s.waves.forEach((wave, k) => {
        const a = k / (w + 0.4), b = Math.min(1, (k + 1.4) / (w + 0.4));      // waves overlap a little
        for (const { item, path } of wave) {
          const last = path.length - 1, mid = a + (b - a) * 0.4;
          path.forEach((l, i) => moves.push({ objs: [h(item)], dir: l.dir, ...(i < last ? { by: l.by } : {}),
            at: last ? (i < last ? [a, mid] : [mid, b]) : [a, b] }));
        }
      });
      const leg = (s.waves[0]?.[0]?.item || '').slice(0, 2);
      return { title: s.title, detail: s.detail, build: s.build, screws: this.screwText(s), zone: 'guide:' + s.set, moves, leg };
    });
  }

  screwText(s) {
    return (s.screws || []).map((q) => `${q.n} × M${q.M} × ${q.len} · ${q.key} mm hex, ${TOOL[q.tool] || q.tool}`);
  }

  names(i) {
    const s = this.data.steps[i];
    return s ? [...(s.group ? s.group.items : []), ...s.waves.flat().map((q) => q.item)] : [];
  }

  boxAll() { this.group.updateWorldMatrix(true, true); return new THREE.Box3().setFromObject(this.group); }

  partText(i) {
    const n = new Map();
    for (const q of this.names(i)) { const r = this.byName.get(q); if (r) { const l = r.label.replace(/^H[12] /, ''); n.set(l, (n.get(l) || 0) + 1); } }
    return [...n].map(([k, v]) => (v > 1 ? `${v} × ${k}` : k)).join(', ');
  }

  highlight(i, dim = false) {
    if (this.litStep === i && this.dim === dim) return;
    this.litStep = i; this.dim = dim;
    for (const r of this.lit) if (r.mesh.material.userData.agOf) r.mesh.material = r.mesh.material.userData.agOf;
    this.lit = [];
    if (i == null) return;
    if (dim) {
      for (const r of this.items) {
        if (!((this.offAt.get(r.name) ?? 1e9) < i) || r.holder.userData.ptState === 'ghost') continue;
        const m = r.mesh.material;
        let h = this.hi.get(m.uuid + 'dim');
        if (!h) {
          h = m.clone(); h.userData = { agOf: m }; h.transparent = true; h.opacity = Math.min(0.1, m.opacity); h.depthWrite = false;
          this.hi.set(m.uuid + 'dim', h);
        }
        r.mesh.material = h;
        this.lit.push(r);
      }
    }
    for (const q of this.names(i)) {
      const r = this.byName.get(q);
      if (!r || r.holder.userData.ptState === 'ghost') continue;
      const m = r.mesh.material;
      const small = r.kind !== 'part', key = m.uuid + small;       // screws and nuts glow, big parts only warm up
      let h = this.hi.get(key);
      if (!h) {
        h = m.clone(); h.userData = { agOf: m };
        if (h.emissive) { h.emissive.set(0xffc53d); h.emissiveIntensity = small ? 0.55 : 0.13; }
        h.transparent = false; h.opacity = 1; h.depthWrite = true;
        this.hi.set(key, h);
      }
      r.mesh.material = h;
      this.lit.push(r);
    }
  }

  box(i) {
    this.group.updateWorldMatrix(true, true);                         // right after a jump the matrices are still the old ones
    const b = new THREE.Box3();
    const rs = this.names(i).map((q) => this.byName.get(q)).filter(Boolean);
    const one = rs.some((r) => r.leg === 'H1') && rs.some((r) => r.leg === 'H2') ? rs.filter((r) => r.leg !== 'H2') : rs;   // the same on both legs: look at one
    for (const r of one) b.expandByObject(r.holder);
    return b;
  }
}
