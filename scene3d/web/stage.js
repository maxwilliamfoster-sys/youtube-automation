// The director: turns a timed shot list (scene3d/planner.py) into frames. Builds each place
// once, casts the characters, solves a camera for every shot so that faces stay clear of the
// captions and cards, and reports where faces and tags are so the gate can check it.
import { T, INK, TIMES, rng, clamp, smooth, lerp, mesh, box, group, sheet, label, pool, mix, setWonk } from './core.js';
import { Person } from './people.js';
import { P, CLUES, HAND_SIZE } from './props.js';
import { buildPlace, PLACES } from './places.js';
import { inspect, measure, picture, tips, jumps } from './inspect.js';

const HEAD_R = 0.33, RAD = Math.PI / 180;
const v3 = (x = 0, y = 0, z = 0) => new T.Vector3(x, y, z);
const pop = (x) => { x = clamp(x, 0.01, 1); return 1 + 2.2 * Math.pow(x - 1, 3) + 1.2 * Math.pow(x - 1, 2); };
/** Size of the solid parts only (glow sprites are much bigger than the thing itself). */
const bounds = (o) => { o.updateMatrixWorld(true); const b = new T.Box3(), q = new T.Box3(); o.traverse((m) => { if (m.isMesh && !m.userData.outline && !(m.material.transparent && !m.material.color?.getHex)) { if (m.userData.pool) return; if (!m.geometry.boundingBox) m.geometry.computeBoundingBox(); b.union(q.copy(m.geometry.boundingBox).applyMatrix4(m.matrixWorld)); } }); return b; };
/** True left and right edges, corner by corner: the box around a turned object is wider than the object. */
const edges = (o) => {
  o.updateMatrixWorld(true); const v = v3(), e = [1e9, -1e9];
  o.traverse((m) => {
    if (!m.isMesh || m.userData.outline || m.userData.pool || (m.material.transparent && !m.material.color?.getHex)) return;
    const p = m.geometry.attributes.position;
    for (let i = 0; i < p.count; i++) { const x = v.fromBufferAttribute(p, i).applyMatrix4(m.matrixWorld).x; e[0] = Math.min(e[0], x); e[1] = Math.max(e[1], x); }
  });
  return e;
};
const SIDEWAYS = { shoe: 1.2, boot: 1.0, torch: 1.25 };
const MOVING = ['walk', 'run', 'sneak', 'carry'];
const SINK_MAX = 0.01, GAP_MAX = 0.06; // metres; same limits as scene3d/qc.py

export { inspect, measure, picture };
export class Stage {
  static places = PLACES;
  static clues = Object.keys(CLUES);

  constructor(spec) {
    this.spec = spec; this.W = spec.w; this.H = spec.h;
    const c = this.canvas = document.createElement('canvas'); c.width = this.W; c.height = this.H;
    const r = this.r = new T.WebGLRenderer({ canvas: c, antialias: true, preserveDrawingBuffer: true });
    r.setSize(this.W, this.H, false); r.shadowMap.enabled = true; r.shadowMap.type = T.PCFShadowMap;
    this.scene = new T.Scene(); this.cam = new T.PerspectiveCamera(42, this.W / this.H, 0.08, 160);
    this.hemi = new T.HemisphereLight('#fff', '#888', 1); this.sun = new T.DirectionalLight('#fff', 2);
    const n = spec.shadow || 1536;
    this.sun.castShadow = true; this.sun.shadow.mapSize.set(n, n); this.sun.shadow.bias = -0.0012; this.sun.shadow.normalBias = 0.03;
    Object.assign(this.sun.shadow.camera, { left: -7, right: 7, top: 7, bottom: -7, near: 0.5, far: 40 });
    this.scene.add(this.hemi, this.sun, this.sun.target);
    this.pts = [0, 1, 2].map(() => { const l = new T.PointLight('#fff', 0, 6, 1.7); this.scene.add(l); return l; });
    this.world = new T.Group(); this.scene.add(this.world);
    this.places = {}; this.cast = {}; this.putDown = []; this.restaged = []; this.left = [];
    this.vignette(); this.weatherKit();
    this.shots = spec.shots.map((s, i) => ({ ...s, i }));
  }

  // one full-screen multiply: darker, bluer corners so the eye stays in the middle
  vignette() {
    const m = new T.Mesh(new T.PlaneGeometry(2, 2), new T.ShaderMaterial({
      depthTest: false, depthWrite: false, transparent: true,
      blending: T.CustomBlending, blendSrc: T.DstColorFactor, blendDst: T.ZeroFactor,
      uniforms: { k: { value: 0.5 }, warm: { value: new T.Color('#ffffff') } },
      vertexShader: 'varying vec2 u; void main(){ u = uv; gl_Position = vec4(position.xy, 0., 1.); }',
      fragmentShader: 'varying vec2 u; uniform float k; uniform vec3 warm; void main(){ vec2 d = (u - vec2(.5,.56)) * vec2(1.05,.92); float v = smoothstep(.28,.78,length(d)); gl_FragColor = vec4(mix(warm, vec3(.34,.33,.62), v * k), 1.); }',
    }));
    m.frustumCulled = false; m.renderOrder = 1000; this.vig = m; this.scene.add(m);
  }

