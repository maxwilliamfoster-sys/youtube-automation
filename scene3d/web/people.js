// Characters: round cream heads with drawn faces, bean bodies, ink limbs with real elbows and
// knees. Each person keeps one look for the whole video (seeded by case + cast id).
import { T, INK, rng, clamp, smooth, lerp, mix, mesh, box, cyl, ball, group, toon, canvasTex, mapped } from './core.js';

const CREAM = '#fff6e6';
const HAIRS = ['#3b2a20', '#6b4226', '#1f1a24', '#a8642e', '#d8b25c', '#8a3f24'], DARK_HAIRS = ['#3b2a20', '#2a1e1a', '#1f1a24'];
const SHIRTS = ['#d9573f', '#2f7fb8', '#3f9a6a', '#e0a02e', '#8a5ac9', '#2f9da3', '#c85a8f', '#e8763a', '#5a6fb0', '#b0483a'];
const TROUSERS = ['#2f3a5c', '#4a3a34', '#3a4a44', '#5a5264', '#27304a'];

export const ROLES = {
  man: {}, woman: { f: 1 }, elder_man: { old: 1 }, elder_woman: { f: 1, old: 1 },
  police: { shirt: '#24355e', legs: '#1c2744', hat: 'cap', badge: 1 },
  policewoman: { f: 1, shirt: '#24355e', legs: '#1c2744', hat: 'cap', badge: 1 },
  detective: { shirt: '#b98a54', coat: 1, legs: '#3a3440', hat: 'trilby', tie: '#8a2f2f' },
  judge: { shirt: '#a3262e', robe: 1, hat: 'wig' },
  lawyer: { shirt: '#23222e', robe: 1, tie: '#f4f0e4', hat: 'wig' },
  scientist: { shirt: '#f2f5f7', coat: 1, legs: '#4a5a6a', glasses: 1 },
  reporter: { shirt: '#c9a227', coat: 1, legs: '#3a3a4a', mic: 1 },
  shopkeeper: { apron: '#3f7a5a' },
  worker: { shirt: '#f08a24', legs: '#2f3f5c', hat: 'hard', vest: 1 },
  farmer: { shirt: '#7a8a4a', legs: '#4a4a34', hat: 'flat' },
  nurse: { f: 1, shirt: '#4aa0c0', legs: '#4aa0c0' },
  soldier: { shirt: '#6a7348', legs: '#565c3c', hat: 'beret' },
  sailor: { shirt: '#27406e', legs: '#e8e8e8', hat: 'beanie' },
  priest: { shirt: '#2e2b3a', legs: '#2a2734', collar: 1 },
  clerk: { shirt: '#e8e0d0', tie: '#2f5f8a', legs: '#3a3a4a', glasses: 1 },
  shadow: { shirt: '#17142a', legs: '#17142a', head: '#17142a', shadow: 1, hat: 'trilby', hatColor: '#0f0d1e' },
  convict: { shirt: '#e8742a', legs: '#e8742a' },
};

// Court dress is British: elsewhere a judge has a plain black robe and a lawyer a dark suit.
const ABROAD = {
  judge: { shirt: '#23222e', robe: 1, old: 1 },
  lawyer: { shirt: '#2f3650', coat: 1, legs: '#27304a', tie: '#8a2f2f' },
};

