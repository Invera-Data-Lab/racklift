// RigScene - builds RackLift5 robots and 2-bay rack modules from robot_rig.json, for any THREE.js view.
//
// Same data and the same transform chain as the C++ sim's renderer (sim3d/src/sim/renderer.cpp), so a robot posed here
// looks exactly like the sim / robot view: parts, colours, see-through parts, leg swivel, climb pinions, fork stages.
//   const assets = await loadRig('/meshes_build/', { light: true });   // robot_rig.json + every part's GLB (shared)
//   const rack = new RackModule(assets, parentGroup);                  // rails, in-slot racks, mounts, shelf frames,
//   rack.group.position.set(x, y, 0);                                  //   and the 4 crossing turntables with deadbolts
//   rack.setCrossing(bay, deg, locked);
//   const robot = new RobotInstance(assets, rack.group);               // a robot in that rack's frame
//   robot.setPose({ x, z, swivel, fork });                             // mm, mm, deg, mm (rack frame, as the sim)
// Expects: base serves sim/build/ (rig/robot_rig.json, full/ and light/ GLBs from `pixi run light-models` + `pixi run
// rig`). Everything is in the rack frame (mm, z up): put the groups under a parent rotated -90 deg about x for a y-up
// scene. Each part's holder gets userData.partKey = its rig key (for hover labels).
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';

export const LOAD_REST_DZ = -3.6;                     // a load on a shelf sits this far below the shelf's robot z

export async function loadRig(base, { light = true } = {}) {
  const rig = await (await fetch(base + 'rig/robot_rig.json')).json();
  const loader = new GLTFLoader();
  const geoms = new Map(), mats = new Map();
  await Promise.all(rig.parts.map(async (p) => {
    try {
      const gl = await loader.loadAsync(base + (light ? p.mesh_light : p.mesh));
      const parts = [];
      gl.scene.updateMatrixWorld(true);
      gl.scene.traverse((o) => {
        if (!o.isMesh) return;
        const g = o.geometry.clone();
        g.applyMatrix4(o.matrixWorld);
        g.deleteAttribute('uv');
        parts.push(g);
      });
      const g = parts.length > 1 ? mergeGeometries(parts) : parts[0];
      if (g && !g.getAttribute('normal')) g.computeVertexNormals();
      if (g) geoms.set(p.key, g);
    } catch (e) { console.warn('rig_scene: no mesh for', p.key, e); }
    const see = p.opacity < 0.99;
    mats.set(p.key, new THREE.MeshStandardMaterial({ color: p.color, metalness: p.metalness ?? 0, roughness: p.roughness ?? 0.42,
      transparent: see, opacity: p.opacity, depthWrite: !see }));
  }));
  const byGroup = new Map();
  for (const p of rig.parts) { if (!byGroup.has(p.group)) byGroup.set(p.group, []); byGroup.get(p.group).push(p); }
  return { rig, C: rig.constants, geoms, mats, byGroup };
}

function partMesh(assets, p, parent) {
  const h = new THREE.Group();
  h.userData.partKey = p.key;
  const g = assets.geoms.get(p.key);
  if (g) h.add(new THREE.Mesh(g, assets.mats.get(p.key)));
  parent.add(h);
  return h;
}
const podToHub = (C) => new THREE.Matrix4().set(...C.pod_to_hub.flat());
const fixed = (m) => { const g = new THREE.Group(); g.matrixAutoUpdate = false; g.matrix.copy(m); return g; };

// one 2-bay rack unit: world parts + 2 bays x 2 rail levels of crossing turntables (renderer.cpp: crossing groups)
export class RackModule {
  constructor(assets, parent) {
    const { C } = assets;
    this.group = new THREE.Group();
    parent.add(this.group);
    for (const p of assets.byGroup.get('world') || []) partMesh(assets, p, this.group);
    this.crossings = [];                              // [bay] -> { rots: [Group x2], locked: [...], unlocked: [...] }
    const rails = [C.rail_z_lower, C.rail_z_upper], P2H = podToHub(C);
    for (let b = 0; b < C.bays; b++) {
      const x = { rots: [], locked: [], unlocked: [] };
      for (const rz of rails) {
        const outer = fixed(new THREE.Matrix4().makeTranslation(C.bay_pitch * b, 0, rz).multiply(P2H));
        const rot = new THREE.Group();
        outer.add(rot);
        this.group.add(outer);
        for (const p of [...(assets.byGroup.get('crossing.turn') || []), ...(assets.byGroup.get('crossing.deadbolt') || [])]) partMesh(assets, p, rot);
        for (const p of assets.byGroup.get('crossing.locked') || []) x.locked.push(partMesh(assets, p, rot));
        for (const p of assets.byGroup.get('crossing.unlocked') || []) x.unlocked.push(partMesh(assets, p, rot));
        x.rots.push(rot);
      }
      this.crossings.push(x);
      this.setCrossing(b, b === 0 ? 0 : 90, true);    // the rack is set up this way (sim, robot view)
    }
  }
  setCrossing(bay, deg, locked) {
    const x = this.crossings[bay];
    if (!x) return;
    x.rots.forEach((r) => { r.rotation.z = THREE.MathUtils.degToRad(deg); });
    x.locked.forEach((h) => { h.visible = locked; });
    x.unlocked.forEach((h) => { h.visible = !locked; });
  }
}