  weatherKit() {
    const R = rng('weather'), many = (n, f) => Array.from({ length: n }, f);
    this.rainSeeds = many(420, () => [R.f(-4, 4), R.f(0, 7), R.f(-6, 3.4), R.f(0.8, 1.25)]);
    this.snowSeeds = many(320, () => [R.f(-4, 4), R.f(0, 7), R.f(-7, 3.4), R.f(0.6, 1.3), R.f(0, 6)]);
    this.moteSeeds = many(46, () => [R.f(-2.4, 2.4), R.f(0.2, 2.8), R.f(-2, 2.2), R.f(0.5, 1.4), R.f(0, 6)]);
    const geo = (n) => { const g = new T.BufferGeometry(); g.setAttribute('position', new T.BufferAttribute(new Float32Array(n * 3), 3)); return g; };
    this.rain = new T.LineSegments(geo(840), new T.LineBasicMaterial({ color: '#cfe0ff', transparent: true, opacity: 0.5 }));
    const c = document.createElement('canvas'); c.width = c.height = 32; const q = c.getContext('2d'); q.fillStyle = '#fff'; q.beginPath(); q.arc(16, 16, 13, 0, 7); q.fill();
    const dot = new T.CanvasTexture(c), pts = (n, size, color, opacity) => new T.Points(geo(n), new T.PointsMaterial({ size, map: dot, color, transparent: true, opacity, depthWrite: false }));
    this.snow = pts(320, 0.07, '#ffffff', 0.95); this.motes = pts(46, 0.022, '#fff0c0', 0.55);
    for (const o of [this.rain, this.snow, this.motes]) { o.frustumCulled = false; o.visible = false; this.scene.add(o); }
  }
  weather(kind, t, L) {
    const wrap = (y) => ((y % 7) + 7) % 7, pos = (o) => o.geometry.attributes.position;
    this.rain.visible = kind === 'rain' && !L.inside; this.snow.visible = kind === 'snow' && !L.inside;
    this.motes.visible = L.inside || (kind === 'clear' && L.time === 'golden');
    if (this.rain.visible) { const a = pos(this.rain); this.rainSeeds.forEach(([x, y, z, s], i) => { const yy = wrap(y - t * 9 * s); a.setXYZ(i * 2, x, yy, z); a.setXYZ(i * 2 + 1, x + 0.05, yy + 0.32, z); }); a.needsUpdate = true; }
    if (this.snow.visible) { const a = pos(this.snow); this.snowSeeds.forEach(([x, y, z, s, p], i) => a.setXYZ(i, x + Math.sin(t * s + p) * 0.35, wrap(y - t * 0.85 * s), z)); a.needsUpdate = true; }
    if (this.motes.visible) { const a = pos(this.motes); this.moteSeeds.forEach(([x, y, z, s, p], i) => a.setXYZ(i, x + Math.sin(t * 0.3 * s + p) * 0.4, y + Math.sin(t * 0.23 * s + p * 2) * 0.3, z)); a.needsUpdate = true; }
  }

  place(id) {
    if (!this.places[id]) {
      const p = this.spec.places[id]; setWonk(p.seed);
      const L = buildPlace(p.name, p.seed, p.time, p.weather, rng, p.region, p.zone);
      L.root.visible = false; this.world.add(L.root); L.flames = []; L.sirens = [];
      L.root.traverse((o) => { if (o.userData.flame) L.flames.push(o); if (o.userData.siren) L.sirens.push(o); });
      this.places[id] = L;
    }
    return this.places[id];
  }
  person(id) {
    if (!this.cast[id]) { const c = this.spec.cast[id], q = this.cast[id] = new Person(c.role, this.spec.seed + id + (c.seed || ''), c.region); q.root.visible = false; this.scene.add(q.root); }
    return this.cast[id];
  }