// ---------- faces ----------
const faces = new Map();
function faceTex(style, mood, mouth, blink, look) {
  const key = [style.id, mood, mouth, blink, look].join('|');
  if (faces.has(key)) return faces.get(key);
  const t = canvasTex(256, 256, (g) => {
    const ink = style.shadow ? '#f5efff' : INK, ex = 46, ey = 116, lx = look * 9;
    g.lineCap = 'round'; g.strokeStyle = ink; g.fillStyle = ink;
    for (const s of [-1, 1]) {
      const x = 128 + s * ex + lx;
      if (blink || mood === 'happy' && mouth === 0 && false) { g.lineWidth = 8; g.beginPath(); g.arc(x, ey - 4, 15, 0.35, Math.PI - 0.35); g.stroke(); }
      else if (mood === 'shocked') { g.fillStyle = '#ffffff'; g.lineWidth = 7; g.beginPath(); g.arc(x, ey, 23, 0, 7); g.fill(); g.stroke(); g.fillStyle = ink; g.beginPath(); g.arc(x + lx * 0.4, ey, 8, 0, 7); g.fill(); }
      else if (mood === 'sly') { g.beginPath(); g.ellipse(x, ey + 2, 15, 12, 0, 0, Math.PI); g.fill(); g.lineWidth = 8; g.beginPath(); g.moveTo(x - 20, ey); g.lineTo(x + 20, ey); g.stroke(); }
      else { g.beginPath(); g.ellipse(x, ey, 11, 15, 0, 0, 7); g.fill(); g.fillStyle = style.shadow ? '#17142a' : '#fff'; g.beginPath(); g.arc(x + 3, ey - 6, 4, 0, 7); g.fill(); g.fillStyle = ink; }
      if (!style.shadow) {
        g.lineWidth = 9; g.beginPath();
        const by = ey - 38, tilt = { angry: 11, sad: -11, worried: -13, shocked: -4, thinking: s > 0 ? -12 : 5, sly: 7 }[mood] || 0, up = mood === 'shocked' ? -12 : 0;
        g.moveTo(x - s * 17, by + tilt * 0.9 + up); g.quadraticCurveTo(x, by - 7 + up, x + s * 19, by - tilt * 0.9 + up); g.stroke();
      }
      if (style.old) { g.lineWidth = 4; g.globalAlpha = 0.5; g.beginPath(); g.arc(x, ey + 8, 24, 0.7, 2.2); g.stroke(); g.globalAlpha = 1; }
      if (style.f && !style.shadow && !blink) { g.lineWidth = 5; for (const k of [0, 1]) { g.beginPath(); g.moveTo(x + s * 11, ey - 7 + k * 6); g.lineTo(x + s * (22 - k * 2), ey - 13 + k * 8); g.stroke(); } }
      if (style.glasses) { g.lineWidth = 7; g.beginPath(); g.roundRect(x - 28, ey - 24, 56, 48, 19); g.stroke(); }
    }
    if (style.glasses) { g.lineWidth = 6; g.beginPath(); g.moveTo(110 + lx, ey - 4); g.lineTo(146 + lx, ey - 4); g.stroke(); }
    if (style.shadow) return;
    // a full beard round the mouth looked like one huge open grin: a moustache and a chin tuft never can
    if (style.beard) { g.fillStyle = style.hair; g.beginPath(); g.moveTo(94 + lx, 214); g.quadraticCurveTo(128 + lx, 206, 162 + lx, 214); g.quadraticCurveTo(156 + lx, 248, 128 + lx, 250); g.quadraticCurveTo(100 + lx, 248, 94 + lx, 214); g.fill(); g.fillStyle = ink; }
    if (style.tash || style.beard) { g.fillStyle = style.hair; g.beginPath(); g.ellipse(108 + lx, 160, 26, 10, -0.18, 0, 7); g.ellipse(148 + lx, 160, 26, 10, 0.18, 0, 7); g.fill(); g.fillStyle = ink; }
    if (mood === 'happy' || mood === 'worried' && style.f) { g.fillStyle = 'rgba(240,120,110,.35)'; for (const s of [-1, 1]) { g.beginPath(); g.ellipse(128 + s * 74 + lx, 156, 15, 9, 0, 0, 7); g.fill(); } g.fillStyle = ink; }
    const mx = 128 + lx, my = 182;
    g.lineWidth = 9;
    if (mouth > 0) {
      g.fillStyle = '#5a1f2c'; g.beginPath(); g.ellipse(mx, my, 15 + mouth * 6, 5 + mouth * 7, 0, 0, 7); g.fill(); g.lineWidth = 7; g.stroke();
      if (mouth > 1) { g.fillStyle = '#fff'; g.fillRect(mx - 11, my - 4 - mouth * 5, 22, 7); }
    } else if (mood === 'happy') { g.beginPath(); g.arc(mx, my - 18, 28, 0.35, Math.PI - 0.35); g.stroke(); }
    else if (mood === 'sad' || mood === 'worried') { g.beginPath(); g.arc(mx, my + 20, 23, Math.PI + 0.5, -0.5); g.stroke(); }
    else if (mood === 'shocked') { g.fillStyle = '#5a1f2c'; g.beginPath(); g.ellipse(mx, my + 2, 13, 18, 0, 0, 7); g.fill(); g.lineWidth = 7; g.stroke(); }
    else if (mood === 'sly') { g.beginPath(); g.moveTo(mx - 22, my + 3); g.quadraticCurveTo(mx + 6, my + 8, mx + 26, my - 9); g.stroke(); }
    else if (mood === 'angry') { g.beginPath(); g.moveTo(mx - 22, my + 4); g.lineTo(mx + 22, my + 4); g.stroke(); }
    else if (mood === 'thinking') { g.beginPath(); g.moveTo(mx - 8, my + 2); g.lineTo(mx + 20, my - 3); g.stroke(); }
    else { g.beginPath(); g.moveTo(mx - 17, my); g.quadraticCurveTo(mx, my + 5, mx + 17, my); g.stroke(); }
  }, false);
  faces.set(key, t);
  return t;
}

