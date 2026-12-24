// HoverLabel - reusable "what is this part?" tooltip for the RackLift5 THREE.js viewers.
//
// Hover the mouse over a part: a small label next to the cursor shows its name (the parts-tree label, e.g.
// "P01 carriage pod + 40T + arm") and where it sits ("H1 upper leg › Turning carriage"). Served at /web/hover_label.js.
//
//   import { HoverLabel, labelsFromTree } from '/racklift/web/hover_label.js';
//   const labels = labelsFromTree(TREE);                 // part key -> { name, path } from a PartTree SPEC
//   for (const [key, holders] of Object.entries(HOLDERS)) holders.forEach(h => { h.userData.partKey = key; });
//   new HoverLabel(renderer.domElement, camera, scene, (key) => labels[key], (key) => linkOf(key));
// Optional 5th argument link(key) -> { text, go() } or null: the label then says "click: <text>" and a click (not a drag)
// on the part calls go(), e.g. to open it in the Print & Build Parts page.
//
// The hovered part also lights up slightly (its meshes get a brighter copy of their material while hovered).
// Expects: every part's holder object has userData.partKey (its key in the tree); meshes under it are hit-tested.
// Hidden parts (any ancestor invisible) are skipped; ghosted / see-through parts (opacity < 0.5) only count when nothing
// solid is under the cursor, so you can point through a ghosted rack and still get a name for a see-through guide plane. The ray test runs at most every 60 ms and only when the mouse has moved: cheap enough for
// the full-detail meshes. No hover while a mouse button is held (orbit / pan).
import * as THREE from 'three';

// Walk a PartTree SPEC: every key in a row's `parts` gets that row's label as `name` and its ancestors as `path`.
export function labelsFromTree(spec) {
  const out = {};
  const walk = (node, path) => {
    const here = node.label === 'Everything' ? path : [...path, node.label];
    for (const key of node.parts || []) out[key] = { name: node.label, path: path.filter((p) => p !== 'Everything').slice(-2).join(' › ') };
    for (const kid of node.children || []) walk(kid, here);
  };
  walk(spec, []);
  return out;
}

const CSS = `
.hl-tip { position: fixed; z-index: 50; pointer-events: none; padding: 5px 8px; border-radius: 5px; max-width: 340px;
          background: rgba(15,20,27,0.92); border: 1px solid rgba(255,255,255,0.16); color: #e2e8f0;
          font: 12px/1.35 "IBM Plex Sans", system-ui, sans-serif; box-shadow: 0 4px 14px rgba(0,0,0,0.35); display: none; }
.hl-tip b { font-weight: 600; } .hl-tip .hl-path { color: #94a3b8; font-size: 11px; }
.hl-tip .hl-link { color: #38bdf8; font-size: 11px; margin-top: 2px; }
.hl-tip .hl-key { color: #64748b; font: 10px "IBM Plex Mono", ui-monospace, monospace; }`;

// brighter copy of a material for the hovered part (cached per material; works for ghosted copies too)
const hiCache = new Map();
function highlightOf(mat) {
  let h = hiCache.get(mat.uuid);
  if (!h) {
    h = mat.clone();
    if (h.emissive) { h.emissive = h.color ? h.color.clone().multiplyScalar(0.35) : new THREE.Color(0x333333); h.emissiveIntensity = 1; }
    else if (h.color) h.color = h.color.clone().lerp(new THREE.Color(0xffffff), 0.3);
    h.userData.hlOf = mat;
    hiCache.set(mat.uuid, h);
  }
  return h;
}

