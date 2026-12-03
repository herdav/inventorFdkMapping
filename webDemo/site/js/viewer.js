/* Die 3D-Ansicht (ifcSimulation/gui/viewer.py) mit three.js: Kamera auf einer
   Kreisbahn um ein Ziel (Z oben), dasselbe Licht wie der Shader der App,
   Bodenraster, ViewCube oben rechts und Achsenkreuz unten links. */
"use strict";

const FOV = 45;
const LIGHT = new THREE.Vector3(0.35, -0.5, 1.0).normalize();
const CENTRE = 0.6;
const EYE = 6.0;
const AXES = [["x", [1, 0, 0], "#d0584f"], ["y", [0, 1, 0], "#3f9a4a"], ["z", [0, 0, 1], "#3d7fd6"]];
// Die Flächen der BoxGeometry nach rotateX(90°): +x, -x, +z, -z, -y, +y
const CUBE_FACES = ["Rechts", "Links", "Oben", "Unten", "Vorne", "Hinten"];

function basis(yaw, pitch) {
  const sy = Math.sin(yaw), cy = Math.cos(yaw), sp = Math.sin(pitch), cp = Math.cos(pitch);
  const back = new THREE.Vector3(cp * cy, cp * sy, sp);
  const right = new THREE.Vector3(-sy, cy, 0);
  const up = new THREE.Vector3().crossVectors(back, right).normalize();
  return { right, up, back };
}