  light(L) {
    const P0 = TIMES[L.time], inn = L.inside, d = P0.sun[2], wet = L.weather === 'rain', foggy = L.weather === 'fog';
    this.hemi.color.set(P0.amb[0]); this.hemi.groundColor.set(P0.amb[1]); this.hemi.intensity = P0.amb[2] * (inn ? 1.12 : L.dark ? 1.3 : 1.05);
    if (inn && L.dark) { this.hemi.color.set(mix(P0.amb[0], '#ffd9a8', 0.55)); this.hemi.groundColor.set(mix(P0.amb[1], '#8a5a4a', 0.5)); this.hemi.intensity = 1.75; }
    this.hemi.intensity *= (this.cur && this.cur.fill) || 1;
    this.sun.color.set(inn && !L.dark ? mix(P0.sun[0], '#ffe0b0', 0.4) : P0.sun[0]);
    this.sun.intensity = P0.sun[1] * (inn ? 0.72 : wet ? 0.6 : 1);
    this.sun.position.set(d[0] * 1.6, d[1] * 1.6 + (inn ? 3 : 0), d[2] * 1.6 + 2); this.sun.target.position.set(0, 0.6, -1); this.sun.target.updateMatrixWorld();
    const on = L.lights.filter((x) => x.power > 0);
    this.pts.forEach((l, i) => { const q = on[i]; l.intensity = q ? q.power : 0; if (q) { l.position.set(q.x, q.y + L.floorY, q.z); l.color.set(q.color); l.distance = q.dist * 1.6; } });
    this.scene.fog = inn ? null : new T.Fog(P0.fog, foggy ? (P0.dark ? 7 : 3.5) : wet ? 9 : 16, foggy ? (P0.dark ? 40 : 20) : wet ? 42 : 72);
    this.vig.material.uniforms.k.value = L.dark ? 0.86 : 0.62; this.vig.material.uniforms.warm.value.set(L.dark ? '#f4f0ff' : '#fffaf0');
  }

  // ---- setting up a shot ----
  prepare(sh) {
    if (sh.ready) return; sh.ready = true;
    sh.plan = { kind: sh.kind, actors: sh.actors || [], focus: sh.focus || 0 }; this.setup(sh);
  }
  /** opt: kind (another angle), salt (another roll of the dice), solo (only the one who matters), calm (nobody walks) */
  setup(sh, opt = {}) {
    const L = this.place(sh.place), R = rng(this.spec.seed + 'shot' + sh.i + (opt.salt || '')), order = ['a', 'b', 'c', 'd', 'e'], used = new Set();
    sh.dur = Math.max(0.3, sh.t1 - sh.t0); sh.kind = opt.kind || sh.plan.kind; sh.mate = null; sh.wide = opt.wide || 1;
    let who = sh.plan.actors.map((a) => ({ ...a })); sh.focus = sh.plan.focus;
    if (opt.two && who.length > 2) { const f = who[Math.min(sh.focus, who.length - 1)]; who = [f, who.find((a) => a !== f)]; sh.focus = 0; }
    if (opt.solo && who.length > 1) { who = [who[Math.min(sh.focus, who.length - 1)]]; sh.focus = 0; }
    if (opt.calm) for (const a of who) if (MOVING.includes(a.action) || a.action.startsWith('walk')) a.action = 'look_around';
    if (opt.still) for (const a of who) a.action = 'talk';
    if (sh.clue) { if (sh.set) sh.set.removeFromParent(); this.clueSet(sh, L, R); }
    sh.cast = who.map((a) => {
      let key = a.spot && L.spots[a.spot] && !used.has(a.spot) ? a.spot : order.find((x) => !used.has(x)); used.add(key);
      return { a, q: this.person(a.id), key, s: L.spots[key], up: key === 'bench' ? L.benchY || 0.7 : 0 };
    });
    const one = sh.cast.length === 1 && sh.cast[0];
    if (one && !['counter', 'bench', 'dock'].includes(one.key) && !one.s[3]) one.s = [R.f(-0.35, 0.35), one.s[1]];
    if (sh.cast.length > 1 && ['close', 'medium', 'ots'].includes(sh.kind)) {   // a single: the others are just out of frame
      const f = sh.cast[Math.min(sh.focus || 0, sh.cast.length - 1)]; sh.mate = sh.cast.find((c) => c !== f); sh.cast = [f];
    }
    for (const c of sh.cast) if (c.a.action === 'walk_away') { c.far = this.reach(c, L); if (c.far > -0.3) c.a.action = 'look_around'; }
    sh.fov = { close: 36, insert: 34, wide: 44, low: 48, high: 42, top: 44 }[sh.kind] || 40;
    this.solve(sh, L, R);
  }

