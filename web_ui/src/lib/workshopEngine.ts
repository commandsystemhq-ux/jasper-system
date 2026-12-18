/**
 * workshopEngine.ts — Framework-agnostic Three.js engine for the Hologram Workshop.
 *
 * The 3D engine is a plain ES class with NO React inside. React (the page)
 * only: (1) creates it in useEffect, (2) calls its setters when UI state
 * changes, (3) calls dispose() on unmount.
 *
 * WHY: React re-renders must never rebuild the WebGL context or scene.
 * Keeping imperative 3D code outside the render cycle gives stable 60fps and
 * makes the engine reusable/testable.
 *
 * KEY CONCEPTS
 *  - PART:   a THREE.Group with `userData = { partId, name, home, dir }`.
 *  - ROLE:   every mesh is tagged 'primary' | 'accent' | 'glow'.
 *  - STATE:  the engine remembers paint/x-ray/explode, so rebuilding the model
 *            (setModel) re-applies them automatically.
 *  - ANIMATION: values are *damped* toward targets each frame.
 *
 * MEMORY RULE: everything created with `new THREE.*Geometry/Material/Texture`
 * must be disposed. See `_disposeObject()` and `dispose()`.
 */
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment';
import { STLLoader } from 'three/examples/jsm/loaders/STLLoader';

/* ────────────────────────────── Public constants ────────────────────────────── */

export interface PaintPreset {
  label: string;
  primary: number;
  accent: number;
  swatch: string;
}

/** Paint presets. Colours are hex numbers (0xRRGGBB). */
export const PAINTS: Record<string, PaintPreset> = {
  classic: { label: 'Classic Red / Gold', primary: 0xb3121f, accent: 0xf5b301, swatch: '#b3121f' },
  gold: { label: 'Gold Mark', primary: 0xf5b301, accent: 0xb3121f, swatch: '#f5b301' },
  titanium: { label: 'Titanium', primary: 0x9aa7b2, accent: 0x3b4650, swatch: '#9aa7b2' },
};

export const MODELS: Record<string, { label: string; camera: number[]; target: number[] }> = {
  suit: { label: 'Suit', camera: [4.6, 2.6, 6.4], target: [0, 1.4, 0] },
  reactor: { label: 'Arc Reactor', camera: [0, 1.6, 5.2], target: [0, 1.4, 0] },
  stl: { label: 'CAD', camera: [3.2, 2.1, 4.4], target: [0, 1.3, 0] },
};

const CYAN = 0x00d9ff;
const EXPLODE_DISTANCE = 1.0; // multiplier on each part's `dir`
const FLOOR_Y = -0.3;

type Role = 'primary' | 'accent' | 'glow';

/** Type guard: narrows Object3D → Mesh. */
const isMesh = (o: THREE.Object3D): o is THREE.Mesh => (o as THREE.Mesh).isMesh === true;

interface MeshOpts {
  pos?: number[];
  rot?: number[];
  scale?: number[];
}

/* ─────────────────────────────── Builder helpers ────────────────────────────── */