// ---------- hats and hair ----------
const HR = 0.3; // head radius
function hat(kind, color) {
  const g = new T.Group();
  if (kind === 'cap') {
    g.add(cyl(0.355, 0.335, 0.12, '#1c2744', { y: 0.12, seg: 24 }), cyl(0.334, 0.336, 0.075, '#e8e4da', { y: 0.055, seg: 24 }), cyl(0.35, 0.36, 0.03, '#24355e', { y: 0.235, seg: 24 }));
    const peak = cyl(0.27, 0.3, 0.025, '#12101e', { y: 0.05, z: 0.13 }); peak.rotation.x = 0.22; g.add(peak);
    g.add(ball(0.042, '#f0c040', { y: 0.16, z: 0.31, line: 0.6 }));
  } else if (kind === 'trilby') {
    g.add(cyl(0.4, 0.42, 0.03, color || '#6b4a30', { y: 0.08, seg: 24 }), cyl(0.21, 0.27, 0.2, color || '#6b4a30', { y: 0.1 }), cyl(0.275, 0.28, 0.055, INK, { y: 0.11, line: 0 }));
  } else if (kind === 'wig') {
    for (const s of [-1, 1]) for (let i = 0; i < 4; i++) g.add(cyl(0.07, 0.07, 0.13, '#efe9dc', { x: s * 0.275, y: 0.06 - i * 0.12, z: -0.04, rx: Math.PI / 2, mid: 1, line: 0.7 }));
    g.add(ball(0.33, '#efe9dc', { y: 0.02, z: -0.05, sy: 0.92 }));
  } else if (kind === 'hard') { const b = mesh(new T.SphereGeometry(0.352, 24, 12, 0, 6.2832, 0, Math.PI / 2), '#f5c518', { y: 0.08, double: true }); b.scale.y = 0.84; // a dome: a whole ball hung over the eyes
    g.add(b, cyl(0.42, 0.42, 0.03, '#f5c518', { y: 0.08, seg: 24 })); }
  else if (kind === 'flat') { const b = ball(0.36, '#6a6250', { y: 0.175, sy: 0.5, z: 0.0 }); g.add(b); const pk = cyl(0.2, 0.24, 0.03, '#575042', { y: 0.115, z: 0.22 }); g.add(pk); }
  else if (kind === 'beret') { const b = ball(0.35, '#3a4a30', { y: 0.16, x: 0.04, sy: 0.45 }); b.rotation.z = -0.22; g.add(b, ball(0.035, '#f0c040', { x: -0.13, y: 0.17, z: 0.27, line: 0.5 })); }
  else if (kind === 'beanie') { // a dome from the fold upwards, so nothing hangs over the eyes
    const dome = mesh(new T.SphereGeometry(0.345, 24, 12, 0, 6.2832, 0, Math.PI / 2), color || '#b0483a', { y: 0.07, double: true }); dome.scale.y = 0.86;
    g.add(dome, cyl(0.35, 0.352, 0.09, mix(color || '#b0483a', INK, 0.25), { y: 0.05, seg: 24 }));
  }
  return g;
}
function cap(color, tilt, lift, len = 1.75) { // hair shell over the skull
  const m = mesh(new T.SphereGeometry(HR * 1.07, 24, 14, 0, 6.2832, 0, len), color, { y: lift, double: true, line: 0.8 });
  m.rotation.x = tilt;
  return m;
}
function hair(st, R, hatOn) {
  const g = new T.Group(), c = st.hair;
  if (st.hairStyle === 'bald') { if (!hatOn) for (const s of [-1, 1]) g.add(ball(0.09, c, { x: s * 0.27, y: 0.02, z: -0.06, line: 0.7 })); return g; }
  g.add(cap(c, -0.62, 0.012, hatOn ? 1.5 : 1.42));
  if (st.hairStyle === 'long') { const b = ball(0.33, c, { y: -0.08, z: -0.2, sy: 1.12, sz: 0.5, sx: 1.02 }); g.add(b); for (const s of [-1, 1]) g.add(ball(0.09, c, { x: s * 0.29, y: -0.14, z: 0.03, sy: 2.5, line: 0.8 })); }
  if (st.hairStyle === 'bob') for (const s of [-1, 1]) g.add(ball(0.12, c, { x: s * 0.26, y: -0.06, z: -0.02, sy: 1.6, line: 0.8 }));
  if (st.hairStyle === 'bun') g.add(ball(0.13, c, { y: 0.32, z: -0.14 }));
  if (st.hairStyle === 'pony') g.add(ball(0.11, c, { y: 0.02, z: -0.4, sy: 2.1 }));
  // swept locks, all leaning one way: a fan of spikes on a blond head looked like a crown
  if (st.hairStyle === 'tuft' && !hatOn) for (let i = 0; i < 4; i++) { const s = ball(0.085, c, { x: -0.13 + i * 0.085, y: 0.265 - Math.abs(i - 1.2) * 0.018, z: 0.1, seg: 12, seg2: 8, line: 0.7 }); s.scale.set(0.62, 1.15, 0.8); s.rotation.set(0.5, 0, -0.75); g.add(s); }
  if (st.hairStyle === 'side' && !hatOn) { const s = ball(0.16, c, { x: 0.07, y: 0.25, z: 0.13, sy: 0.55, sx: 1.5 }); s.rotation.z = -0.25; g.add(s); }
  return g;
}

// ---------- limbs ----------
const UNIT = new T.CylinderGeometry(1, 1, 1, 10);
class Limb {
  constructor(parent, r, l1, l2, c1, c2, end) {
    this.l1 = l1; this.l2 = l2;
    this.a = mesh(UNIT, c1, { line: 0.75 }); this.b = mesh(UNIT, c2, { line: 0.75 });
    this.j = ball(r * 1.16, c1, { line: 0.7, seg: 10, seg2: 8 }); this.r = r; this.end = end;
    parent.add(this.a, this.b, this.j, end);
  }
  bone(m, p, q) {
    const d = new T.Vector3().subVectors(q, p), L = Math.max(d.length(), 1e-4);
    m.position.addVectors(p, q).multiplyScalar(0.5); m.scale.set(this.r, L, this.r);
    m.quaternion.setFromUnitVectors(new T.Vector3(0, 1, 0), d.divideScalar(L));
  }
  solve(p, q, bend) { // two-bone reach from p to q, elbow pushed towards `bend`
    const d = new T.Vector3().subVectors(q, p); let L = d.length(); const max = (this.l1 + this.l2) * 0.995;
    if (L > max) { d.multiplyScalar(max / L); L = max; q = p.clone().add(d); }
    const n = d.clone().normalize(), a = (this.l1 ** 2 - this.l2 ** 2 + L * L) / (2 * L), h = Math.sqrt(Math.max(0, this.l1 ** 2 - a * a));
    const side = bend.clone().addScaledVector(n, -bend.dot(n)).normalize(), k = p.clone().addScaledVector(n, a).addScaledVector(side, h);
    this.bone(this.a, p, k); this.bone(this.b, k, q); this.j.position.copy(k); this.end.position.copy(q);
    this.tip = q.clone(); this.dir = q.clone().sub(k).normalize();
  }
}