  /** How far back someone can walk before they meet furniture, a step or an edge. */
  reach(c, L) {
    const ray = new T.Raycaster(), solid = (o) => !o.userData.outline && !o.userData.pool && !o.material.transparent && o.material.side !== T.BackSide, was = L.root.visible; let far = 0.6;
    L.root.visible = true; L.root.updateMatrixWorld(true);
    const first = (from, d, len) => { ray.set(from, d); ray.near = 0; ray.far = len; return ray.intersectObject(L.root, true).find((h) => solid(h.object)); };
    for (let z = 0.6; z >= -1.7; z -= 0.1) {
      const x = c.s[0] * 0.4, y = L.floorY;
      const ok = [[0, 0], [0.18, 0], [-0.18, 0], [0, -0.22]].every(([dx, dz]) => { const g = first(v3(x + dx, y + 1.5, z + dz), v3(0, -1, 0), 3); return g && Math.abs(g.point.y - y) < 0.05; })
        && [0.3, 0.8, 1.4].every((h) => !first(v3(x, y + h, z), v3(0, 0, -1), 0.4));
      if (!ok) break; far = z;
    }
    L.root.visible = was; return far;
  }
  clueSet(sh, L, R) {
    const g = sh.set = new T.Group(), c = sh.clue; g.visible = false; this.scene.add(g);
    const o = (CLUES[c.name] || CLUES.question)(rng(this.spec.seed + c.name)); let flat = false;
    o.traverse((x) => { if (x.userData.flat) flat = true; if (x.userData.spin) sh.spin = x; });
    const s = bounds(o).getSize(v3());
    o.scale.multiplyScalar(0.34 / Math.max(s.x, s.y * 0.95, s.z * 0.75, 0.12)); o.updateMatrixWorld(true);
    sh.obj = group(o); sh.obj.rotation.y = SIDEWAYS[c.name] || (flat ? 0.2 : R.f(-0.32, 0.32));
    const wide = bounds(sh.obj).getSize(v3()).x; if (wide > 0.36) o.scale.multiplyScalar(0.36 / wide);   // turned side-on, a long thing must still fit the picture
    const ry = sh.obj.rotation.y; sh.obj.rotation.y = 0; const b = bounds(o); o.position.y -= b.min.y; o.position.x -= (b.min.x + b.max.x) / 2; sh.obj.rotation.y = ry; g.add(sh.obj); sh.objH = b.max.y - b.min.y;
    const turned = bounds(sh.obj), half = (turned.max.x - turned.min.x) / 2, dx = c.num ? clamp(half - 0.09, 0, 0.075) : 0; sh.obj.position.x = dx;
    sh.span = edges(sh.obj);
    const onTable = L.inside && !flat;   // on a table indoors, on this very place's ground outdoors
    if (onTable) { const t = P.table(rng(this.spec.seed + 'tb' + sh.place), { w: 1.5, d: 0.9 }); t.position.y = -0.74; g.add(t); }
    // the account's own signature: every clue gets the next numbered evidence marker
    if (c.num) {
      const m = group(mesh(new T.CylinderGeometry(0.004, 0.105, 0.19, 4), '#ffcf2e', { y: 0.095, ry: Math.PI / 4 }),
        sheet(0.1, 0.1, (q, W, H) => label(q, String(c.num), W / 2, H / 2 + 10, H * 0.95, INK), { y: 0.066, z: 0.052, rx: -0.36, transparent: 1, px: 128 }));
      m.position.set(Math.min(dx - half - 0.095, -0.17), 0, 0.09); m.rotation.y = 0.25; g.add(m); sh.mark = m; sh.markSpan = edges(m);
    }
    if (c.tag) {
      const w = clamp(0.1 + c.tag.length * 0.028, 0.24, 0.5);
      const t = group(box(w, 0.13, 0.008, '#fff6df', { mid: 1 }), sheet(w * 0.94, 0.12, (q, W, H) => label(q, c.tag, W / 2, H / 2 + 4, H * 0.62, INK, W * 0.92), { z: 0.006, transparent: 1, px: 512 }));
      t.position.set(dx, Math.max(0.36, sh.objH + 0.16), -0.1); g.add(t); sh.tag = t; sh.tagW = w;
    }
    const p = pool(0.6, '#ffe2a0', L.dark ? 0.62 : 0.34); p.position.y = 0.006; g.add(p);
    g.position.set(0, (onTable ? 0.74 : 0.02) + L.floorY, 1.7);
  }

