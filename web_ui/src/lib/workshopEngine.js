/**
 * workshopEngine.js — Framework-agnostic Three.js engine for the Hologram Workshop.
 *
 * ┌──────────────────────────── ARCHITECTURE PATTERN ────────────────────────────┐
 * │ The 3D engine is a plain ES class with NO React inside. React (the page)     │
 * │ only: (1) creates it in useEffect, (2) calls its setters when UI state       │
 * │ changes, (3) calls dispose() on unmount.                                     │
 * │                                                                              │
 * │ WHY: React re-renders must never rebuild the WebGL context or scene.         │
 * │ Keeping imperative 3D code outside the render cycle gives stable 60fps and   │
 * │ makes the engine reusable/testable.                                          │
 * └──────────────────────────────────────────────────────────────────────────────┘
 *
 * KEY CONCEPTS
 *  - PART:   a THREE.Group with `userData = { partId, name, home, dir }`.
 *            `home` = assembled position, `dir` = direction/distance it travels
 *            when disassembled (exploded view).
 *  - ROLE:   every mesh is tagged 'primary' | 'accent' | 'glow'. Paint presets
 *            colour primary/accent; 'glow' (cyan emissive) is never repainted.
 *  - STATE:  the engine remembers paint/x-ray/explode, so rebuilding the model
 *            (setModel) re-applies them automatically.
 *  - ANIMATION: values are *damped* toward targets each frame
 *            (`cur += (target - cur) * (1 - exp(-k·dt))`) — frame-rate independent.
 *
 * MEMORY RULE: everything created with `new THREE.*Geometry/Material/Texture`
 * must be disposed. See `_disposeObject()` and `dispose()`.
 */
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { STLLoader } from 'three/addons/loaders/STLLoader.js';

/* ────────────────────────────── Public constants ────────────────────────────── */

/** Paint presets. Colours are hex numbers (0xRRGGBB). */
export const PAINTS = {
  classic: { label: 'Classic Red / Gold', primary: 0xb3121f, accent: 0xf5b301, swatch: '#b3121f' },
  gold: { label: 'Gold Mark', primary: 0xf5b301, accent: 0xb3121f, swatch: '#f5b301' },
  titanium: { label: 'Titanium', primary: 0x9aa7b2, accent: 0x3b4650, swatch: '#9aa7b2' },
};

export const MODELS = {
  suit: { label: 'Suit', camera: [4.6, 2.6, 6.4], target: [0, 1.4, 0] },
  reactor: { label: 'Arc Reactor', camera: [0, 1.6, 5.2], target: [0, 1.4, 0] },
  stl: { label: 'CAD', camera: [3.2, 2.1, 4.4], target: [0, 1.3, 0] },
};

const CYAN = 0x00d9ff;
const EXPLODE_DISTANCE = 1.0; // multiplier on each part's `dir`
const FLOOR_Y = -0.3;

/* ─────────────────────────────── Builder helpers ────────────────────────────── */

/** Create a role-tagged material. All non-glow materials start white; paint colours them. */
function makeMaterial(role) {
  const mat =
    role === 'glow'
      ? new THREE.MeshStandardMaterial({
          color: CYAN,
          emissive: CYAN,
          emissiveIntensity: 2.4,
          roughness: 0.25,
          metalness: 0,
        })
      : new THREE.MeshStandardMaterial({ color: 0xffffff, metalness: 0.85, roughness: 0.32 });
  mat.userData.role = role;
  return mat;
}

/**
 * Build a mesh + a hidden edge outline (shown in X-Ray mode).
 * @param {THREE.BufferGeometry} geo
 * @param {'primary'|'accent'|'glow'} role
 * @param {{pos?:number[], rot?:number[], scale?:number[]}} [o] local transform inside the part
 */
function mesh(geo, role, o = {}) {
  const m = new THREE.Mesh(geo, makeMaterial(role));
  if (o.pos) m.position.set(...o.pos);
  if (o.rot) m.rotation.set(...o.rot);
  if (o.scale) m.scale.set(...o.scale);
  m.userData.role = role;

  const edges = new THREE.LineSegments(
    new THREE.EdgesGeometry(geo, 20),
    new THREE.LineBasicMaterial({ color: CYAN, transparent: true, opacity: 0 }),
  );
  edges.visible = false;
  edges.userData.isEdge = true;
  m.add(edges);
  m.userData.edges = edges;
  return m;
}