const V = (x, y, z) => new T.Vector3(x, y, z);
let nextStyle = 0;
const HANGS = new Set(['bag', 'suitcase', 'backpack']), LOW = new Set(['hold', 'talk', 'think', 'nod', 'knock', 'slam', 'sneak']);

export class Person {
  constructor(role, seed, region) {
    const d = (region === 'uk' ? null : ABROAD[role]) || ROLES[role] || {}, R = rng('person' + seed);
    this.role = role; this.R = R; this.phase = R.f(0, 10);
    const st = this.st = {
      id: nextStyle++, f: !!d.f, old: !!d.old, shadow: !!d.shadow, glasses: d.glasses || R.chance(d.old ? 0.6 : 0.16),
      hair: d.old ? R.pick(['#d9d6d0', '#b8b4b0', '#eeeae2']) : R.pick(region === 'warm' ? DARK_HAIRS : HAIRS),
      hairStyle: d.f ? (d.old ? R.pick(['bun', 'bob']) : R.pick(['long', 'bob', 'bun', 'pony'])) : d.old ? R.pick(['bald', 'side']) : d.collar ? 'side' : R.pick(['tuft', 'side', 'side', 'tuft']),
    };
    if (!st.f && !st.shadow && role !== 'judge') { const k = R(); st.beard = k < 0.16; st.tash = !st.beard && k < (d.old ? 0.6 : 0.34); }
    if (st.shadow) st.glasses = false;
    const shirt = d.shirt || R.pick(SHIRTS), legs = d.legs || R.pick(TROUSERS), headC = d.head || CREAM, tall = R.f(0.95, 1.07);
    this.root = new T.Group(); this.root.scale.setScalar(tall);
    this.hips = new T.Group(); this.root.add(this.hips);
    // body: one bean; coats and robes are longer beans
    const L = d.robe ? 0.95 : d.coat ? 0.74 : 0.6, pts = [];
    for (let i = 0; i <= 14; i++) { const k = i / 14, y = k * L; const flare = d.robe ? lerp(0.27, 0.17, k) : d.coat ? lerp(0.235, 0.17, k) : lerp(0.2, 0.165, k); pts.push(new T.Vector2(Math.max(0.001, flare * Math.pow(Math.sin(Math.min(1, k * 5 + 0.12) * Math.PI / 2), 0.7) * Math.pow(Math.cos(clamp((k - 0.72) / 0.28) * Math.PI / 2), 0.62)), y)); }
    this.top = 1.12; this.bodyBase = this.top - L; this.wide = (d.robe ? 0.27 : d.coat ? 0.235 : 0.2) + 0.015;
    this.body = new T.Group(); this.body.position.y = 0.5; this.hips.add(this.body);
    const torso = mesh(new T.LatheGeometry(pts, 22), shirt, { y: this.bodyBase - 0.5 }); this.body.add(torso);
    if (!d.robe && !d.coat && !st.shadow) this.body.add(cyl(0.195, 0.19, 0.12, legs, { y: 0.03, seg: 22, line: 0.8 }));
    const fz = d.coat || d.robe ? 0.215 : 0.185;
    if (d.badge) this.body.add(ball(0.035, '#f0c040', { x: 0.085, y: 0.4, z: 0.165, line: 0.5 }), box(0.05, 0.09, 0.03, INK, { x: -0.09, y: 0.33, z: 0.17, line: 0.4 }), cyl(0.2, 0.2, 0.05, '#12101e', { y: 0.12, seg: 22, line: 0.4 }));
    if (d.tie) { const t = box(0.05, 0.24, 0.02, d.tie, { y: 0.24, z: fz - 0.03, line: 0.5 }); t.rotation.x = -0.12; this.body.add(t); }
    if (d.coat) { for (const s of [-1, 1]) { const l = box(0.075, 0.2, 0.02, mix(shirt, '#ffffff', 0.18), { x: s * 0.06, y: 0.34, z: fz - 0.045, line: 0.4 }); l.rotation.z = s * -0.32; l.rotation.x = -0.15; this.body.add(l); } for (let i = 0; i < 2; i++) this.body.add(ball(0.018, INK, { x: 0.03, y: 0.18 - i * 0.12, z: fz + 0.005 + i * 0.008, line: 0 })); }
    if (d.collar) this.body.add(cyl(0.128, 0.14, 0.05, '#2e2b3a', { y: 0.525, seg: 22, line: 0.6 }), box(0.075, 0.06, 0.02, '#ffffff', { y: 0.505, z: 0.158, line: 0.4 }));
    if (d.apron) this.body.add(box(0.25, 0.36, 0.03, d.apron, { y: 0.02, z: 0.18, line: 0.6 }));
    if (d.vest) for (const y of [0.2, 0.33]) this.body.add(cyl(0.205, 0.205, 0.035, '#f4f4d0', { y, seg: 22, line: 0, glow: 0.25 }));
    if (!d.shirt && R.chance(0.35)) for (let i = 0; i < 2; i++) this.body.add(cyl(0.196 - i * 0.006, 0.197 - i * 0.006, 0.05, mix(shirt, '#ffffff', 0.55), { y: 0.2 + i * 0.13, seg: 22, line: 0 }));
    // head
    this.head = new T.Group(); this.head.position.y = this.top - 0.5 + HR * 0.86; this.body.add(this.head);
    const skull = ball(HR, headC, { seg: 28, seg2: 18 }); skull.scale.set(1.04, 0.98, 0.98); this.head.add(skull);
    const a = 1.02;
    this.faceMat = new T.MeshToonMaterial({ transparent: true, gradientMap: toon('#fff').gradientMap });
    if (st.shadow) { this.faceMat.emissive = new T.Color('#ffffff'); }
    this.face = new T.Mesh(new T.SphereGeometry(HR * 1.025, 24, 18, Math.PI / 2 - a, 2 * a, Math.PI / 2 - a, 2 * a), this.faceMat);
    this.face.scale.set(1.04, 0.98, 0.99); this.face.renderOrder = 2; this.head.add(this.face);
    const hatOn = d.hat || (!st.f && !d.shirt && R.chance(0.1) && region !== 'warm' ? 'beanie' : null);
    if (!st.shadow && hatOn !== 'wig') this.head.add(hair(st, R, !!hatOn));
    if (hatOn) { const h = hat(hatOn, d.hatColor || (hatOn === 'beanie' ? R.pick(SHIRTS) : null)); h.position.y = hatOn === 'wig' ? 0 : 0.085; h.rotation.x = hatOn === 'wig' ? 0 : -0.06; this.head.add(h); }
    // limbs
    const limbC = st.shadow ? '#17142a' : INK, hand = () => ball(0.055, st.shadow ? '#17142a' : CREAM, { line: 0.8, seg: 12, seg2: 8 });
    const shoe = () => { const s = ball(0.075, st.shadow ? '#17142a' : '#2a2230', { sz: 1.5, sy: 0.62, line: 0.8, seg: 12, seg2: 8 }); const g = new T.Group(); s.position.set(0, 0.015, 0.035); g.add(s); return g; };
    const sleeve = st.shadow ? limbC : shirt;
    this.arms = [-1, 1].map(() => new Limb(this.root, 0.034, 0.27, 0.27, sleeve, sleeve, hand()));
    this.legs = [-1, 1].map(() => new Limb(this.root, 0.034, 0.27, 0.27, st.shadow || d.robe ? limbC : legs, st.shadow || d.robe ? limbC : legs, shoe()));
    this.grip = new T.Group(); this.root.add(this.grip);
    if (d.mic) this.mic = group(cyl(0.02, 0.025, 0.16, '#2a2a34', { line: 0.6 }), ball(0.05, '#5a5a68', { y: 0.19, line: 0.7 }));
    this.pen = group(cyl(0.011, 0.011, 0.13, '#2f5fc0', { line: 0.5, seg: 8 }), cyl(0.011, 0.002, 0.03, INK, { y: -0.03, line: 0, seg: 8 })); this.pen.rotation.set(0.5, 0, -0.45); this.pen.visible = false; this.root.add(this.pen);
    this.root.traverse((o) => { o.frustumCulled = false; });
  }