function material() {
  return new THREE.ShaderMaterial({
    uniforms: { colour: { value: new THREE.Color(0x8c8f93) }, opacity: { value: 1 },
      emissive: { value: new THREE.Color(0, 0, 0) }, lightDir: { value: LIGHT } },
    vertexShader: `varying vec3 vNormal;
      void main() { vNormal = normal; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
    fragmentShader: `uniform vec3 colour; uniform float opacity; uniform vec3 emissive; uniform vec3 lightDir;
      varying vec3 vNormal;
      void main() {
        float diffuse = abs(dot(normalize(vNormal), lightDir));
        float light = 0.42 + 0.58 * diffuse;
        gl_FragColor = vec4(colour * light + emissive, opacity);
      }`,
    side: THREE.DoubleSide,
  });
}

function decodeMesh(b64) {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  const positions = new Float32Array(bytes.buffer);
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  g.computeVertexNormals();
  g.computeBoundingBox();
  return g;
}

/** Die Ansicht.  geometry: gid -> base64; names: gid -> Bezeichnung; onpick(gid). */
function viewer3d(geometry, names, onpick) {
  const host = h("div.viewer", { tabindex: "0" });
  const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(window.devicePixelRatio || 1);
  host.appendChild(renderer.domElement);
  const scene = new THREE.Scene();
  const meshes = {};
  const box = new THREE.Box3();
  for (const [gid, b64] of Object.entries(geometry)) {
    const g = decodeMesh(b64);
    if (!g.attributes.position.count) continue;
    const m = new THREE.Mesh(g, material());
    m.userData.gid = gid;
    meshes[gid] = m;
    scene.add(m);
    box.union(g.boundingBox);
  }
  const centre = box.getCenter(new THREE.Vector3());
  const radius = Math.max(box.getSize(new THREE.Vector3()).length() / 2, 1);
  const cam = { yaw: -55 * Math.PI / 180, pitch: 28 * Math.PI / 180, distance: radius * 2.5,
    target: centre.clone(), ortho: false };
  let highlight = null, colours = {}, grid = null;
  const persp = new THREE.PerspectiveCamera(FOV, 1, 0.01, 1000);
  const orthoCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.01, 1000);

  // Hauptrichtung des Grundrisses für die waagrechte Draufsicht
  const alignedYaw = (() => {
    const pts = [];
    for (const m of Object.values(meshes)) {
      const p = m.geometry.attributes.position.array;
      for (let i = 0; i < p.length; i += 9) pts.push([p[i], p[i + 1]]);
    }
    if (pts.length < 3) return -Math.PI / 2;
    let best = null;
    for (let a = 0; a < 180; a += 0.5) {
      const t = a * Math.PI / 180, u = [Math.cos(t), Math.sin(t)], v = [-u[1], u[0]];
      let a0 = Infinity, a1 = -Infinity, b0 = Infinity, b1 = -Infinity;
      for (const [x, y] of pts) {
        const s = x * u[0] + y * u[1], r = x * v[0] + y * v[1];
        a0 = Math.min(a0, s); a1 = Math.max(a1, s); b0 = Math.min(b0, r); b1 = Math.max(b1, r);
      }
      const area = (a1 - a0) * (b1 - b0);
      if (!best || area < best[0] - 1e-9) best = [area, (a1 - a0) >= (b1 - b0) ? u : v, Math.max(a1 - a0, b1 - b0) / Math.max(Math.min(a1 - a0, b1 - b0), 1e-12)];
    }
    let main = best[2] < 1.44 ? [1, 0] : best[1];
    if (main[0] < -1e-9 || (Math.abs(main[0]) <= 1e-9 && main[1] < 0)) main = [-main[0], -main[1]];
    return Math.atan2(-main[0], main[1]);
  })();

  function rebuildGrid() {
    if (grid) { scene.remove(grid); grid.geometry.dispose(); }
    const extent = radius * 1.6;
    let spacing = 1;
    for (const c of [1, 2, 5, 10, 20, 50]) { spacing = c; if (extent / c <= 24) break; }
    const z = box.min.z - 0.01, cx = cam.target.x, cy = cam.target.y;
    const x0 = Math.floor((cx - extent) / spacing) * spacing, x1 = Math.ceil((cx + extent) / spacing) * spacing;
    const y0 = Math.floor((cy - extent) / spacing) * spacing, y1 = Math.ceil((cy + extent) / spacing) * spacing;
    const v = [];
    for (let x = x0; x <= x1 + 1e-6; x += spacing) v.push(x, y0, z, x, y1, z);
    for (let y = y0; y <= y1 + 1e-6; y += spacing) v.push(x0, y, z, x1, y, z);
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(v, 3));
    grid = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: colour("border"), transparent: true, opacity: 0.6 }));
    grid.renderOrder = -1;
    scene.add(grid);
  }

  function camera() {
    const { up, back } = basis(cam.yaw, cam.pitch);
    const c = cam.ortho ? orthoCam : persp;
    const W = host.clientWidth || 1, H = host.clientHeight || 1;
    c.position.copy(cam.target).addScaledVector(back, cam.distance);
    c.up.copy(up);
    c.lookAt(cam.target);
    const far = cam.distance + radius * 6;
    if (cam.ortho) {
      const hh = cam.distance * Math.tan(FOV * Math.PI / 360);
      Object.assign(orthoCam, { left: -hh * W / H, right: hh * W / H, top: hh, bottom: -hh, near: -far, far });
    } else {
      Object.assign(persp, { aspect: W / H, near: Math.max(cam.distance * 0.01, 1e-3), far });
    }
    c.updateProjectionMatrix();
    return c;
  }

  let frameQueued = false;
  function draw() {
    if (frameQueued) return;
    frameQueued = true;
    requestAnimationFrame(() => {
      frameQueued = false;
      const W = host.clientWidth, H = host.clientHeight;
      if (!W || !H) return;
      renderer.setSize(W, H, false);
      renderer.domElement.style.width = W + "px";
      renderer.domElement.style.height = H + "px";
      scene.background = new THREE.Color(colour("canvas"));
      const accent = new THREE.Color(colour("accent"));
      for (const [gid, m] of Object.entries(meshes)) {
        const [hex, alpha] = colours[gid] || ["#8c8f93", 1];
        const u = m.material.uniforms;
        u.colour.value.set(hex);
        const lit = gid === highlight;
        u.opacity.value = lit ? 1 : alpha;
        u.emissive.value.copy(lit ? accent.clone().multiplyScalar(0.45) : new THREE.Color(0, 0, 0));
        const translucent = !lit && alpha < 0.999;
        m.material.transparent = translucent;
        m.material.depthWrite = !translucent;
        m.renderOrder = translucent ? 1 : 0;
      }
      renderer.render(scene, camera());
      drawCube();
      drawTriad();
    });
  }

  function frameAll() {
    const t = Math.tan(FOV * Math.PI / 360) * 0.9;
    const W = host.clientWidth || 1, H = host.clientHeight || 1;
    const { right, up } = basis(cam.yaw, cam.pitch);
    // Ausdehnung des Quaders quer zur Blickrichtung
    const corners = [];
    for (const x of [box.min.x, box.max.x]) for (const y of [box.min.y, box.max.y]) for (const z of [box.min.z, box.max.z]) corners.push(new THREE.Vector3(x, y, z));
    const xs = corners.map(c => c.clone().sub(centre).dot(right)), ys = corners.map(c => c.clone().sub(centre).dot(up));
    const half = Math.max((Math.max(...ys) - Math.min(...ys)) / 2, (Math.max(...xs) - Math.min(...xs)) / 2 / (W / H));
    cam.target.copy(centre);
    cam.distance = Math.max(half / t + radius * (cam.ortho ? 0 : 0.6), radius * 0.2);
    rebuildGrid();
    draw();
  }

  function frameElement(gid) {
    const m = meshes[gid];
    if (!m) return;
    const b = m.geometry.boundingBox;
    cam.target.copy(b.getCenter(new THREE.Vector3()));
    cam.distance = Math.max(b.getSize(new THREE.Vector3()).length() * 2.2, radius * 0.1);
    draw();
  }

  // Drehen zu einer Ansicht in TURN_MS
  let turn = null;
  function animateTo(yaw, pitch) {
    const y0 = cam.yaw, p0 = cam.pitch;
    let dy = ((yaw - y0 + Math.PI) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) - Math.PI;
    const start = performance.now();
    cancelAnimationFrame(turn);
    const step = now => {
      const t = Math.min(1, (now - start) / 250), e = t * (2 - t);
      cam.yaw = y0 + dy * e; cam.pitch = p0 + (pitch - p0) * e;
      draw();
      if (t < 1) turn = requestAnimationFrame(step);
    };
    turn = requestAnimationFrame(step);
  }

  function lookFrom(region) {
    const [x, y, z] = region;
    const horizontal = Math.hypot(x, y);
    const pitch = Math.atan2(z, horizontal);
    if (horizontal < 1e-9) {
      // Drauf- oder Untersicht: erst mit Vorne unten, ein zweiter Klick legt die Anlage waagrecht
      const atTop = Math.abs(cam.pitch - pitch) < 0.01;
      const yaw = atTop && Math.abs(cam.yaw - (-Math.PI / 2)) < 0.01 ? alignedYaw : -Math.PI / 2;
      return animateTo(yaw, pitch);
    }
    animateTo(Math.atan2(y, x), pitch);
  }

  // ── ViewCube ───────────────────────────────────────────────────────────────
  const cubeCanvas = h("canvas.cube", { width: 130 * 2, height: 130 * 2 });
  host.appendChild(cubeCanvas);
  const cubeRenderer = new THREE.WebGLRenderer({ canvas: cubeCanvas, antialias: true, alpha: true });
  const cubeScene = new THREE.Scene();
  const faceTextures = {};
  function faceTexture(name, lit) {
    const c = document.createElement("canvas");
    c.width = c.height = 128;
    const g = c.getContext("2d");
    g.fillStyle = lit ? colour("accent") : colour("raised");
    g.fillRect(0, 0, 128, 128);
    g.strokeStyle = colour("border"); g.lineWidth = 4; g.strokeRect(2, 2, 124, 124);
    g.fillStyle = lit ? colour("on_accent") : colour("text");
    g.font = "26px Segoe UI, sans-serif"; g.textAlign = "center"; g.textBaseline = "middle";
    g.fillText(name, 64, 64);
    const tex = new THREE.CanvasTexture(c);
    tex.anisotropy = 4;
    return tex;
  }
  // three.js baut den Würfel mit Y oben; gedreht steht die Schrift aufrecht, Oben mit Vorne unten
  const cubeMats = CUBE_FACES.map(() => new THREE.MeshBasicMaterial({ transparent: true, opacity: 0.92 }));
  const cubeGeometry = new THREE.BoxGeometry(2, 2, 2);
  cubeGeometry.rotateX(Math.PI / 2);
  const cube = new THREE.Mesh(cubeGeometry, cubeMats);
  cubeScene.add(cube);
  let cubeLit = null;
  function paintCubeFaces() {
    CUBE_FACES.forEach((name, i) => {
      const key = name + (cubeLit === name);
      if (!faceTextures[key]) faceTextures[key] = faceTexture(name, cubeLit === name);
      cubeMats[i].map = faceTextures[key];
      cubeMats[i].needsUpdate = true;
    });
  }
  const cubeCamPersp = new THREE.PerspectiveCamera(2 * Math.atan(1.75 / EYE) * 180 / Math.PI, 1, 0.1, 100);
  const cubeCamOrtho = new THREE.OrthographicCamera(-1.75, 1.75, 1.75, -1.75, 0.1, 100);
  function cubeCamera() {
    const { up, back } = basis(cam.yaw, cam.pitch);
    const c = cam.ortho ? cubeCamOrtho : cubeCamPersp;
    c.position.copy(back).multiplyScalar(EYE);
    c.up.copy(up);
    c.lookAt(0, 0, 0);
    c.updateProjectionMatrix();
    return c;
  }
  function drawCube() {
    paintCubeFaces();
    cubeRenderer.setSize(130, 130, false);
    cubeRenderer.setPixelRatio(2);
    cubeRenderer.render(cubeScene, cubeCamera());
  }
  const ray = new THREE.Raycaster();
  function cubeHit(e) {
    const r = cubeCanvas.getBoundingClientRect();
    const p = new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(p, cubeCamera());
    const hit = ray.intersectObject(cube)[0];
    if (!hit) return null;
    const q = hit.point;
    const region = [q.x, q.y, q.z].map(v => (Math.abs(v) > CENTRE ? Math.sign(v) : 0));
    return { region, face: CUBE_FACES[hit.face.materialIndex] };
  }
  cubeCanvas.addEventListener("mousemove", e => {
    const hit = cubeHit(e);
    const lit = hit ? hit.face : null;
    if (lit !== cubeLit) { cubeLit = lit; drawCube(); }
  });
  cubeCanvas.addEventListener("mouseleave", () => { cubeLit = null; drawCube(); });
  cubeCanvas.addEventListener("mousedown", e => e.stopPropagation());
  cubeCanvas.addEventListener("click", e => { const hit = cubeHit(e); if (hit) lookFrom(hit.region); });
  cubeCanvas.addEventListener("contextmenu", e => { e.preventDefault(); projectionMenu(e); });

  function projectionMenu(e) {
    host.querySelectorAll(".menu-list").forEach(m => m.remove());
    const r = host.getBoundingClientRect();
    const list = h("div.menu-list", { style: { left: (e.clientX - r.left - 160) + "px", top: (e.clientY - r.top) + "px", minWidth: "170px" } },
      [["Perspektivisch", false], ["Orthogonal", true]].map(([text, ortho]) =>
        h("div.menu-item", { onclick: () => { list.remove(); setProjection(ortho); } },
          h("span", (cam.ortho === ortho ? "✓ " : "   ") + text), ortho ? h("span.key", "P") : null)));
    host.appendChild(list);
    setTimeout(() => document.addEventListener("mousedown", function off(ev) {
      if (!list.contains(ev.target)) { list.remove(); document.removeEventListener("mousedown", off); }
    }), 0);
  }
  function setProjection(ortho) { cam.ortho = ortho; draw(); }

  // ── Achsenkreuz ─────────────────────────────────────────────────────────────
  const triad = h("canvas.triad", { width: 180, height: 180 });
  host.appendChild(triad);
  const lastSide = {};
  function drawTriad() {
    const g = triad.getContext("2d");
    g.setTransform(2, 0, 0, 2, 0, 0);
    g.clearRect(0, 0, 90, 90);
    const { right, up } = basis(cam.yaw, cam.pitch);
    const o = [30, 60], L = 26;
    for (const [name, axis, col] of AXES) {
      const a = new THREE.Vector3(...axis);
      const dx = a.dot(right) * L, dy = -a.dot(up) * L;
      const len = Math.hypot(dx, dy);
      g.strokeStyle = col; g.fillStyle = col; g.lineWidth = 1.6;
      g.beginPath(); g.moveTo(...o); g.lineTo(o[0] + dx, o[1] + dy); g.stroke();
      if (len > 3) {
        const ux = dx / len, uy = dy / len, tip = [o[0] + dx, o[1] + dy];
        g.beginPath(); g.moveTo(...tip);
        g.lineTo(tip[0] - ux * 6 - uy * 3, tip[1] - uy * 6 + ux * 3);
        g.lineTo(tip[0] - ux * 6 + uy * 3, tip[1] - uy * 6 - ux * 3);
        g.closePath(); g.fill();
        lastSide[name] = [ux, uy];
      }
      // Zeigt eine Achse zum Auge, bleibt ihr Name auf der Seite, von der die Ansicht kam
      const [sx, sy] = len > 3 ? [dx / len, dy / len] : (lastSide[name] || [0.7, -0.7]);
      g.font = "11px Segoe UI, sans-serif"; g.textAlign = "center"; g.textBaseline = "middle";
      g.fillText(name, o[0] + dx + sx * 9, o[1] + dy + sy * 9);
    }
  }

  // ── Maus ───────────────────────────────────────────────────────────────────
  let press = null, last = null, buttonDown = -1, dragged = false;
  const canvasEl = renderer.domElement;
  canvasEl.addEventListener("contextmenu", e => e.preventDefault());
  canvasEl.addEventListener("mousedown", e => {
    host.focus();
    press = last = [e.clientX, e.clientY]; buttonDown = e.button; dragged = false;
    hideHover();
  });
  window.addEventListener("mousemove", e => {
    if (!press) return;
    const dx = e.clientX - last[0], dy = e.clientY - last[1];
    last = [e.clientX, e.clientY];
    if (Math.abs(e.clientX - press[0]) + Math.abs(e.clientY - press[1]) > 4) dragged = true;
    if (!dragged) return;
    if (buttonDown === 0) {
      cancelAnimationFrame(turn);
      cam.yaw -= dx * 0.008;
      cam.pitch = Math.max(-Math.PI / 2, Math.min(Math.PI / 2, cam.pitch + dy * 0.008));
    } else {
      const { right, up } = basis(cam.yaw, cam.pitch);
      const s = cam.distance * 0.0016;
      cam.target.addScaledVector(right, -dx * s).addScaledVector(up, dy * s);
    }
    draw();
  });
  window.addEventListener("mouseup", e => {
    if (!press) return;
    if (e.button === 0 && !dragged) onpick(pick(e) || "");
    press = null; buttonDown = -1;
  });
  canvasEl.addEventListener("dblclick", () => frameAll());
  canvasEl.addEventListener("wheel", e => {
    e.preventDefault();
    const steps = -e.deltaY / 100;
    cam.distance = Math.max(radius * 0.05, cam.distance * Math.pow(0.88, steps));
    draw();
  }, { passive: false });
  host.addEventListener("keydown", e => {
    if (e.key === "Home" || e.key === "f" || e.key === "F") frameAll();
    if (e.key === "p" || e.key === "P") setProjection(!cam.ortho);
  });

  function pick(e) {
    const r = canvasEl.getBoundingClientRect();
    const p = new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(p, camera());
    const hits = ray.intersectObjects(Object.values(meshes));
    // Was undurchsichtig ist, gewinnt gegen Durchscheinendes davor
    const solid = hits.find(hh => !hh.object.material.transparent);
    const hit = solid || hits[0];
    return hit ? hit.object.userData.gid : null;
  }

  // Die Bezeichnung unter dem Mauszeiger nach einer kurzen Pause
  const hover = h("div.tip.hidden", { style: { position: "absolute" } });
  host.appendChild(hover);
  let hoverTimer = null;
  function hideHover() { clearTimeout(hoverTimer); hover.classList.add("hidden"); }
  canvasEl.addEventListener("mousemove", e => {
    if (press) return;
    hideHover();
    hoverTimer = setTimeout(() => {
      const gid = pick(e);
      if (!gid) return;
      const r = host.getBoundingClientRect();
      hover.textContent = names[gid] || gid;
      hover.style.left = (e.clientX - r.left + 12) + "px";
      hover.style.top = (e.clientY - r.top + 16) + "px";
      hover.classList.remove("hidden");
    }, 400);
  });
  canvasEl.addEventListener("mouseleave", hideHover);

  const resize = new ResizeObserver(() => draw());
  resize.observe(host);
  const onTheme = () => { rebuildGrid(); for (const k in faceTextures) { faceTextures[k].dispose(); delete faceTextures[k]; } draw(); };
  DEMO.themeListeners.push(onTheme);

  host.paint = c => { colours = c; draw(); };
  host.highlight = gid => { highlight = gid || null; draw(); };
  host.frameAll = frameAll;
  host.frameElement = frameElement;
  host.snapshot = () => { renderer.render(scene, camera()); return renderer.domElement.toDataURL("image/png"); };
  host.dispose = () => {
    resize.disconnect();
    DEMO.themeListeners.splice(DEMO.themeListeners.indexOf(onTheme), 1);
    renderer.dispose(); cubeRenderer.dispose();
  };
  host.started = false;
  host.start = () => { if (!host.started) { host.started = true; frameAll(); } else draw(); };
  return host;
}