  /** Where an actor is and what they are doing at time t. */
  state(c, sh, t, L) {
    const a = c.a, s = c.s, k = clamp((t - sh.t0) / sh.dur), dir = (sh.i + c.key.charCodeAt(0)) % 2 ? 1 : -1, other = sh.cast.find((o) => o !== c) || sh.mate;
    let x = s[0], z = s[1], ry = s[2] ?? 0; const pose = { ...a, tc: a.tc ?? sh.t0, talk: 1, seat: s[3] || 0 };
    if (s[2] === undefined && other) { const to = Math.sign(other.s[0] - x); ry = to * 0.42; pose.lookY = to * 0.22; }
    if (MOVING.includes(a.action)) {
      const v = { walk: 0.95, run: 2.1, sneak: 0.5, carry: 0.75 }[a.action], len = Math.min(v * sh.dur, a.action === 'run' ? 3.6 : 2.4);
      // with company, walk up to your own spot from outside; alone, cross the frame
      if (other) { const d = Math.sign(other.s[0] - x) || dir; x -= d * Math.min(len, 1.1) * (1 - k); ry = d * 1.05; } else { x = dir * lerp(-len / 2, len / 2, k); ry = dir * 1.05; }
      z = Math.max(z, 0.35);
    } else if (a.action === 'walk_in') {
      const T0 = Math.max(0.5, Math.min(1.1, sh.dur * 0.55)), p = smooth((t - sh.t0) / T0), from = Math.sign(x || dir) * Math.min(1.5, T0 * 1.4, L.inside ? Math.max(0.3, L.w / 2 - 0.5 - Math.abs(x)) : 9), still = smooth((p - 0.6) / 0.4);   // never through a wall
      x = lerp(x + from, x, p); ry = lerp(-Math.sign(from) * 1.1, ry, still); pose.still = still;
    } else if (a.action === 'walk_away') { z = lerp(0.6, c.far ?? -1.7, k); x *= 0.4; ry = Math.PI - 0.25 * dir; }
    if (L.sway) x += Math.sin(t * 1.3) * 0.012 * L.sway;
    if (a.face === 'away') ry = Math.PI - 0.5 * dir;
    return { x, y: L.floorY + c.up, z, ry, pose };
  }
  poseAll(sh, t, L) { for (const c of sh.cast) { const s = this.state(c, sh, t, L), q = c.q; q.root.position.set(s.x, s.y, s.z); q.root.rotation.y = s.ry; q.pose(s.pose, t); c.away = Math.abs(s.ry) > 2; } }