/**
 * Wrap meshes in a selectable/explodable Part.
 * @param {string} id        unique id (also used as React key)
 * @param {string} name      human label shown in the UI
 * @param {number[]} home    assembled position [x,y,z]
 * @param {number[]} dir     exploded offset [x,y,z] (metres, before the slider factor)
 * @param {THREE.Object3D[]} children
 */
function part(id, name, home, dir, children) {
  const g = new THREE.Group();
  g.name = id;
  g.position.set(...home);
  g.userData = {
    isPart: true,
    partId: id,
    name,
    home: new THREE.Vector3(...home),
    dir: new THREE.Vector3(...dir),
  };
  children.forEach((c) => g.add(c));
  g.traverse((o) => {
    if (o.isMesh) o.userData.partId = id; // lets the raycaster map mesh → part
  });
  return g;
}

/* ────────────────────────────────── Models ──────────────────────────────────── */

/** Iron-suit built from primitives. ~3.3 units tall, feet at y≈-0.3. */
function buildSuit() {
  const parts = [];
  const PI = Math.PI;

  parts.push(
    part('helmet', 'Helmet', [0, 3.05, 0], [0, 0.9, 0], [
      mesh(new THREE.SphereGeometry(0.34, 24, 18), 'primary', { scale: [1, 1.15, 1] }),
      mesh(new THREE.BoxGeometry(0.42, 0.36, 0.12), 'accent', { pos: [0, -0.04, 0.27] }),
      mesh(new THREE.BoxGeometry(0.12, 0.035, 0.02), 'glow', { pos: [-0.1, 0.02, 0.335] }),
      mesh(new THREE.BoxGeometry(0.12, 0.035, 0.02), 'glow', { pos: [0.1, 0.02, 0.335] }),
    ]),
    part('torso', 'Torso Armor', [0, 2.2, 0], [0, 0.45, -0.2], [
      mesh(new THREE.CylinderGeometry(0.52, 0.4, 1.0, 8), 'primary', { rot: [0, PI / 8, 0] }),
      mesh(new THREE.BoxGeometry(0.7, 0.22, 0.1), 'accent', { pos: [0, 0.3, 0.4] }),
    ]),
    part('reactor', 'Chest Reactor', [0, 2.3, 0.47], [0, 0.1, 1.1], [
      mesh(new THREE.TorusGeometry(0.17, 0.04, 12, 32), 'accent'),
      mesh(new THREE.CircleGeometry(0.13, 32), 'glow', { pos: [0, 0, 0.005] }),
    ]),
    part('abdomen', 'Abdomen', [0, 1.55, 0], [0, 0, -0.2], [
      mesh(new THREE.CylinderGeometry(0.38, 0.34, 0.4, 8), 'primary', { rot: [0, PI / 8, 0] }),
    ]),
    part('pelvis', 'Pelvis', [0, 1.3, 0], [0, -0.4, -0.2], [
      mesh(new THREE.BoxGeometry(0.72, 0.25, 0.42), 'accent'),
    ]),
  );

  // Symmetric limbs: generated for left (-1) and right (+1) so code is not duplicated.
  [
    ['l', -1, 'Left'],
    ['r', 1, 'Right'],
  ].forEach(([k, s, side]) => {
    parts.push(
      part(`shoulder_${k}`, `${side} Shoulder`, [s * 0.7, 2.6, 0], [s * 0.9, 0.5, 0], [
        mesh(new THREE.SphereGeometry(0.24, 20, 14), 'accent'),
      ]),
      part(`arm_${k}`, `${side} Upper Arm`, [s * 0.8, 2.15, 0], [s * 1.2, 0.1, 0], [
        mesh(new THREE.CylinderGeometry(0.14, 0.12, 0.55, 14), 'primary'),
      ]),
      part(`gauntlet_${k}`, `${side} Gauntlet`, [s * 0.82, 1.6, 0.02], [s * 1.4, -0.2, 0.5], [
        mesh(new THREE.CylinderGeometry(0.13, 0.1, 0.55, 14), 'accent'),
        // Repulsor: glow disc on the palm, normal pointing down (rotateX +90°).
        mesh(new THREE.CircleGeometry(0.07, 20), 'glow', { pos: [0, -0.28, 0], rot: [PI / 2, 0, 0] }),
      ]),
      part(`thigh_${k}`, `${side} Thigh`, [s * 0.26, 0.85, 0], [s * 0.7, -0.6, 0], [
        mesh(new THREE.CylinderGeometry(0.2, 0.16, 0.7, 14), 'primary'),
      ]),
      part(`shin_${k}`, `${side} Shin`, [s * 0.26, 0.2, 0], [s * 0.9, -0.9, 0], [
        mesh(new THREE.CylinderGeometry(0.16, 0.13, 0.7, 14), 'accent'),
      ]),
      part(`boot_${k}`, `${side} Boot`, [s * 0.26, -0.22, 0.07], [s * 1.0, -1.3, 0.3], [
        mesh(new THREE.BoxGeometry(0.3, 0.14, 0.5), 'primary'),
      ]),
    );
  });
  return parts;
}