  hold(obj, name = '') {
    this.grip.clear(); this.held = obj; this.heldName = name; this.pts = [];
    if (!obj) return;
    // points all over the object's box, in the hand's own space: none of them may be inside the body
    this.grip.add(obj); this.grip.updateMatrixWorld(true);
    const inv = this.grip.matrixWorld.clone().invert(), box = this.box = new T.Box3(), q = new T.Vector3();
    obj.traverse((m) => { const p = m.isMesh && m.geometry.attributes.position; if (p) for (let i = 0; i < p.count; i++) box.expandByPoint(q.set(p.getX(i), p.getY(i), p.getZ(i)).applyMatrix4(m.matrixWorld).applyMatrix4(inv)); });
    const at = (k, a) => lerp(box.min[a], box.max[a], k / 4);
    for (let i = 0; i <= 4; i++) for (let j = 0; j <= 4; j++) for (const e of [0, 4]) this.pts.push(V(at(i, 'x'), at(j, 'y'), at(e, 'z')), V(at(e, 'x'), at(i, 'y'), at(j, 'z')), V(at(i, 'x'), at(e, 'y'), at(j, 'z')));
  }
  /** How deep the held object is inside the body, head or legs (metres), if it were moved by `by`. */
  sink(by = V(0, 0, 0)) {
    if (!this.held || !this.held.visible) return 0;
    this.root.updateMatrixWorld(true);
    const ear = this.heldName === 'phone' || this.heldName === 'handset', toBody = this.body.matrixWorld.clone().invert().multiply(this.root.matrixWorld), toHead = this.head.matrixWorld.clone().invert().multiply(this.root.matrixWorld);
    let deep = 0;
    for (const p0 of this.pts) {
      const p = p0.clone().applyQuaternion(this.grip.quaternion).add(this.grip.position).add(by), b = p.clone().applyMatrix4(toBody), h = p.clone().applyMatrix4(toHead);
      if (b.y > this.bodyBase - 0.5 && b.y < 0.58) deep = Math.max(deep, lerp(this.wide, 0.18, clamp((b.y - this.bodyBase + 0.5) / (1.08 - this.bodyBase))) - Math.hypot(b.x, b.z));
      if (!ear) deep = Math.max(deep, 0.315 - h.length());
      if (p.y < this.bodyBase + this.hips.position.y) deep = Math.max(deep, 0.15 - Math.hypot(p.x, p.z));
    }
    return deep;
  }
  /** [what is held, how deep it is in the body, how far the hand is from it] in metres: the gate reads this on every frame. */
  grasp() { return [this.heldName, this.sink(), this.reach || 0]; }
  /** The shortest move, away from the body, that gets the held object clear of it. */
  clear() {
    if (this.sink() <= 0) return V(0, 0, 0);
    const c = this.box.getCenter(V(0, 0, 0)).applyQuaternion(this.grip.quaternion).add(this.grip.position), dir = V(c.x, 0, Math.max(c.z, 0.06)).normalize();
    let lo = 0, hi = 0.6;
    for (let i = 0; i < 9; i++) { const m = (lo + hi) / 2; if (this.sink(dir.clone().multiplyScalar(m)) > 0) lo = m; else hi = m; }
    return dir.multiplyScalar(hi + 0.012);
  }
  /** Put the held object where this action needs it, clear of the body, and bring the hands to it. */
  take(act, hands, grip, on, hipY) {
    if (HANGS.has(this.heldName) && !['read', 'write', 'carry', 'walk', 'walk_in', 'walk_away', 'run'].includes(act)) hands[grip].set((grip ? 1 : -1) * 0.29, 0.6 + hipY, 0.05); // a bag stays down at the side
    if (this.heldName === 'parcel' && act !== 'dig') act = 'carry';             // a box always takes two hands
    const arm = act === 'think' ? 0 : grip, sh = this.root.worldToLocal(this.body.localToWorld(V(arm ? 0.155 : -0.155, 0.44, 0.01)));
    hands[arm].sub(sh).clampLength(0, 0.47).add(sh);                           // never put it where the arm cannot follow
    const g = this.grip, bx = this.box, w = (bx.max.x - bx.min.x) / 2, tall = bx.max.y - bx.min.y;
    this.held.visible = act !== 'head_hands' && act !== 'arms_crossed';       // both hands are busy
    this.both = act === 'read' || act === 'write' || act === 'carry' || act === 'dig'; g.rotation.set(0, 0, 0);
    if (act === 'read') { g.position.set(0, 0.62 + 0.08 * on + hipY, 0.33); g.rotation.x = 0.5; }              // top leans away: the pages face the reader, the cover faces us
    else if (act === 'write') { g.position.set(0, 0.78 + 0.06 * on + hipY, 0.36); g.rotation.x = 1.15; }      // nearly flat, like on a clipboard
    else if (act === 'carry') g.position.set(0, 0.8 + hipY, 0.34);
    else if (act === 'dig') { g.quaternion.setFromUnitVectors(V(0, 1, 0), hands[0].clone().sub(hands[1]).normalize()); g.position.copy(hands[1]); } // the handle runs through both hands
    else { g.position.copy(hands[arm]); g.position.y += HANGS.has(this.heldName) ? 0.02 - tall : 0.05; } // think: the other hand is at the chin; bags hang from their handle
    const from = g.position.clone();
    if (act === 'phone' && (this.heldName === 'phone' || this.heldName === 'handset')) {
      const deep = (bx.max.z - bx.min.z) / 2, side = /long|bob/.test(this.st.hairStyle) ? 0.385 : this.role === 'judge' || this.role === 'lawyer' ? 0.355 : 0.33;
      const ear = this.root.worldToLocal(this.head.localToWorld(V(-(side + deep), -0.05 - (bx.min.y + bx.max.y) / 2, 0.03)));
      const turn = this.root.quaternion.clone().invert().multiply(this.head.getWorldQuaternion(new T.Quaternion())).multiply(new T.Quaternion().setFromAxisAngle(V(0, 1, 0), Math.PI / 2));
      g.position.lerp(ear, on); g.quaternion.slerp(turn, on); g.position.add(this.clear());
      hands[0].copy(V(0, bx.min.y + tall * 0.3, -deep - 0.02).applyQuaternion(g.quaternion).add(g.position)); return;
    }
    if (LOW.has(act)) g.position.y = Math.min(g.position.y, 0.99 + hipY - bx.max.y);                   // below the chin, so it never covers the mouth
    g.position.add(this.clear());
    const by = g.position.clone().sub(from);
    if (act === 'dig') { hands.forEach((h) => h.add(by)); return; }
    if (!this.both) { hands[arm].add(by); return; }
    const side = Math.min(w + 0.02, 0.24), mid = V(0, tall * 0.42, 0).applyQuaternion(g.quaternion).add(g.position), to = [V(-side, mid.y, mid.z), V(side, mid.y, mid.z)];
    if (act === 'write') to[1].add(hands[1].clone().sub(V(0.1, 0.9 + hipY, 0.34))).add(V(-side * 0.6, 0.05, 0.02));  // the pen hand moves over the page
    if (act === 'carry') to.forEach((v) => { v.y = g.position.y + tall * 0.25; });
    hands.forEach((h, i) => h.copy(to[i]));
  }