export class HoverLabel {
  constructor(dom, camera, scene, lookup, link = null) {
    this.dom = dom; this.camera = camera; this.scene = scene; this.lookup = lookup; this.link = link;
    this.current = null;                          // { key, link } of the part under the mouse
    this.ray = new THREE.Raycaster();
    this.mouse = new THREE.Vector2();
    this.pending = false; this.last = 0; this.buttons = 0; this.cx = 0; this.cy = 0; this.inside = false;
    if (!document.getElementById('hl-css')) {
      const st = document.createElement('style'); st.id = 'hl-css'; st.textContent = CSS; document.head.appendChild(st);
    }
    this.tip = document.createElement('div');
    this.tip.className = 'hl-tip';
    document.body.appendChild(this.tip);
    dom.addEventListener('pointerenter', () => { this.inside = true; });
    dom.addEventListener('pointermove', (e) => {
      this.inside = true;
      this.buttons = e.buttons; this.cx = e.clientX; this.cy = e.clientY;
      const r = dom.getBoundingClientRect();
      this.mouse.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
      if (e.buttons || window.__rlInteracting) { this.hide(); return; }
      this.schedule();
    });
    dom.addEventListener('wheel', () => this.hide(), { passive: true });
    dom.addEventListener('pointerleave', () => { this.inside = false; this.hide(); });
    dom.addEventListener('pointerdown', (e) => { this.buttons = e.buttons || 1; this.down = { x: e.clientX, y: e.clientY, cur: this.current }; this.hide(); });
    const onUp = (e) => {     // a click (not an orbit / pan drag) on a linked part follows its link; after any drag, resume hover!
      this.buttons = e.buttons || 0;
      const d = this.down; this.down = null;
      if (d && d.cur && d.cur.link && e.button === 0 && Math.hypot(e.clientX - d.x, e.clientY - d.y) <= 4) {
        d.cur.link.go();
        return;
      }
      if (this.inside && !this.buttons && !window.__rlInteracting) this.schedule();
    };
    dom.addEventListener('pointerup', onUp);
    window.addEventListener('pointerup', () => { this.buttons = 0; if (this.inside && !window.__rlInteracting) this.schedule(); });
    window.addEventListener('rl-interact-end', () => { if (this.inside && !this.buttons && !window.__rlInteracting) this.schedule(); });
  }

  hide() { this.tip.style.display = 'none'; this.light(null); this.current = null; this.dom.style.cursor = ''; }

  // light up one holder's meshes (null = none); restores each mesh unless something else swapped its material since
  light(holder) {
    if (holder === this.lit) return;
    if (this.lit) this.lit.traverse((o) => { if (o.isMesh && o.material && o.material.userData.hlOf) o.material = o.material.userData.hlOf; });
    this.lit = holder;
    if (holder) holder.traverse((o) => { if (o.isMesh && o.material && !o.material.userData.hlOf) o.material = highlightOf(o.material); });
    window.dispatchEvent(new Event('rl-hover-dirty'));
  }

  schedule() {
    if (this.pending) return;
    this.pending = true;
    const wait = Math.max(0, 70 - (performance.now() - this.last));
    setTimeout(() => { this.pending = false; this.last = performance.now(); if (this.inside && !this.buttons && !window.__rlInteracting) this.pick(); }, wait);
  }

  static visibleChain(o) { for (let p = o; p; p = p.parent) if (!p.visible) return false; return true; }
  static solid(o) {
    const m = Array.isArray(o.material) ? o.material[0] : o.material;
    return !(m && m.transparent && (m.opacity ?? 1) < 0.5);
  }

  pick() {
    this.ray.setFromCamera(this.mouse, this.camera);
    const hits = this.ray.intersectObject(this.scene, true);
    let ghost = null;                             // first see-through part with a name: used if nothing solid is hit
    for (const h of hits) {
      if (!h.object.isMesh || !HoverLabel.visibleChain(h.object)) continue;
      const solid = HoverLabel.solid(h.object);
      if (!solid && ghost) continue;
      let link = null;                            // the innermost part with a link (e.g. one deadbolt piece)
      for (let p = h.object; p; p = p.parent) {
        const key = p.userData && p.userData.partKey;
        if (key && !link && this.link) link = this.link(key);
        const info = key && this.lookup(key);
        if (!info) continue;
        if (!solid) { ghost = { key, link, info, p }; break; }
        this.current = { key, link }; this.show(info, key, link); this.light(p); return;
      }
    }
    if (ghost) { this.current = { key: ghost.key, link: ghost.link }; this.show(ghost.info, ghost.key, ghost.link); this.light(ghost.p); return; }
    this.hide();
  }

  show(info, key, link) {
    this.tip.innerHTML = `<b>${info.name}</b>${info.path ? `<div class="hl-path">${info.path}</div>` : ''}<div class="hl-key">${key.split('|').pop()}</div>` +
      (link ? `<div class="hl-link">click: ${link.text}</div>` : '');
    this.dom.style.cursor = link ? 'pointer' : '';
    this.tip.style.display = 'block';
    const w = this.tip.offsetWidth, h = this.tip.offsetHeight;
    this.tip.style.left = Math.min(window.innerWidth - w - 6, this.cx + 16) + 'px';
    this.tip.style.top = Math.min(window.innerHeight - h - 6, this.cy + 18) + 'px';
  }
}