/** Annular sector (a "coil" trapezoid) as a THREE.Shape. Angles in radians. */
function sectorShape(rIn, rOut, a0, a1) {
  const s = new THREE.Shape();
  s.absarc(0, 0, rOut, a0, a1, false); // outer arc, counter-clockwise
  s.absarc(0, 0, rIn, a1, a0, true); // inner arc back, clockwise (auto-joined by a line)
  s.closePath();
  return s;
}

/** Arc Reactor: casing, back plate, 10 coils, inner ring, glowing core. Radius ≈ 1. */
function buildReactor() {
  const CENTER = [0, 1.4, 0];
  const parts = [
    part('plate', 'Back Plate', CENTER, [0, 0, -1.0], [
      mesh(new THREE.CylinderGeometry(1.02, 1.02, 0.1, 48), 'primary', { rot: [Math.PI / 2, 0, 0], pos: [0, 0, -0.15] }),
    ]),
    part('casing', 'Outer Casing', CENTER, [0, 0, -0.4], [
      mesh(new THREE.TorusGeometry(0.98, 0.08, 16, 64), 'primary'),
    ]),
    part('ring_inner', 'Inner Ring', CENTER, [0, 0, 0.7], [
      mesh(new THREE.TorusGeometry(0.42, 0.045, 12, 48), 'primary'),
    ]),
    part('core', 'Plasma Core', CENTER, [0, 0, 1.3], [
      mesh(new THREE.SphereGeometry(0.27, 24, 18), 'glow'),
    ]),
  ];
  for (let i = 0; i < 10; i++) {
    const a0 = THREE.MathUtils.degToRad(i * 36 + 3);
    const a1 = THREE.MathUtils.degToRad(i * 36 + 33);
    const mid = (a0 + a1) / 2;
    const geo = new THREE.ExtrudeGeometry(sectorShape(0.55, 0.85, a0, a1), { depth: 0.18, bevelEnabled: false });
    parts.push(
      part(`coil_${i + 1}`, `Coil ${i + 1}`, CENTER, [Math.cos(mid) * 1.0, Math.sin(mid) * 1.0, i % 2 ? 0.5 : 0.2], [
        mesh(geo, 'accent', { pos: [0, 0, -0.09] }),
      ]),
    );
  }
  return parts;
}

const BUILDERS = { suit: buildSuit, reactor: buildReactor };

/**
 * Split a non-indexed STL geometry into connected components
 * (triangles sharing vertices are one component). Each component becomes
 * an explodable "part" — a real disassemble for multi-piece CAD models.
 * @param {THREE.BufferGeometry} geo
 * @returns {THREE.BufferGeometry[]}
 */
function splitSTLComponents(geo) {
  const pos = geo.attributes.position;
  const n = Math.floor(pos.count / 3);
  if (n === 0) return [];

  const parent = new Int32Array(n);
  for (let i = 0; i < n; i++) parent[i] = i;
  const find = (i) => { while (parent[i] !== i) { parent[i] = parent[parent[i]]; i = parent[i]; } return i; };
  const union = (a, b) => { const ra = find(a), rb = find(b); if (ra !== rb) parent[rb] = ra; };

  const firstTri = new Map(); // vertex key → first triangle index
  for (let t = 0; t < n; t++) {
    for (let k = 0; k < 3; k++) {
      const i = t * 3 + k;
      const vk = `${pos.getX(i).toFixed(4)}|${pos.getY(i).toFixed(4)}|${pos.getZ(i).toFixed(4)}`;
      const first = firstTri.get(vk);
      if (first === undefined) firstTri.set(vk, t);
      else union(first, t);
    }
  }

  const groups = new Map();
  for (let t = 0; t < n; t++) {
    const r = find(t);
    if (!groups.has(r)) groups.set(r, []);
    groups.get(r).push(t);
  }
  if (groups.size <= 1) return [geo]; // single solid — no copy needed

  const out = [];
  for (const tris of groups.values()) {
    const g = new THREE.BufferGeometry();
    const arr = new Float32Array(tris.length * 9);
    tris.forEach((t, j) => {
      for (let k = 0; k < 3; k++) {
        const i = t * 3 + k;
        arr[j * 9 + k * 3] = pos.getX(i);
        arr[j * 9 + k * 3 + 1] = pos.getY(i);
        arr[j * 9 + k * 3 + 2] = pos.getZ(i);
      }
    });
    g.setAttribute('position', new THREE.BufferAttribute(arr, 3));
    out.push(g);
  }
  return out;
}