  // ---- camera ----
  aim(sh, t, L, o) {
    const k = clamp((t - sh.t0) / sh.dur), e = smooth(k), mv = sh.move, cam = this.cam;
    const punch = 1 + 0.035 * Math.pow(1 - clamp((t - sh.t0) / 0.28), 3);
    const dist = o.dist * (mv === 'in' ? lerp(1.07, 0.9, e) : mv === 'out' ? lerp(0.92, 1.08, e) : lerp(1.025, 0.985, k)) * punch;
    const yaw = o.yaw + (mv === 'orbit' ? lerp(-0.16, 0.16, e) : lerp(-0.025, 0.025, k)) * o.side;
    const tx = o.at.x + (o.track && sh.cast[0] ? sh.cast[0].q.root.position.x * o.track : 0) + (mv === 'pan' ? lerp(-0.3, 0.3, e) * o.side * (o.track ? 0.35 : 1) : 0);
    cam.fov = sh.fov;
    cam.position.set(tx + Math.sin(yaw) * dist + Math.sin(t * 1.7) * 0.006, L.floorY + o.y + Math.sin(t * 1.3 + 1) * 0.006, o.at.z + Math.cos(yaw) * dist);
    if (L.inside) { const lim = L.w / 2 - 0.22; cam.position.x = clamp(cam.position.x, -lim, lim); if (sh.kind !== 'top') cam.position.y = Math.min(cam.position.y, L.h - 0.2); }
    cam.lookAt(tx, L.floorY + o.at.y, o.at.z); cam.rotateX(o.tilt || 0); cam.rotateZ(o.roll || 0);
    cam.updateMatrixWorld(true); cam.updateProjectionMatrix();
  }
  solve(sh, L, R) {
    let side = R.chance(0.5) ? 1 : -1; const C = sh.cast, kind = sh.kind;
    this.poseAll(sh, sh.t0 + sh.dur * 0.5, L);
    if (kind === 'insert') {
      const flat = sh.objH < 0.1, y0 = sh.set.position.y - L.floorY;
      sh.o = { side, yaw: R.f(-0.22, 0.22), dist: (flat ? 1.5 : 1.9) * sh.wide, y: y0 + (flat ? 1.25 : R.f(0.5, 0.8)), at: v3(0, y0 + 0.12, 1.7), tilt: 0, roll: R.f(-0.03, 0.03) };
      const h = sh.tag ? sh.tag.position.y : 0.2;
      const mid = sh.set.position.y + sh.objH / 2, r = Math.max(0.1, sh.objH / 2) + 0.03;   // the label and the whole object stay clear of the captions
      this.tilt(sh, L, () => [...(sh.tag ? [[v3(0, sh.set.position.y + h, 1.6), 0.07]] : []), [v3(0, mid, 1.75), r]], sh.tag ? 0.36 : 0.44); return;
    }
    const foc = C[Math.min(sh.focus || 0, Math.max(0, C.length - 1))], walking = C.length && MOVING.includes(C[0].a.action);
    const sel = !C.length ? [] : ['close', 'medium', 'ots'].includes(kind) ? [foc] : C;
    const going = sel.length === 1 && MOVING.includes(foc.a.action) ? foc.q.root.rotation.y : 0;   // one person on the move: film from ahead of them, and pan with them
    const facing = going || (sel.length === 1 && foc.s[2]) || 0; if (facing) side = Math.sign(facing);
    const xs = sel.length ? sel.map((c) => c.q.root.position.x) : [0], lo = Math.min(...xs), hi = Math.max(...xs), cx = walking && C.length === 1 ? 0 : (lo + hi) / 2;
    const z = sel.length ? sel.reduce((s, c) => s + c.q.root.position.z, 0) / sel.length : 0;
    const need = ((hi - lo) / 2 + (kind === 'close' ? 0.42 : 0.52)) / (Math.tan(sh.fov * RAD / 2) * this.W / this.H);
    const D = { close: 2.45, medium: 3.2, wide: 5.6, low: 3.3, high: 5.2, top: 1.4, ots: 2.6 }[kind] || 4;
    const y = { close: R.f(1.3, 1.55), medium: R.f(1.2, 1.7), wide: R.f(1.5, 2.3), low: R.f(0.28, 0.45), high: R.f(3.4, 4.2), top: 5.6, ots: 1.7 }[kind] || 1.6;
    const base = { side, y, at: v3(cx, kind === 'top' ? 0.6 : 1.2, kind === 'top' ? z - 0.4 : z), track: walking && C.length === 1 ? (C[0].a.action === 'run' ? 0.88 : 0.76) : 0, roll: kind === 'low' ? R.f(-0.05, 0.05) : R.f(-0.012, 0.012) };
    const round = sel.length === 1 && foc.s[2] ? clamp(foc.s[2], -1.6, 1.6) * 0.55 : going * 0.22;  // someone sitting side-on: come round to their face
    const heads = () => C.filter((c) => !c.away).map((c) => [c.q.headWorld(), HEAD_R]);
    const yaws = { close: [0.3, -0.3, 0.1], wide: [0.24, -0.24, 0.08], low: [0.3, -0.3, 0.05], high: [0.32, -0.32, 0], ots: [0.5, -0.5, 0.3], medium: [0.4, -0.4, 0.15], top: [0.02, 0.2, -0.2] }[kind] || [0.25, -0.25, 0];
    const narrow = L.inside && L.w < 4.2, want = kind === 'close' ? 0.44 : kind === 'wide' || kind === 'high' ? 0.46 : 0.42; let best = null;
    search: for (const yw of yaws) for (const m of [1, 1.18, 1.4]) {
      sh.o = { ...base, yaw: yw * side * (narrow ? 0.35 : 1) + R.f(-0.04, 0.04) + round, dist: Math.max(D, kind === 'top' ? 0 : need) * m };
      const bad = this.tilt(sh, L, heads, want) + this.blocked(sh, L, C) * 3;
      if (!best || bad < best.bad) best = { bad, o: sh.o };
      if (bad <= 0) break search;
    }
    sh.o = best.o; sh.bad = best.bad;
  }
  /** Tilt so the heads land at `want` (share of the screen from the top) and miss all text. */
  tilt(sh, L, heads, want) {
    const zones = (this.spec.zones || []).filter((z) => z.t1 > sh.t0 && z.t0 < sh.t1), ts = [0.02, 0.3, 0.6, 0.97].map((k) => sh.t0 + sh.dur * k);
    let best = null;
    for (const w of [0, -0.04, 0.04, -0.08, 0.08, 0.13, -0.12, 0.17].map((d) => want + d)) {
      sh.o.tilt = 0; this.poseAll(sh, ts[1], L);
      const h = heads(); if (!h.length) return 0;
      for (let n = 0; n < 3; n++) { this.aim(sh, ts[1], L, sh.o); const y = h.reduce((s, [p]) => s + (1 - p.clone().project(this.cam).y) / 2, 0) / h.length; sh.o.tilt += (w - y) * this.cam.fov * RAD; }
      let bad = 0;
      for (const t of ts) {
        this.poseAll(sh, t, L); this.aim(sh, t, L, sh.o);
        for (const [p, r] of heads()) {
          const b = this.ballBox(p, r); if (b[1] < this.H * 0.02 || b[3] > this.H * 0.8) bad += 0.6; if (b[0] < -this.W * 0.03 || b[2] > this.W * 1.03) bad += 0.5;
          for (const z of zones) if (t > z.t0 - 0.1 && t < z.t1 + 0.1 && b[2] > z.box[0] && b[0] < z.box[2]) { const oy = Math.min(b[3], z.box[3] + 10) - Math.max(b[1], z.box[1] - 10); if (oy > 0) bad += oy / Math.max(1, b[3] - b[1]) + 0.05; }
        }
      }
      if (!best || bad < best.bad - 1e-6) best = { bad, tilt: sh.o.tilt };
      if (bad <= 0) break;
    }
    sh.o.tilt = best.tilt; return best.bad;
  }
  /** How much furniture stands between the camera and the actors. */
  blocked(sh, L, C) {
    const vis = L.root.visible, ray = new T.Raycaster(); let n = 0; L.root.visible = true; L.root.updateMatrixWorld(true);
    const solid = (o) => !o.userData.outline && !o.material.transparent && o.material.side !== T.BackSide;
    for (const k of [0.1, 0.9]) {
      this.poseAll(sh, sh.t0 + sh.dur * k, L); this.aim(sh, sh.t0 + sh.dur * k, L, sh.o); ray.camera = this.cam;
      for (const c of C) for (const dy of [0, -0.55]) {
        const h = c.q.headWorld(); h.y += dy; const d = h.sub(this.cam.position), len = d.length();
        ray.set(this.cam.position, d.normalize()); ray.near = 0.05; ray.far = Math.max(0.1, len - 0.35);
        if (ray.intersectObject(L.root, true).some((x) => solid(x.object))) n += dy ? 0.12 : 0.5;
      }
    }
    L.root.visible = vis; return n;
  }
  ballBox(p, r) {
    const q = p.clone().project(this.cam), px = r * this.H / (2 * p.distanceTo(this.cam.position) * Math.tan(this.cam.fov * RAD / 2)), x = (q.x + 1) / 2 * this.W, y = (1 - q.y) / 2 * this.H;
    return [x - px, y - px, x + px, y + px].map(Math.round);
  }

