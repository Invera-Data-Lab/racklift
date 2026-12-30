
export function attachPerfOptimizer({
  renderer,
  camera,
  controls,
  domElement = renderer.domElement,
  highDpr = Math.min(window.devicePixelRatio || 1, 1.75),
  lowDpr = 1.0,
  settleMs = 180,
  lod = null, // optional: { getMicroObjects: () => Object3D[], midDist: 550, farDist: 900 }
  onNeedRender = null,
}) {
  let interacting = false;
  let dragging = false;
  let dprTimer = null;
  let wheelTimer = null;
  let currentDpr = highDpr;
  let dirty = true;
  let lastDist = -1;

  renderer.setPixelRatio(highDpr);

  function setDpr(v) {
    if (Math.abs(v - currentDpr) < 0.01) return;
    currentDpr = v;
    renderer.setPixelRatio(v);
  }

  function applyLod(dist, isInteracting) {
    if (!lod || !lod.getMicroObjects) return;
    const midDist = lod.midDist ?? 550;
    const farDist = lod.farDist ?? 900;
    const hideMicro = dist >= farDist || (isInteracting && dist >= midDist);
    for (const obj of lod.getMicroObjects()) {
      if (!obj) continue;
      if (hideMicro) {
        if (obj.visible && !obj.userData._lodHidden) {
          obj.visible = false;
          obj.userData._lodHidden = true;
        }
      } else if (obj.userData._lodHidden) {
        obj.visible = true;
        obj.userData._lodHidden = false;
      }
    }
  }

  function restoreQuality() {
    if (dragging || interacting) return;
    setDpr(highDpr);
    const dist = camera.position.distanceTo(controls.target);
    applyLod(dist, false);
    dirty = true;
    if (onNeedRender) onNeedRender();
  }

  function beginDrag() {
    dragging = true;
    interacting = true;
    window.__rlInteracting = true;
    dirty = true;
    clearTimeout(dprTimer);
    setDpr(lowDpr);
    applyLod(camera.position.distanceTo(controls.target), true);
    if (onNeedRender) onNeedRender();
  }

  function endDrag() {
    if (!dragging && !interacting) return;
    dragging = false;
    interacting = false;
    window.__rlInteracting = false;     // re-enable hover tooltips immediately on mouse release!
    dirty = true;
    if (onNeedRender) onNeedRender();
    window.dispatchEvent(new Event('rl-interact-end'));
    clearTimeout(dprTimer);
    dprTimer = setTimeout(restoreQuality, settleMs);
  }

  function beginWheel() {
    interacting = true;
    window.__rlInteracting = true;
    dirty = true;
    clearTimeout(dprTimer);
    setDpr(lowDpr);
    applyLod(camera.position.distanceTo(controls.target), true);
    if (onNeedRender) onNeedRender();
    clearTimeout(wheelTimer);
    wheelTimer = setTimeout(() => {
      if (dragging) return;
      interacting = false;
      window.__rlInteracting = false;
      window.dispatchEvent(new Event('rl-interact-end'));
      clearTimeout(dprTimer);
      dprTimer = setTimeout(restoreQuality, settleMs);
    }, 110);
  }

  controls.addEventListener('start', beginDrag);
  controls.addEventListener('end', endDrag);
  window.addEventListener('pointerup', endDrag);
  window.addEventListener('blur', endDrag);
  controls.addEventListener('change', () => {
    dirty = true;
    const dist = camera.position.distanceTo(controls.target);
    if (Math.abs(dist - lastDist) > 8) {
      lastDist = dist;
      applyLod(dist, interacting);
    }
    if (onNeedRender) onNeedRender();
  });
  domElement.addEventListener('wheel', beginWheel, { passive: true });

  return {
    markDirty() { dirty = true; if (onNeedRender) onNeedRender(); },
    consumeDirty() { const d = dirty; dirty = false; return d; },
    isInteracting() { return interacting; },
    refreshLod() {
      const dist = camera.position.distanceTo(controls.target);
      applyLod(dist, interacting);
    },
  };
}