/* ─────────────────────────────────── Engine ─────────────────────────────────── */

export class WorkshopEngine {
  /**
   * @param {HTMLElement} container element that will host the <canvas>
   * @param {{onSelect?: (partId:string|null)=>void}} [opts]
   * @throws if WebGL is unavailable (caller shows a fallback message)
   */
  constructor(container, { onSelect } = {}) {
    this.container = container;
    this.onSelect = onSelect;

    // ── state (survives model rebuilds) ──
    this.modelName = null;
    this.stlName = null; // real filename when a server CAD model is loaded
    this.paintName = 'classic';
    this.xrayTarget = 0;
    this.xrayCur = 0;
    this.explodeTarget = 0;
    this.explodeCur = 0;
    this.selectedId = null;
    this.hoverId = null;
    this.parts = [];
    this.pickables = [];
    this._raf = 0;
    this._disposed = false;

    // ── renderer ──
    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'high-performance' });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2)); // cap: 3x DPR is wasteful
    this.renderer.setClearColor(0x000000, 0); // transparent → page grid shows through
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.1;
    container.appendChild(this.renderer.domElement);
    this.renderer.domElement.style.display = 'block';
    this.renderer.domElement.style.touchAction = 'none'; // let OrbitControls own touch gestures

    // ── scene, camera, lighting ──
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(45, 1, 0.1, 100);

    // Metals look black without an environment to reflect; RoomEnvironment is a tiny procedural one.
    const pmrem = new THREE.PMREMGenerator(this.renderer);
    this.envTexture = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    pmrem.dispose();
    this.scene.environment = this.envTexture;
    this.scene.environmentIntensity = 0.9;

    const key = new THREE.DirectionalLight(0xffffff, 2.2);
    key.position.set(3, 5, 4);
    const rim = new THREE.PointLight(CYAN, 30, 14);
    rim.position.set(-3, 2, -2.5);
    this.scene.add(key, rim, new THREE.AmbientLight(0x88aabb, 0.25));

    this._buildStage();

    // ── controls ──
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.08;
    this.controls.minDistance = 2;
    this.controls.maxDistance = 14;
    this.controls.maxPolarAngle = Math.PI * 0.52; // can't orbit under the floor
    this.controls.autoRotateSpeed = 1.2;
    this.controls.autoRotate = !window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

    // ── model root (everything swappable lives here) ──
    this.root = new THREE.Group();
    this.scene.add(this.root);

    // ── events ──
    this.ray = new THREE.Raycaster();
    this.ndc = new THREE.Vector2();
    this._onDown = (e) => (this._downAt = [e.clientX, e.clientY]);
    this._onUp = (e) => {
      // Treat as a click only if the pointer barely moved (otherwise it was an orbit drag).
      if (!this._downAt) return;
      const moved = Math.hypot(e.clientX - this._downAt[0], e.clientY - this._downAt[1]);
      this._downAt = null;
      if (moved > 5) return;
      const id = this._pick(e);
      this.setSelected(id);
      this.onSelect?.(id);
    };
    this._onMove = (e) => {
      const id = this._pick(e);
      if (id !== this.hoverId) {
        this.hoverId = id;
        this.renderer.domElement.style.cursor = id ? 'pointer' : 'grab';
        this._refreshHighlight();
      }
    };
    const el = this.renderer.domElement;
    el.addEventListener('pointerdown', this._onDown);
    el.addEventListener('pointerup', this._onUp);
    el.addEventListener('pointermove', this._onMove);

    this._ro = new ResizeObserver(() => this._resize());
    this._ro.observe(container);
    this._resize();

    this.timer = new THREE.Timer(); // (THREE.Clock is deprecated)
    this._tick = this._tick.bind(this);
    this._raf = requestAnimationFrame(this._tick);
  }

  /* ───────────────────────────── Public API (setters) ───────────────────────── */

  /** Replace the displayed model ('suit' | 'reactor') and re-apply current state. */
  setModel(name) {
    if (!BUILDERS[name] || name === this.modelName) return;
    this.modelName = name;
    this.stlName = null;
    this.root.rotation.set(0, 0, 0);

    // Remove + dispose the previous model.
    this.root.children.slice().forEach((c) => {
      this.root.remove(c);
      this._disposeObject(c);
    });

    this.parts = BUILDERS[name]();
    this.parts.forEach((p) => this.root.add(p));
    this.pickables = [];
    this.root.traverse((o) => o.isMesh && this.pickables.push(o));

    this.selectedId = null;
    this.hoverId = null;
    this.resetCamera();
    this.setPaint(this.paintName);
    this._applyXray();
    this._refreshHighlight();
  }

  /**
   * Load a REAL CAD model (.stl) from the server workspace.
   * Splits it into connected components → each becomes an explodable part.
   * @param {string} url  full download URL (/api/workspace/models/download?path=…)
   * @param {string} name real filename (shown in the UI)
   * @returns {Promise<{parts:number}>}
   */
  loadSTL(url, name) {
    return new Promise((resolve, reject) => {
      new STLLoader().load(
        url,
        (geo) => {
          try {
            this._applySTL(geo, name);
            resolve({ parts: this.parts.length });
          } catch (e) { reject(e); }
        },
        undefined,
        (err) => reject(err || new Error('STL load failed')),
      );
    });
  }

  /** Normalize + stage a loaded STL geometry and rebuild the parts list. */
  _applySTL(geo, name) {
    // Remove + dispose the previous model.
    this.root.children.slice().forEach((c) => {
      this.root.remove(c);
      this._disposeObject(c);
    });
    this.selectedId = null;
    this.hoverId = null;

    geo.computeBoundingBox();
    const bb = geo.boundingBox;
    const size = new THREE.Vector3(); bb.getSize(size);
    const center = new THREE.Vector3(); bb.getCenter(center);
    const maxDim = Math.max(size.x, size.y, size.z) || 1;
    const scale = 2.6 / maxDim;   // fit the model to ~2.6 stage units
    const targetY = 1.3;          // hover centre of the stage

    const comps = splitSTLComponents(geo);
    this.parts = [];
    if (comps.length > 1) {
      // Multi-piece CAD: each connected component is a part with its own explode dir.
      comps.forEach((cg, i) => {
        cg.computeBoundingBox();
        const cc = new THREE.Vector3(); cg.boundingBox.getCenter(cc);
        cg.scale(scale, scale, scale);
        cg.translate(-center.x * scale, targetY - center.y * scale, -center.z * scale);
        cg.computeVertexNormals();
        const dir = new THREE.Vector3(
          (cc.x - center.x) * scale,
          (cc.y - center.y) * scale,
          (cc.z - center.z) * scale,
        );
        if (dir.lengthSq() < 1e-6) dir.set(0, 1, 0);
        dir.normalize().multiplyScalar(0.9);
        dir.y += 0.25; // slight lift so parts never sink into the grid
        this.parts.push(part(`stl_part_${i + 1}`, `Part ${i + 1}`, [0, 0, 0], [dir.x, dir.y, dir.z], [mesh(cg, 'primary')]));
      });
    } else {
      // Single solid: one part that lifts off the stage when disassembled.
      const cg = comps[0] || geo;
      cg.scale(scale, scale, scale);
      cg.translate(-center.x * scale, targetY - center.y * scale, -center.z * scale);
      cg.computeVertexNormals();
      this.parts.push(part('stl_model', name, [0, 0, 0], [0, 1.0, 0], [mesh(cg, 'primary')]));
    }

    this.parts.forEach((p) => this.root.add(p));
    this.pickables = [];
    this.root.traverse((o) => o.isMesh && this.pickables.push(o));

    this.modelName = 'stl';
    this.stlName = name;
    this.explodeTarget = 0; this.explodeCur = 0;
    this.xrayTarget = 0; this.xrayCur = 0;
    this.root.rotation.set(0, 0, 0);
    this.resetCamera();
    this._refreshHighlight();
  }

  /** Rotate the model around Y (gesture: pinch + drag). @param {number} angle radians */
  rotateBy(angle) {
    this.root.rotation.y += angle;
  }

  /** Dolly the camera (gesture: spread). @param {number} factor <1 zooms in */
  zoomBy(factor) {
    const f = THREE.MathUtils.clamp(factor, 0.5, 1.6);
    const target = this.controls.target;
    const offset = this.camera.position.clone().sub(target);
    const len = THREE.MathUtils.clamp(offset.length() * f, this.controls.minDistance, this.controls.maxDistance);
    offset.setLength(len);
    this.camera.position.copy(target).add(offset);
    this.controls.update();
  }

  /** Toggle disassemble/assemble (gesture: open palm). @returns {boolean} nowDisassembled */
  toggleExplode() {
    const on = this.explodeTarget > 0.5 ? 0 : 1;
    this.setExplode(on);
    // Single-mesh CAD: add the hologram x-ray glow while disassembled.
    if (this.modelName === 'stl' && this.parts.length <= 1) this.setXray(on ? 1 : 0);
    return on === 1;
  }

  setPaint(name) {
    if (!PAINTS[name]) return;
    this.paintName = name;
    const { primary, accent } = PAINTS[name];
    this.root.traverse((o) => {
      if (!o.isMesh) return;
      const role = o.userData.role;
      if (role === 'primary') o.material.color.setHex(primary);
      else if (role === 'accent') o.material.color.setHex(accent);
    });
  }

  /** @param {boolean} on X-Ray: translucent shells + glowing edge outlines. */
  setXray(on) {
    this.xrayTarget = on ? 1 : 0;
  }

  /** @param {number} v 0 = assembled … 1 = fully disassembled. */
  setExplode(v) {
    this.explodeTarget = THREE.MathUtils.clamp(v, 0, 1);
  }

  setAutoRotate(on) {
    this.controls.autoRotate = !!on;
  }

  setSelected(id) {
    this.selectedId = id || null;
    this._refreshHighlight();
  }

  resetCamera() {
    const m = MODELS[this.modelName] ?? MODELS.suit;
    this.camera.position.set(...m.camera);
    this.controls.target.set(...m.target);
    this.controls.update();
  }

  /** @returns {{id:string,name:string}[]} parts of the current model (for the UI list). */
  listParts() {
    return this.parts.map((p) => ({ id: p.userData.partId, name: p.userData.name }));
  }

  /** @returns {{id:string,name:string,home:number[],meshes:number}|null} */
  getPartInfo(id) {
    const p = this.parts.find((x) => x.userData.partId === id);
    if (!p) return null;
    let meshes = 0;
    p.traverse((o) => o.isMesh && meshes++);
    return { id, name: p.userData.name, home: p.userData.home.toArray().map((n) => +n.toFixed(2)), meshes };
  }

  /** Release ALL GPU/DOM resources. Call from React's effect cleanup. */
  dispose() {
    if (this._disposed) return;
    this._disposed = true;
    cancelAnimationFrame(this._raf);
    this._ro.disconnect();
    const el = this.renderer.domElement;
    el.removeEventListener('pointerdown', this._onDown);
    el.removeEventListener('pointerup', this._onUp);
    el.removeEventListener('pointermove', this._onMove);
    this.controls.dispose();
    this._disposeObject(this.scene);
    this.envTexture.dispose();
    this.renderer.dispose();
    el.remove();
  }

  /* ────────────────────────────── Internals ─────────────────────────────────── */

  /** Floor grid, base ring, and the sweeping hologram scan ring. */
  _buildStage() {
    const grid = new THREE.GridHelper(10, 40, CYAN, 0x0a4a57);
    grid.position.y = FLOOR_Y;
    grid.material.transparent = true;
    grid.material.opacity = 0.45;
    this.scene.add(grid);

    const base = new THREE.Mesh(
      new THREE.RingGeometry(1.15, 1.2, 64).rotateX(-Math.PI / 2),
      new THREE.MeshBasicMaterial({ color: CYAN, transparent: true, opacity: 0.8, side: THREE.DoubleSide }),
    );
    base.position.y = FLOOR_Y + 0.01;
    this.scene.add(base);

    this.scanRing = new THREE.Mesh(
      new THREE.RingGeometry(1.3, 1.34, 64).rotateX(-Math.PI / 2),
      new THREE.MeshBasicMaterial({
        color: CYAN,
        transparent: true,
        opacity: 0.5,
        side: THREE.DoubleSide,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    );
    this.scene.add(this.scanRing);
  }

  _resize() {
    const w = this.container.clientWidth || 1;
    const h = this.container.clientHeight || 1;
    this.renderer.setSize(w, h, false); // false → don't touch CSS size, we control it
    this.renderer.domElement.style.width = '100%';
    this.renderer.domElement.style.height = '100%';
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
  }

  /** @returns {string|null} id of the part under the pointer. */
  _pick(e) {
    const r = this.renderer.domElement.getBoundingClientRect();
    this.ndc.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    this.ray.setFromCamera(this.ndc, this.camera);
    const hit = this.ray.intersectObjects(this.pickables, false)[0];
    return hit ? hit.object.userData.partId : null;
  }

  /** Emissive tint on hovered/selected parts + white outline for the selection. */
  _refreshHighlight() {
    this.root.traverse((o) => {
      if (!o.isMesh || o.userData.role === 'glow') return;
      const id = o.userData.partId;
      const level = id === this.selectedId ? 0.5 : id === this.hoverId ? 0.2 : 0;
      o.material.emissive.setHex(level ? CYAN : 0x000000);
      o.material.emissiveIntensity = level;
      o.userData.edges.material.color.setHex(id === this.selectedId ? 0xffffff : CYAN);
    });
    this._applyXray();
  }

  /** Push the current x-ray amount (and selection outlines) onto materials. */
  _applyXray() {
    const x = this.xrayCur;
    const opacity = 1 - 0.88 * x;
    const transparent = x > 0.001;
    this.root.traverse((o) => {
      if (!o.isMesh) return;
      const edges = o.userData.edges;
      const selected = o.userData.partId === this.selectedId;
      if (o.userData.role !== 'glow') {
        const m = o.material;
        m.opacity = opacity;
        m.depthWrite = x < 0.5; // translucent shells must not hide what's inside
        if (m.transparent !== transparent) {
          m.transparent = transparent;
          m.needsUpdate = true; // transparent flag change requires shader recompile
        }
      }
      const edgeOpacity = Math.max(x * 0.9, selected ? 0.9 : 0);
      edges.visible = edgeOpacity > 0.01;
      edges.material.opacity = edgeOpacity;
    });
  }

  _tick(timestamp) {
    if (this._disposed) return;
    this._raf = requestAnimationFrame(this._tick);
    this.timer.update(timestamp);
    const dt = Math.min(this.timer.getDelta(), 0.1); // clamp: avoid huge jumps after tab switch
    const t = this.timer.getElapsed();
    const k = 1 - Math.exp(-5 * dt); // frame-rate independent damping factor

    // X-Ray fade
    if (Math.abs(this.xrayTarget - this.xrayCur) > 0.001) {
      this.xrayCur += (this.xrayTarget - this.xrayCur) * k;
      this._applyXray();
    } else if (this.xrayCur !== this.xrayTarget) {
      this.xrayCur = this.xrayTarget;
      this._applyXray();
    }

    // Disassemble: ease + smoothstep so parts accelerate and settle gently.
    this.explodeCur += (this.explodeTarget - this.explodeCur) * k;
    const e = this.explodeCur * this.explodeCur * (3 - 2 * this.explodeCur);
    for (const p of this.parts) {
      p.position.copy(p.userData.home).addScaledVector(p.userData.dir, e * EXPLODE_DISTANCE);
    }

    // Hologram float + scan ring sweeping floor → head.
    this.root.position.y = Math.sin(t * 1.2) * 0.03;
    this.scanRing.position.y = FLOOR_Y + ((t * 0.5) % 1) * 3.8;
    this.scanRing.material.opacity = 0.5 * (1 - Math.abs(((t * 0.5) % 1) - 0.5) * 1.6);

    this.controls.update();
    this.renderer.render(this.scene, this.camera);
  }

  /** Recursively free geometries + materials (and their edge helpers). */
  _disposeObject(obj) {
    obj.traverse((o) => {
      o.geometry?.dispose();
      if (o.material) (Array.isArray(o.material) ? o.material : [o.material]).forEach((m) => m.dispose());
    });
  }
}