  /** Pose at time t. a: {action, mood, before, tc (cue time), talk (0-1), dist, seat} */
  pose(a, t) {
    const T0 = a.tc ?? 0, since = t - T0, on = smooth(since / 0.35), ph = this.phase, act = a.action || 'stand';
    let mood = since < 0 && a.before ? a.before : (a.mood || 'neutral');
    const bob = Math.sin(t * 2.1 + ph) * 0.008, W = Math.sin(t * 9), root = this.root;
    let hipY = 0, lean = Math.sin(t * 0.9 + ph) * 0.02, tilt = 0, headY = Math.sin(t * 0.6 + ph) * 0.16, headX = 0, headZ = Math.sin(t * 0.8 + ph) * 0.03, talk = 0;
    const rest = (s) => V(s * 0.27, 0.6 + bob, 0.05 + Math.sin(t * 1.3 + ph + s) * 0.012);
    const hands = [rest(-1), rest(1)], feet = [V(-0.1, 0.03, 0), V(0.1, 0.03, 0)];
    const goal = (i, v, k = on) => hands[i].lerp(v, k);
    const walking = (sp = 1) => { const w = t * 8.2 * sp; hipY = Math.abs(Math.cos(w)) * 0.035; for (const i of [0, 1]) { const s = Math.sin(w + i * Math.PI); feet[i].z = s * 0.24 * sp; feet[i].y = 0.03 + Math.max(0, Math.cos(w + i * Math.PI)) * 0.1; hands[i].set((i ? 1 : -1) * 0.25, 0.66 + Math.abs(s) * 0.05, -s * 0.22 * sp); } tilt = 0.09 * sp; headY = 0; lean = Math.sin(w) * 0.035; };
    let grip = 1; // which hand carries the prop
    switch (act) {
      case 'walk': case 'walk_away': walking(1); break;
      case 'walk_in': { const s = a.still || 0, y = headY, l = lean; walking(1); hands.forEach((h, i) => h.lerp(rest(i ? 1 : -1), s)); feet.forEach((f, i) => f.lerp(V(i ? 0.1 : -0.1, 0.03, 0), s)); hipY *= 1 - s; tilt *= 1 - s; lean = lerp(lean, l, s); headY = y * s; break; }
      case 'run': walking(1.45); hipY -= 0.07; tilt = 0.24; break;
      case 'sneak': walking(0.55); hipY -= 0.12; tilt = 0.32; hands[0].set(-0.2, 0.86, 0.3); hands[1].set(0.2, 0.9, 0.34); headX = -0.2; headY = Math.sin(t * 2.4) * 0.5; break;
      case 'point': goal(1, V(0.34, 1.04 + W * 0.004, 0.5)); headY = -0.1; talk = 0.5; break;
      case 'shrug': goal(0, V(-0.42, 0.98, 0.18)); goal(1, V(0.42, 0.98, 0.18)); headZ = on * 0.16; hipY = -0.01 * on; break;
      case 'talk': goal(1, V(0.3 + Math.sin(t * 3.4 + ph) * 0.07, 0.9 + Math.sin(t * 4.3 + ph) * 0.08, 0.32), 1); goal(0, V(-0.28, 0.76 + Math.sin(t * 2.7) * 0.05, 0.24), 0.8); talk = 1; headX = Math.sin(t * 4.1) * 0.05; break;
      case 'phone': goal(0, V(-0.3, 1.36, 0.1)); headZ = -0.14 * on; talk = 0.8 * on; grip = 0; break;
      case 'read': goal(0, V(-0.13, 0.95, 0.33)); goal(1, V(0.14, 0.95, 0.33)); headX = 0.34 * on; headY = Math.sin(t * 1.7) * 0.12; break;
      case 'hold': goal(1, V(0.2, 1.0 + Math.sin(t * 2) * 0.012, 0.42)); headX = 0.12 * on; headY = 0.2 * on; break;
      case 'carry': walking(0.8); hands[0].set(-0.17, 0.82, 0.3); hands[1].set(0.17, 0.82, 0.3); break;
      case 'write': goal(0, V(-0.14, 0.86, 0.32)); goal(1, V(0.1 + W * 0.02, 0.9 + Math.sin(t * 13) * 0.012, 0.34)); headX = 0.36 * on; grip = 0; break;
      case 'think': goal(1, V(0.1, 1.17, 0.31)); goal(0, V(-0.02, 0.88, 0.25)); headZ = 0.1 * on; headX = -0.08; if (mood === 'neutral') mood = 'thinking'; break;
      case 'look_around': headY = Math.sin(t * 2.2 + ph) * 0.75; lean *= 2; break;
      case 'look_up': headX = -0.42 * on; goal(1, V(0.24, 1.52, 0.22), on * 0.9); break;
      case 'crouch': hipY = -0.34 * on; tilt = 0.42 * on; feet[0].z = 0.12; feet[1].z = -0.14; goal(1, V(0.14, 0.3, 0.52)); goal(0, V(-0.2, 0.44, 0.3)); headX = 0.1; break;
      case 'dig': { const k = (Math.sin(t * 4.2) + 1) / 2; tilt = 0.2 + k * 0.3; hipY = -0.08 - k * 0.08; hands[0].set(-0.06, 0.78 - k * 0.2, 0.36); hands[1].set(0.16, 0.52 - k * 0.24, 0.46); feet[0].z = 0.1; headX = 0.2; break; }
      case 'knock': goal(1, V(0.16, 1.22, 0.42 + Math.max(0, Math.sin(t * 16)) * 0.08)); break;
      case 'wave': goal(1, V(0.36 + Math.sin(t * 10) * 0.09, 1.5, 0.12)); if (mood === 'neutral') mood = 'happy'; break;
      case 'cheer': { const j = Math.abs(Math.sin(t * 6)); hipY = j * 0.12 * on; feet[0].y = feet[1].y = 0.03 + j * 0.1 * on; goal(0, V(-0.32, 1.55, 0.1)); goal(1, V(0.32, 1.55, 0.1)); break; }
      case 'slam': { const k = since < 0 ? 0 : smooth(since / 0.24) * (1 - smooth((since - 0.6) / 0.5)); hands[1].set(0.24, 1.35 - 0.55 * k, 0.4); tilt = 0.12 * k; break; }
      case 'hands_up': goal(0, V(-0.33, 1.42, 0.14)); goal(1, V(0.33, 1.42, 0.14)); break;
      case 'arms_crossed': goal(0, V(0.1, 0.9, 0.25)); goal(1, V(-0.1, 0.94, 0.27)); break;
      case 'head_hands': goal(0, V(-0.2, 1.33, 0.25)); goal(1, V(0.2, 1.33, 0.25)); headX = 0.32 * on; break;
      case 'nod': headX = Math.max(0, Math.sin(t * 6.5)) * 0.24 * on; break;
      case 'sit': break;
      case 'drive': hands[0].set(-0.15, 0.82, 0.42); hands[1].set(0.15, 0.82 + W * 0.006, 0.42); headY *= 0.4; break;
    }
    if (a.seat) { hipY = a.seat - 0.5; feet[0].set(-0.11, 0.03, 0.38); feet[1].set(0.11, 0.03, 0.36); if (act === 'sit') { hands[0].set(-0.13, 0.62 + hipY + 0.05, 0.28); hands[1].set(0.13, 0.62 + hipY + 0.05, 0.28); } else hands.forEach((h) => { h.y += hipY; }); }
    // a small hop when the mood changes on its cue word: reads as a reaction even with the sound off
    if (a.before && a.before !== a.mood && since > 0 && since < 0.4) hipY += Math.sin(since / 0.4 * Math.PI) * 0.07;
    this.hips.position.y = hipY + bob; this.hips.rotation.set(0, 0, 0);
    this.body.rotation.set(tilt, 0, lean);
    this.head.rotation.set(headX - tilt * 0.75, clamp(headY + (a.lookY || 0), -1, 1), headZ);
    const sq = 1 + bob * 1.4; this.body.scale.set(1 / sq, sq, 1 / sq);
    root.updateMatrixWorld(true);
    const loc = (v) => root.worldToLocal(this.body.localToWorld(v.clone()));
    for (const i of [0, 1]) {
      const s = i ? 1 : -1;
      if (act !== 'crouch' && act !== 'dig' && !a.seat) hands[i].y += hipY;
      this.legs[i].solve(V(s * 0.085, 0.52 + hipY, 0), feet[i], V(s * 0.15, 0.1, 1));
    }
    if (this.held) this.take(act, hands, grip, on, hipY);
    for (const i of [0, 1]) { const s = i ? 1 : -1; this.arms[i].solve(loc(V(s * 0.155, 0.44, 0.01)), hands[i], V(s * 0.8, -0.7, -0.35)); }
    this.reach = this.held && this.held.visible ? Math.max(...[0, 1].filter((i) => this.both || i === (act === 'think' ? 0 : grip)).map((i) => this.arms[i].tip.distanceTo(hands[i]))) : 0; // hand left behind by the object
    this.pen.visible = act === 'write' && !!this.held; this.pen.position.copy(this.arms[1].tip); this.pen.position.y -= 0.02;
    if (this.mic) { if (!this.mic.parent) root.add(this.mic); this.mic.position.copy(this.arms[1].tip); this.mic.position.y -= 0.02; this.mic.visible = !this.held; }
    // face
    const blink = ((t + ph * 1.7) % 3.4) < 0.12, tk = (a.talk || 0) * talk;
    const m = tk > 0.05 ? Math.floor(clamp(Math.abs(Math.sin(t * 11 + ph)) * 0.7 + Math.abs(Math.sin(t * 7.3)) * 0.5) * 3 * tk) : 0;
    const look = act === 'look_around' ? Math.sign(Math.sin(t * 2.2 + ph)) : Math.round(Math.sin(t * 0.7 + ph) * 1.2);
    const tx = faceTex(this.st, mood, Math.min(3, m), blink && mood !== 'shocked', clamp(look, -1, 1));
    if (this.faceMat.map !== tx) { const first = !this.faceMat.map; this.faceMat.map = tx; if (this.st.shadow) this.faceMat.emissiveMap = tx; if (first) this.faceMat.needsUpdate = true; }
  }
  headWorld() { return this.head.getWorldPosition(new T.Vector3()); }
}