function makeMaterial(role: Role): THREE.MeshStandardMaterial {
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

function mesh(geo: THREE.BufferGeometry, role: Role, o: MeshOpts = {}): THREE.Mesh {
  const m = new THREE.Mesh(geo, makeMaterial(role));
  if (o.pos) m.position.set(o.pos[0], o.pos[1], o.pos[2]);
  if (o.rot) m.rotation.set(o.rot[0], o.rot[1], o.rot[2]);
  if (o.scale) m.scale.set(o.scale[0], o.scale[1], o.scale[2]);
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

function part(id: string, name: string, home: number[], dir: number[], children: THREE.Object3D[]): THREE.Group {
  const g = new THREE.Group();
  g.name = id;
  g.position.set(home[0], home[1], home[2]);
  g.userData = {
    isPart: true,
    partId: id,
    name,
    home: new THREE.Vector3(home[0], home[1], home[2]),
    dir: new THREE.Vector3(dir[0], dir[1], dir[2]),
  };
  children.forEach((c) => g.add(c));
  g.traverse((o) => {
    if (isMesh(o)) o.userData.partId = id;
  });
  return g;
}

/* ────────────────────────────────── Models ──────────────────────────────────── */

function buildSuit(): THREE.Group[] {
  const parts: THREE.Group[] = [];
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

  [
    ['l', -1, 'Left'],
    ['r', 1, 'Right'],
  ].forEach(([k, s, side]) => {
    const sign = s as number;
    parts.push(
      part(`shoulder_${k}`, `${side} Shoulder`, [sign * 0.7, 2.6, 0], [sign * 0.9, 0.5, 0], [
        mesh(new THREE.SphereGeometry(0.24, 20, 14), 'accent'),
      ]),
      part(`arm_${k}`, `${side} Upper Arm`, [sign * 0.8, 2.15, 0], [sign * 1.2, 0.1, 0], [
        mesh(new THREE.CylinderGeometry(0.14, 0.12, 0.55, 14), 'primary'),
      ]),
      part(`gauntlet_${k}`, `${side} Gauntlet`, [sign * 0.82, 1.6, 0.02], [sign * 1.4, -0.2, 0.5], [
        mesh(new THREE.CylinderGeometry(0.13, 0.1, 0.55, 14), 'accent'),
        mesh(new THREE.CircleGeometry(0.07, 20), 'glow', { pos: [0, -0.28, 0], rot: [PI / 2, 0, 0] }),
      ]),
      part(`thigh_${k}`, `${side} Thigh`, [sign * 0.26, 0.85, 0], [sign * 0.7, -0.6, 0], [
        mesh(new THREE.CylinderGeometry(0.2, 0.16, 0.7, 14), 'primary'),
      ]),
      part(`shin_${k}`, `${side} Shin`, [sign * 0.26, 0.2, 0], [sign * 0.9, -0.9, 0], [
        mesh(new THREE.CylinderGeometry(0.16, 0.13, 0.7, 14), 'accent'),
      ]),
      part(`boot_${k}`, `${side} Boot`, [sign * 0.26, -0.22, 0.07], [sign * 1.0, -1.3, 0.3], [
        mesh(new THREE.BoxGeometry(0.3, 0.14, 0.5), 'primary'),
      ]),
    );
  });
  return parts;
}

function sectorShape(rIn: number, rOut: number, a0: number, a1: number): THREE.Shape {
  const s = new THREE.Shape();
  s.absarc(0, 0, rOut, a0, a1, false);
  s.absarc(0, 0, rIn, a1, a0, true);
  s.closePath();
  return s;
}

function buildReactor(): THREE.Group[] {
  const CENTER = [0, 1.4, 0];
  const parts: THREE.Group[] = [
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

const BUILDERS: Record<string, () => THREE.Group[]> = { suit: buildSuit, reactor: buildReactor };

function splitSTLComponents(geo: THREE.BufferGeometry): THREE.BufferGeometry[] {
  const pos = geo.attributes.position as THREE.BufferAttribute;
  const n = Math.floor(pos.count / 3);
  if (n === 0) return [];

  const parent = new Int32Array(n);
  for (let i = 0; i < n; i++) parent[i] = i;
  const find = (i: number): number => {
    while (parent[i] !== i) {
      parent[i] = parent[parent[i]];
      i = parent[i];
    }
    return i;
  };
  const union = (a: number, b: number): void => {
    const ra = find(a);
    const rb = find(b);
    if (ra !== rb) parent[rb] = ra;
  };

  const firstTri = new Map<string, number>();
  for (let t = 0; t < n; t++) {
    for (let k = 0; k < 3; k++) {
      const i = t * 3 + k;
      const vk = `${pos.getX(i).toFixed(4)}|${pos.getY(i).toFixed(4)}|${pos.getZ(i).toFixed(4)}`;
      const first = firstTri.get(vk);
      if (first === undefined) firstTri.set(vk, t);
      else union(first, t);
    }
  }

  const groups = new Map<number, number[]>();
  for (let t = 0; t < n; t++) {
    const r = find(t);
    if (!groups.has(r)) groups.set(r, []);
    groups.get(r)!.push(t);
  }
  if (groups.size <= 1) return [geo];

  const out: THREE.BufferGeometry[] = [];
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

interface WorkshopEngineOptions {
  onSelect?: (partId: string | null) => void;
}

export class WorkshopEngine {
  container: HTMLElement;
  onSelect?: (partId: string | null) => void;

  modelName: string | null = null;
  stlName: string | null = null;
  paintName = 'classic';
  xrayTarget = 0;
  xrayCur = 0;
  explodeTarget = 0;
  explodeCur = 0;
  selectedId: string | null = null;
  hoverId: string | null = null;
  parts: THREE.Group[] = [];
  pickables: THREE.Mesh[] = [];
  _raf = 0;
  _disposed = false;

  renderer: THREE.WebGLRenderer;
  scene: THREE.Scene;
  camera: THREE.PerspectiveCamera;
  envTexture: THREE.Texture;
  controls: OrbitControls;
  root: THREE.Group;
  ray: THREE.Raycaster;
  ndc: THREE.Vector2;
  _downAt: [number, number] | null = null;
  _onDown: (e: PointerEvent) => void;
  _onUp: (e: PointerEvent) => void;
  _onMove: (e: PointerEvent) => void;
  _ro: ResizeObserver;
  timer: THREE.Timer;
  scanRing!: THREE.Mesh;

  constructor(container: HTMLElement, { onSelect }: WorkshopEngineOptions = {}) {
    this.container = container;
    this.onSelect = onSelect;

    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'high-performance' });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.setClearColor(0x000000, 0);
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.1;
    container.appendChild(this.renderer.domElement);
    this.renderer.domElement.style.display = 'block';
    this.renderer.domElement.style.touchAction = 'none';

    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(45, 1, 0.1, 100);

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

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.08;
    this.controls.minDistance = 2;
    this.controls.maxDistance = 14;
    this.controls.maxPolarAngle = Math.PI * 0.52;
    this.controls.autoRotateSpeed = 1.2;
    this.controls.autoRotate = !window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

    this.root = new THREE.Group();
    this.scene.add(this.root);

    this.ray = new THREE.Raycaster();
    this.ndc = new THREE.Vector2();
    this._onDown = (e: PointerEvent) => (this._downAt = [e.clientX, e.clientY]);
    this._onUp = (e: PointerEvent) => {
      if (!this._downAt) return;
      const moved = Math.hypot(e.clientX - this._downAt[0], e.clientY - this._downAt[1]);
      this._downAt = null;
      if (moved > 5) return;
      const id = this._pick(e);
      this.setSelected(id);
      this.onSelect?.(id);
    };
    this._onMove = (e: PointerEvent) => {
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

    this.timer = new THREE.Timer();
    // Bind `this` explicitly: rAF invokes the callback with `this === undefined`
    // in strict mode, which previously threw on the `_disposed` guard.
    this._raf = requestAnimationFrame((ts) => this._tick(ts));
  }

  setModel(name: string) {
    if (this._disposed) return;
    if (!BUILDERS[name] || name === this.modelName) return;
    this.modelName = name;
    this.stlName = null;
    this.root.rotation.set(0, 0, 0);

    this.root.children.slice().forEach((c) => {
      this.root.remove(c);
      this._disposeObject(c);
    });

    this.parts = BUILDERS[name]();
    this.parts.forEach((p) => this.root.add(p));
    this.pickables = [];
    this.root.traverse((o) => {
      if (isMesh(o)) this.pickables.push(o);
    });

    this.selectedId = null;
    this.hoverId = null;
    this.resetCamera();
    this.setPaint(this.paintName);
    this._applyXray();
    this._refreshHighlight();
  }

  loadSTL(url: string, name: string): Promise<{ parts: number }> {
    return new Promise((resolve, reject) => {
      new STLLoader().load(
        url,
        (geo: THREE.BufferGeometry) => {
          if (this._disposed) {
            reject(new Error('WorkshopEngine disposed before STL load completed'));
            return;
          }
          try {
            this._applySTL(geo, name);
            resolve({ parts: this.parts.length });
          } catch (e) {
            reject(e);
          }
        },
        undefined,
        (err) => reject(err || new Error('STL load failed')),
      );
    });
  }

  _applySTL(geo: THREE.BufferGeometry, name: string) {
    if (this._disposed) return;
    this.root.children.slice().forEach((c) => {
      this.root.remove(c);
      this._disposeObject(c);
    });
    this.selectedId = null;
    this.hoverId = null;

    geo.computeBoundingBox();
    const bb = geo.boundingBox as THREE.Box3;
    const size = new THREE.Vector3();
    bb.getSize(size);
    const center = new THREE.Vector3();
    bb.getCenter(center);
    const maxDim = Math.max(size.x, size.y, size.z) || 1;
    const scale = 2.6 / maxDim;
    const targetY = 1.3;

    const comps = splitSTLComponents(geo);
    this.parts = [];
    if (comps.length > 1) {
      comps.forEach((cg, i) => {
        cg.computeBoundingBox();
        const cc = new THREE.Vector3();
        (cg.boundingBox as THREE.Box3).getCenter(cc);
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
        dir.y += 0.25;
        this.parts.push(part(`stl_part_${i + 1}`, `Part ${i + 1}`, [0, 0, 0], [dir.x, dir.y, dir.z], [mesh(cg, 'primary')]));
      });
    } else {
      const cg = comps[0] || geo;
      cg.scale(scale, scale, scale);
      cg.translate(-center.x * scale, targetY - center.y * scale, -center.z * scale);
      cg.computeVertexNormals();
      this.parts.push(part('stl_model', name, [0, 0, 0], [0, 1.0, 0], [mesh(cg, 'primary')]));
    }

    this.parts.forEach((p) => this.root.add(p));
    this.pickables = [];
    this.root.traverse((o) => {
      if (isMesh(o)) this.pickables.push(o);
    });

    this.modelName = 'stl';
    this.stlName = name;
    this.explodeTarget = 0;
    this.explodeCur = 0;
    this.xrayTarget = 0;
    this.xrayCur = 0;
    this.root.rotation.set(0, 0, 0);
    this.resetCamera();
    this._refreshHighlight();
  }

  rotateBy(angle: number) {
    this.root.rotation.y += angle;
  }

  zoomBy(factor: number) {
    const f = THREE.MathUtils.clamp(factor, 0.5, 1.6);
    const target = this.controls.target;
    const offset = this.camera.position.clone().sub(target);
    const len = THREE.MathUtils.clamp(offset.length() * f, this.controls.minDistance, this.controls.maxDistance);
    offset.setLength(len);
    this.camera.position.copy(target).add(offset);
    this.controls.update();
  }

  toggleExplode(): boolean {
    const on = this.explodeTarget > 0.5 ? 0 : 1;
    this.setExplode(on);
    if (this.modelName === 'stl' && this.parts.length <= 1) this.setXray(on ? 1 : 0);
    return on === 1;
  }

  setPaint(name: string) {
    const preset = PAINTS[name];
    if (!preset) return;
    this.paintName = name;
    const { primary, accent } = preset;
    this.root.traverse((o) => {
      if (!isMesh(o)) return;
      const role = o.userData.role;
      const mat = (o as THREE.Mesh).material as THREE.MeshStandardMaterial;
      if (role === 'primary') mat.color.setHex(primary);
      else if (role === 'accent') mat.color.setHex(accent);
    });
  }

  setXray(on: number) {
    this.xrayTarget = on ? 1 : 0;
  }

  setExplode(v: number) {
    this.explodeTarget = THREE.MathUtils.clamp(v, 0, 1);
  }

  setAutoRotate(on: boolean) {
    this.controls.autoRotate = !!on;
  }

  setSelected(id: string | null) {
    this.selectedId = id || null;
    this._refreshHighlight();
  }

  resetCamera() {
    const m = MODELS[this.modelName || 'suit'] ?? MODELS.suit;
    this.camera.position.set(m.camera[0], m.camera[1], m.camera[2]);
    this.controls.target.set(m.target[0], m.target[1], m.target[2]);
    this.controls.update();
  }

  listParts(): { id: string; name: string }[] {
    return this.parts.map((p) => ({ id: p.userData.partId as string, name: p.userData.name as string }));
  }

  getPartInfo(id: string): { id: string; name: string; home: number[]; meshes: number } | null {
    const p = this.parts.find((x) => x.userData.partId === id);
    if (!p) return null;
    let meshes = 0;
    p.traverse((o) => {
      if (isMesh(o)) meshes++;
    });
    return {
      id,
      name: p.userData.name as string,
      home: (p.userData.home as THREE.Vector3).toArray().map((n) => +n.toFixed(2)),
      meshes,
    };
  }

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

  _buildStage() {
    const grid = new THREE.GridHelper(10, 40, CYAN, 0x0a4a57);
    grid.position.y = FLOOR_Y;
    const gm = grid.material as THREE.Material;
    gm.transparent = true;
    gm.opacity = 0.45;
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
    this.renderer.setSize(w, h, false);
    this.renderer.domElement.style.width = '100%';
    this.renderer.domElement.style.height = '100%';
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
  }

  _pick(e: PointerEvent): string | null {
    const r = this.renderer.domElement.getBoundingClientRect();
    this.ndc.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    this.ray.setFromCamera(this.ndc, this.camera);
    const hit = this.ray.intersectObjects(this.pickables, false)[0];
    return hit ? (hit.object.userData.partId as string) : null;
  }

  _refreshHighlight() {
    this.root.traverse((o) => {
      if (!isMesh(o) || o.userData.role === 'glow') return;
      const id = o.userData.partId;
      const level = id === this.selectedId ? 0.5 : id === this.hoverId ? 0.2 : 0;
      const mat = (o as THREE.Mesh).material as THREE.MeshStandardMaterial;
      mat.emissive.setHex(level ? CYAN : 0x000000);
      mat.emissiveIntensity = level;
      const edges = o.userData.edges as THREE.LineSegments;
      (edges.material as THREE.LineBasicMaterial).color.setHex(id === this.selectedId ? 0xffffff : CYAN);
    });
    this._applyXray();
  }

  _applyXray() {
    const x = this.xrayCur;
    const opacity = 1 - 0.88 * x;
    const transparent = x > 0.001;
    this.root.traverse((o) => {
      if (!isMesh(o)) return;
      const edges = o.userData.edges as THREE.LineSegments;
      const selected = o.userData.partId === this.selectedId;
      if (o.userData.role !== 'glow') {
        const m = (o as THREE.Mesh).material as THREE.MeshStandardMaterial;
        m.opacity = opacity;
        m.depthWrite = x < 0.5;
        if (m.transparent !== transparent) {
          m.transparent = transparent;
          m.needsUpdate = true;
        }
      }
      const edgeOpacity = Math.max(x * 0.9, selected ? 0.9 : 0);
      edges.visible = edgeOpacity > 0.01;
      (edges.material as THREE.LineBasicMaterial).opacity = edgeOpacity;
    });
  }

  _tick(timestamp: number) {
    if (this._disposed) return;
    this._raf = requestAnimationFrame((ts) => this._tick(ts));
    this.timer.update(timestamp);
    const dt = Math.min(this.timer.getDelta(), 0.1);
    const t = this.timer.getElapsed();
    const k = 1 - Math.exp(-5 * dt);

    if (Math.abs(this.xrayTarget - this.xrayCur) > 0.001) {
      this.xrayCur += (this.xrayTarget - this.xrayCur) * k;
      this._applyXray();
    } else if (this.xrayCur !== this.xrayTarget) {
      this.xrayCur = this.xrayTarget;
      this._applyXray();
    }

    this.explodeCur += (this.explodeTarget - this.explodeCur) * k;
    const e = this.explodeCur * this.explodeCur * (3 - 2 * this.explodeCur);
    for (const p of this.parts) {
      p.position.copy(p.userData.home as THREE.Vector3).addScaledVector(p.userData.dir as THREE.Vector3, e * EXPLODE_DISTANCE);
    }

    this.root.position.y = Math.sin(t * 1.2) * 0.03;
    this.scanRing.position.y = FLOOR_Y + ((t * 0.5) % 1) * 3.8;
    (this.scanRing.material as THREE.MeshBasicMaterial).opacity = 0.5 * (1 - Math.abs(((t * 0.5) % 1) - 0.5) * 1.6);

    this.controls.update();
    this.renderer.render(this.scene, this.camera);
  }

  _disposeObject(obj: THREE.Object3D) {
    obj.traverse((o) => {
      const mesh = o as THREE.Mesh;
      if (mesh.geometry) mesh.geometry.dispose();
      if (mesh.material) {
        (Array.isArray(mesh.material) ? mesh.material : [mesh.material]).forEach((m) => (m as THREE.Material).dispose());
      }
    });
  }
}