  cut(sh, L) {
    const old = this.cur; if (old) { if (old.set) old.set.visible = false; this.place(old.place).root.visible = false; }
    Object.values(this.cast).forEach((q) => { q.root.visible = false; q.hold(null); });
    this.cur = sh; L.root.visible = true; this.light(L);
    if (sh.checked) this.dress(sh, L); else { sh.checked = true; this.restage(sh, L); }
  }
  /** Every shot is acted out and inspected before it is filmed. A shot with anything wrong is staged another way: first another
   *  angle, then fewer people, then less walking. The first clean version is filmed. */
  restage(sh, L) {
    const k0 = sh.plan.kind, other = ['medium', 'wide', 'close', 'high'].filter((k) => k !== k0), n = sh.plan.actors.length;
    const tries = sh.clue ? [{}, { salt: 1 }, { salt: 2, wide: 1.15 }, { salt: 3, wide: 1.15 }, { salt: 4, wide: 1.3 }, { salt: 5, wide: 1.3 }, { salt: 6, wide: 1.5 }]
      : [{}, { salt: 1 }, { salt: 2 }, ...other.slice(0, 3).map((kind) => ({ kind })), ...(n > 2 ? [{ two: 1 }, ...other.map((kind) => ({ two: 1, kind }))] : []), ...(n > 1 ? [{ solo: 1 }, { solo: 1, kind: 'medium', salt: 3 }] : []),
        { calm: 1 }, { calm: 1, kind: 'medium' }, { calm: 1, solo: 1 }, { calm: 1, solo: 1, kind: 'medium', salt: 4 }, { still: 1, solo: 1, kind: 'medium', salt: 5 }, { still: 1, solo: 1, kind: 'wide', salt: 6 }, { still: 1, solo: 1, kind: 'close', salt: 7 }];
    let best = null;
    for (const opt of tries) {
      if (opt !== tries[0]) this.setup(sh, opt);
      this.dress(sh, L); const found = this.inspect(sh, L), bad = Object.keys(found).length;
      if (!best || bad < best.bad) best = { bad, opt, found };
      if (opt === tries[0] && bad) sh.first = found;
      if (!bad) break;
    }
    if (best.opt !== tries[0]) this.restaged.push(`shot ${sh.i}: ${Object.keys(sh.first).join(', ')} -> ${JSON.stringify(best.opt)}`);
    if (best.bad) { this.setup(sh, best.opt); this.dress(sh, L); this.left.push(`shot ${sh.i}: ${Object.keys(best.found).join(', ')}`); }
  }
  inspect(sh, L) {
    const found = inspect(this, sh, L); if (Object.keys(found).length) return found;
    for (sh.fill = 1; ; sh.fill += 0.25) {   // one real frame: bright enough, with a little to spare? if not, more light
      const t = sh.t0 + sh.dur * 0.6; this.light(L); this.poseAll(sh, t, L); this.aim(sh, t, L, sh.o); this.showObj(sh, t); this.r.render(this.scene, this.cam);
      const dark = picture(this, sh, 10).out; if (!dark.length || sh.fill >= 2) return Object.fromEntries(dark);
    }
  }
  /** Show the cast and give them what they hold. */
  dress(sh, L) {
    Object.values(this.cast).forEach((q) => { q.root.visible = false; q.hold(null); });
    if (sh.set) sh.set.visible = true;
    for (const c of sh.cast) {
      c.q.root.visible = true; const make = CLUES[c.a.hold]; if (!make) continue;
      const o = make(rng(this.spec.seed + c.a.hold)), s = bounds(o).getSize(v3()), g = group(o);
      g.scale.setScalar(c.a.hold === 'shovel' ? 1 : (HAND_SIZE[c.a.hold] || 0.3) / Math.max(s.x, s.y, s.z, 0.1)); c.q.hold(g, c.a.hold);
      this.fits(c, sh, L);
    }
  }
  /** Act the whole shot out before filming it. Whatever would sink into its holder or leave the hand is left out of the shot. */
  fits(c, sh, L) {
    for (let t = sh.t0; t < sh.t1; t += 0.1) {
      this.poseAll(sh, t, L); const [what, sink, gap] = c.q.grasp();
      if (sink <= SINK_MAX && gap <= GAP_MAX) continue;
      this.putDown.push(`${what} (${c.a.role}, ${c.a.action})`); c.q.hold(null); c.a.hold = null;
      if (['read', 'write'].includes(c.a.action)) c.a.action = 'think'; else if (['phone', 'dig', 'carry', 'hold'].includes(c.a.action)) c.a.action = 'stand'; // no empty-handed miming
      return;
    }
  }
  draw(t) {
    const sh = this.shots.find((s) => t >= s.t0 && t < s.t1) || this.shots.at(-1);
    this.prepare(sh); const L = this.place(sh.place);
    if (this.cur !== sh) this.cut(sh, L);
    L.anim.forEach((f) => f(t));
    L.flames.forEach((f) => f.scale.set(1 + Math.sin(t * 13) * 0.08, 1 + Math.sin(t * 17 + 1) * 0.16, 1));
    L.sirens.forEach((s) => { s.visible = Math.floor(t * 4) % 2 === 0; });
    this.weather(L.weather, t, L); this.poseAll(sh, t, L); this.aim(sh, t, L, sh.o);
    this.showObj(sh, t);
    this.r.render(this.scene, this.cam);
    return sh;
  }
  /** A close-up's object drops into place and its label pops up. */
  showObj(sh, t) {
    if (!sh.obj) return;
    const u = t - sh.t0; sh.obj.scale.setScalar(pop(u / 0.3 + 0.55)); sh.obj.position.y = Math.max(0, 1 - u / 0.22) * 0.05;
    if (sh.spin) sh.spin.rotation.y = t * 1.6;
    if (sh.tag) { sh.tag.scale.setScalar(clamp(u / 0.2, 0.01, 1)); sh.tag.quaternion.copy(this.cam.quaternion); }
  }
  boxes(sh) {
    const out = [];
    for (const c of sh.cast) if (!c.away) { const b = this.ballBox(c.q.headWorld(), 0.27); if (b[2] > 0 && b[0] < this.W && b[3] > 0 && b[1] < this.H) out.push([c.a.role + ' face', b]); }
    if (sh.tag) { const p = sh.tag.getWorldPosition(v3()), b = this.ballBox(p, sh.tagW / 2), y = (b[1] + b[3]) / 2, h = (b[2] - b[0]) * 0.065 / sh.tagW; out.push([`the '${sh.clue.tag}' pop-up`, [b[0], y - h, b[2], y + h].map(Math.round)]); }
    return out;
  }
  async jpeg(q = 0.93) {
    const b = await new Promise((r) => this.canvas.toBlob(r, 'image/jpeg', q)), u = new Uint8Array(await b.arrayBuffer()); let s = '';
    for (let i = 0; i < u.length; i += 32768) s += String.fromCharCode.apply(null, u.subarray(i, i + 32768));
    return btoa(s);
  }
  /** What is wrong with the frame just drawn: the gate reads this. Framing every 0.1 s, brightness every 0.5 s, jerks on every frame. */
  wrong(sh, t, i, fps) {
    const now = tips(sh), out = this.was && this.was.sh === sh ? jumps(sh, this.was.now, now, 1 / fps) : []; this.was = { sh, now };
    if (i % Math.max(1, Math.round(fps / 10)) === 0) out.push(...measure(this, sh, this.place(sh.place), t));
    if (i % Math.max(1, Math.round(fps / 2)) === 0) out.push(...picture(this, sh).out);
    return out;
  }
  async frames(from, n, fps, q) { const out = []; for (let i = from; i < from + n; i++) { const t = i / fps, sh = this.draw(t); out.push({ i, t, jpg: await this.jpeg(q), wrong: this.wrong(sh, t, i, fps), boxes: this.boxes(sh), held: sh.cast.filter((c) => c.q.held && c.q.held.visible).map((c) => c.q.grasp()) }); } return out; }
  async still(t, q) { const sh = this.draw(t); return { jpg: await this.jpeg(q), boxes: this.boxes(sh), bad: sh.bad || 0 }; }
}