// one robot (renderer.cpp: robot, fork.*, leg.* groups); its frame is the rack module's
export class RobotInstance {
  constructor(assets, parent) {
    const { C } = assets;
    this.C = C;
    this.group = new THREE.Group();
    parent.add(this.group);
    const G = (n) => assets.byGroup.get(n) || [];
    for (const p of G('robot')) partMesh(assets, p, this.group);
    this.mid = new THREE.Group(); this.tines = new THREE.Group(); this.pinionRoot = new THREE.Group();
    this.group.add(this.mid, this.tines, this.pinionRoot);
    for (const p of G('fork.mid')) partMesh(assets, p, this.mid);
    for (const p of G('fork.tines')) partMesh(assets, p, this.tines);
    this.pinions = G('fork.pinion').map((p) => {
      const [px, py] = p.pivot_mm || [0, 0];
      const pivot = new THREE.Group(); pivot.position.set(px, py, 0);
      const h = partMesh(assets, p, pivot); h.position.set(-px, -py, 0);
      this.pinionRoot.add(pivot);
      return { pivot, sign: p.key.includes('left') ? -1 : 1 };
    });
    const rails = [C.rail_z_lower, C.rail_z_upper], P2H = podToHub(C);
    this.legs = [0, 1].map((leg) => {                 // 0 = H2 lower (mirrored), 1 = H1 upper
      const mirrored = leg === 0 && C.lower_leg_mirrored;
      const m = new THREE.Matrix4().makeTranslation(0, 0, rails[leg]);
      if (mirrored) m.multiply(new THREE.Matrix4().makeRotationY(Math.PI));
      const hub = fixed(m.multiply(P2H));
      const carriage = new THREE.Group(), servo = new THREE.Group(), climb = new THREE.Group();
      servo.position.set(...C.servo_pivot_mm);
      climb.position.set(...C.climb_pivot_mm);
      hub.add(carriage, servo); carriage.add(climb);
      this.group.add(hub);
      for (const p of G('leg.fixed')) partMesh(assets, p, hub);
      for (const p of G('leg.servo')) partMesh(assets, p, servo);
      for (const p of G('leg.carriage')) {
        const h = partMesh(assets, p, carriage);
        if (p.key === 'cp_pod_cam' && mirrored) h.rotation.z = Math.PI;
      }
      for (const p of G('leg.climb')) partMesh(assets, p, climb);
      return { carriage, servo, climb, upper: leg === 1 };
    });
    this.pose = { x: 0, z: 0, swivel: 0, fork: 0 };
    this.setPose(this.pose);
  }
  setPose({ x = this.pose.x, z = this.pose.z, swivel = this.pose.swivel, fork = this.pose.fork }) {
    const C = this.C;
    this.pose = { x, z, swivel, fork };
    this.group.position.set(x, 0, z);
    const sw = THREE.MathUtils.degToRad(swivel), climb = (z + x) / C.climb_pinion_r;
    for (const l of this.legs) {
      l.carriage.rotation.z = sw;
      l.servo.rotation.z = -C.swivel_gear_ratio * sw;
      l.climb.rotation.y = l.upper ? -climb : climb;
    }
    const midY = C.fork_mid_ratio * fork;
    this.mid.position.y = midY;
    this.tines.position.y = fork;
    this.pinionRoot.position.y = midY;
    for (const p of this.pinions) p.pivot.rotation.z = p.sign * midY / C.fork_pinion_r;
  }
}

// a load (skid) mesh, for shelves and carried loads
export function loadMesh(assets, parent) {
  const p = (assets.byGroup.get('load') || [])[0];
  return p ? partMesh(assets, p, parent) : null;
}
