// PartTree - reusable assembly tree for the RackLift5 THREE.js viewers.
//
// Shows a collapsible list of groups and parts with Solid / Ghost / Hide / Isolate on every row. A group's state
// applies to everything under it; a child can then override it. Served by the dashboard at /web/part_tree.js.
//
//   import { PartTree } from '/racklift/web/part_tree.js';
//   const tree = new PartTree(document.getElementById('part-tree'), resolve);
//   tree.build(SPEC);
//
// SPEC is plain data:
//   { label: 'Robot', color: '#2e8ee6', open: true, state: 'solid',
//     parts: ['column_bar', ...],            // part keys, turned into THREE objects by resolve(key)
//     children: [ { label: 'H1 upper leg', parts: [...], children: [...] }, ... ] }
//   resolve(key) -> array of THREE.Object3D holders (usually a group whose mesh loads later; call
//   PartTree.refresh(holder) once the mesh is in, so a ghosted / hidden state also applies to it).
//
// Ghost swaps each mesh's material for a see-through copy (cached per material) and keeps the original in
// mesh.userData.ptMat0. Hide sets holder.visible = false, so only register holders that nothing else toggles.

const STATES = ['solid', 'ghost', 'hide'];
const GHOST_OPACITY = 0.18;
const ghostCache = new Map();

function ghostOf(mat) {
  let g = ghostCache.get(mat.uuid);
  if (!g) {
    g = mat.clone();
    g.transparent = true;
    g.opacity = Math.min(GHOST_OPACITY, mat.opacity ?? 1);
    g.depthWrite = false;
    ghostCache.set(mat.uuid, g);
  }
  return g;
}

function applyState(holder, state) {
  holder.visible = state !== 'hide';
  holder.traverse((o) => {
    if (!o.isMesh) return;
    if (!o.userData.ptMat0) o.userData.ptMat0 = (o.material && o.material.userData && o.material.userData.hlOf) || o.material;
    o.material = state === 'ghost' ? ghostOf(o.userData.ptMat0) : o.userData.ptMat0;
  });
}

const CSS = `
.pt-node { margin-left: 10px; }
.pt-root > .pt-node { margin-left: 0; }
.pt-row { display: grid; grid-template-columns: 14px minmax(0,1fr) 22px 22px 22px 22px; gap: 3px; align-items: center;
          padding: 2px 0; border-radius: 4px; }
.pt-row:hover { background: rgba(255,255,255,0.05); }
.pt-caret { cursor: pointer; color: #94a3b8; font-size: 10px; text-align: center; user-select: none; }
.pt-label { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; cursor: pointer; }
.pt-dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 5px; vertical-align: middle; }
.pt-count { color: #64748b; font-size: 10px; margin-left: 4px; }
.pt-btn { padding: 2px 0; font-size: 10px; border-radius: 4px; border: 1px solid rgba(255,255,255,0.14);
          background: rgba(255,255,255,0.04); color: #cbd5e1; cursor: pointer; }
.pt-btn.on { background: #2563eb; border-color: #3b82f6; color: #fff; }
.pt-kids.closed { display: none; }
.pt-tools { display: flex; gap: 4px; margin-bottom: 6px; }
.pt-tools input { flex: 1; min-width: 0; padding: 4px 6px; border-radius: 5px; border: 1px solid rgba(255,255,255,0.14);
                  background: rgba(0,0,0,0.25); color: #e2e8f0; font-size: 11px; }
.pt-legend { color: #64748b; font-size: 10px; margin-bottom: 4px; }
`;

export class PartTree {
  constructor(container, resolve) {
    this.el = container;
    this.resolve = resolve;
    this.root = null;
    if (!document.getElementById('pt-css')) {
      const s = document.createElement('style'); s.id = 'pt-css'; s.textContent = CSS; document.head.appendChild(s);
    }
  }

  static refresh(holder) {               // call after an async mesh lands in a registered holder
    if (holder.userData.ptState) applyState(holder, holder.userData.ptState);
    window.dispatchEvent(new Event('rl-hover-dirty'));
  }

  build(spec) {
    const mk = (s, parent) => {
      const n = { label: s.label, color: s.color, state: s.state ?? null, parent, open: !!s.open, holders: [], kids: [] };
      for (const key of s.parts ?? []) n.holders.push(...(this.resolve(key) ?? []));
      n.kids = (s.children ?? []).map((c) => mk(c, n));
      return n;
    };
    this.root = mk({ state: 'solid', ...spec }, null);
    this.el.innerHTML = '';
    const tools = document.createElement('div'); tools.className = 'pt-tools';
    const search = document.createElement('input'); search.placeholder = 'Find a part (e.g. P01, deadbolt, tines)';
    search.oninput = () => this.filter(search.value.trim().toLowerCase());
    const all = document.createElement('button'); all.className = 'pt-btn'; all.style.padding = '2px 8px';
    all.textContent = 'Show all'; all.onclick = () => this.set(this.root, 'solid');
    tools.append(search, all);
    const legend = document.createElement('div'); legend.className = 'pt-legend';
    legend.textContent = 'S solid · G ghost · H hide · ◎ isolate (hide everything else)';
    const tree = document.createElement('div'); tree.className = 'pt-root';
    tree.appendChild(this.renderNode(this.root));
    this.el.append(tools, legend, tree);
    this.applyAll();
  }

  count(n) { return n.holders.length + n.kids.reduce((a, k) => a + this.count(k), 0); }
  effective(n) { for (let x = n; x; x = x.parent) if (x.state) return x.state; return 'solid'; }

  // set a node's state; its descendants drop their own overrides and follow it
  set(n, state) {
    const clear = (x) => { x.kids.forEach((k) => { k.state = null; clear(k); }); };
    n.state = state; clear(n);
    this.applyAll();
  }

  isolate(n) {
    this.set(this.root, 'hide');
    n.state = 'solid';
    for (let x = n.parent; x; x = x.parent) x.open = true;
    this.applyAll();
  }

  applyAll() {
    const walk = (n) => {
      const st = this.effective(n);
      n.holders.forEach((h) => { h.userData.ptState = st; applyState(h, st); });
      if (n.btns) STATES.forEach((s) => n.btns[s].classList.toggle('on', s === st));
      if (n.kidsEl) n.kidsEl.classList.toggle('closed', !n.open);
      if (n.caretEl && n.kids.length) n.caretEl.textContent = n.open ? '▾' : '▸';
      n.kids.forEach(walk);
    };
    walk(this.root);
  }

  renderNode(n) {
    const box = document.createElement('div'); box.className = 'pt-node';
    const row = document.createElement('div'); row.className = 'pt-row';
    const caret = document.createElement('span'); caret.className = 'pt-caret';
    caret.onclick = () => { n.open = !n.open; this.applyAll(); };
    const label = document.createElement('span'); label.className = 'pt-label'; label.title = n.label;
    label.innerHTML = (n.color ? `<span class="pt-dot" style="background:${n.color}"></span>` : '') + n.label +
      `<span class="pt-count">${this.count(n)}</span>`;
    label.onclick = caret.onclick;
    row.append(caret, label);
    n.btns = {};
    for (const [s, txt, tip] of [['solid', 'S', 'Solid'], ['ghost', 'G', 'Ghost (see-through)'], ['hide', 'H', 'Hide']]) {
      const b = document.createElement('button'); b.className = 'pt-btn'; b.textContent = txt; b.title = tip;
      b.onclick = () => this.set(n, s); n.btns[s] = b; row.appendChild(b);
    }
    const iso = document.createElement('button'); iso.className = 'pt-btn'; iso.textContent = '◎'; iso.title = 'Isolate';
    iso.onclick = () => this.isolate(n); row.appendChild(iso);
    box.appendChild(row);
    n.caretEl = caret; n.rowEl = row; n.box = box;
    if (n.kids.length) {
      const kids = document.createElement('div'); kids.className = 'pt-kids';
      n.kids.forEach((k) => kids.appendChild(this.renderNode(k)));
      box.appendChild(kids); n.kidsEl = kids;
    }
    return box;
  }

  filter(q) {             // show only rows whose label (or a descendant's) matches; open the path to them
    const walk = (n, forced = false) => {
      const self = forced || !q || n.label.toLowerCase().includes(q);
      const kid = n.kids.map((k) => walk(k, self && !!q)).some(Boolean);   // a matching group shows its whole subtree
      n.box.style.display = self || kid ? '' : 'none';
      if (q && kid) n.open = true;
      return self || kid;
    };
    walk(this.root);
    this.applyAll();
  }
}
