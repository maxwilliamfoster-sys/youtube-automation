// Shared drawing kit for the 3D case-file scenes: seeded random numbers, ink outlines,
// hand-drawn textures and the light/sky presets. Everything is made by code (no downloads)
// and everything is a pure function of its seed and the time, so a render can be repeated.
import * as T from './vendor/three.module.js';
export { T };

export const INK = '#1d1a2b';

// ---------- seeded random ----------
export function rng(seed) {
  let a = 0x9e3779b9;
  const s = String(seed);
  for (let i = 0; i < s.length; i++) a = Math.imul(a ^ s.charCodeAt(i), 0x5bd1e995) >>> 0;
  const r = () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  r.f = (lo, hi) => lo + (hi - lo) * r();
  r.i = (lo, hi) => Math.floor(r.f(lo, hi + 1));
  r.pick = (arr) => arr[Math.floor(r() * arr.length)];
  r.chance = (p) => r() < p;
  return r;
}

export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const smooth = (x) => { x = clamp(x); return x * x * (3 - 2 * x); };
export const lerp = (a, b, k) => a + (b - a) * k;
export const back = (x) => { x = clamp(x); const c = 1.70158; return 1 + (c + 1) * Math.pow(x - 1, 3) + c * Math.pow(x - 1, 2); };

export function mix(c1, c2, k) {
  return '#' + new T.Color(c1).lerp(new T.Color(c2), k).getHexString();
}

// ---------- materials ----------
const GRAD = (() => {
  const d = new Uint8Array([120, 150, 205, 238, 255]);
  const t = new T.DataTexture(d, d.length, 1, T.RedFormat);
  t.minFilter = t.magFilter = T.NearestFilter;
  t.needsUpdate = true;
  return t;
})();

const mats = new Map();
export function toon(color, opt = {}) {
  const key = color + '|' + JSON.stringify(opt);
  if (!mats.has(key)) {
    const m = new T.MeshToonMaterial({ color, gradientMap: GRAD, side: opt.double ? T.DoubleSide : T.FrontSide });
    if (opt.glow) { m.emissive = new T.Color(opt.glowColor || color); m.emissiveIntensity = opt.glow; }
    if (opt.alpha) { m.transparent = true; m.opacity = opt.alpha; m.depthWrite = false; }
    mats.set(key, m);
  }
  return mats.get(key);
}

const OUTLINE = new Map();
export const outlineUniform = { value: 1.0 };
function outlineMat(k) {
  if (!OUTLINE.has(k)) {
    OUTLINE.set(k, new T.ShaderMaterial({
      side: T.BackSide,
      uniforms: { k: { value: k }, g: outlineUniform },
      vertexShader: `attribute vec3 hn; uniform float k; uniform float g;
        void main(){ vec4 p = projectionMatrix * modelViewMatrix * vec4(position,1.);
          vec3 n = normalize(normalMatrix * hn); vec2 d = n.xy / max(length(n.xy), .25);
          float w = .0062 * k * g * p.w * clamp(4.5 / p.w, .22, 1.15);
          p.xy += d * w * vec2(1.7778, 1.); gl_Position = p; }`,
      fragmentShader: 'void main(){ gl_FragColor = vec4(.018,.014,.034,1.); }',
    }));
  }
  return OUTLINE.get(k);
}

// Outline normals: the average of the distinct face normals at each corner, so a box's
// outline stays closed at its edges.
function hullNormals(geo) {
  if (geo.attributes.hn) return;
  const p = geo.attributes.position, n = geo.attributes.normal, map = new Map();
  const key = (i) => `${p.getX(i).toFixed(3)},${p.getY(i).toFixed(3)},${p.getZ(i).toFixed(3)}`;
  for (let i = 0; i < p.count; i++) {
    const v = [n.getX(i), n.getY(i), n.getZ(i)], k = key(i);
    if (!map.has(k)) map.set(k, []);
    const l = map.get(k);
    if (!l.some((q) => q[0] * v[0] + q[1] * v[1] + q[2] * v[2] > 0.98)) l.push(v);
  }
  const out = new Float32Array(p.count * 3);
  for (let i = 0; i < p.count; i++) {
    let s = [0, 0, 0];
    for (const q of map.get(key(i))) s = [s[0] + q[0], s[1] + q[1], s[2] + q[2]];
    const L = Math.hypot(...s) || 1;
    out.set([s[0] / L, s[1] / L, s[2] / L], i * 3);
  }
  geo.setAttribute('hn', new T.BufferAttribute(out, 3));
}

/** Mesh with toon shading, an ink outline and shadows. o: {x,y,z,rx,ry,rz,line,shadow,mat,map} */
export function mesh(geo, color, o = {}) {
  const m = new T.Mesh(geo, o.mat || (o.map ? mapped(o.map, color) : toon(color, o)));
  m.position.set(o.x || 0, o.y || 0, o.z || 0);
  m.rotation.set(o.rx || 0, o.ry || 0, o.rz || 0);
  m.castShadow = o.shadow !== false && !o.alpha;
  m.receiveShadow = !o.glow;
  if (o.line !== 0) {
    hullNormals(geo);
    const h = new T.Mesh(geo, outlineMat(o.line || 1));
    h.userData.outline = true;
    m.add(h);
  }
  return m;
}

let WONK = rng('wonk');
export const setWonk = (seed) => { WONK = rng('wonk' + seed); };
/** A slightly uneven box: no two edges are perfectly square, so sets look drawn, not CAD. */
export function boxGeo(w, h, d, wonk = 0.012) {
  const g = new T.BoxGeometry(w, h, d), p = g.attributes.position, c = {};
  const amt = Math.min(wonk, Math.min(w, h, d) * 0.12);
  for (let i = 0; i < p.count; i++) {
    const k = `${Math.sign(p.getX(i))}${Math.sign(p.getY(i))}${Math.sign(p.getZ(i))}`;
    c[k] = c[k] || [WONK.f(-1, 1) * amt, 0, WONK.f(-1, 1) * Math.min(amt, d * 0.05)];   // so a backing never pokes through the picture on it
    p.setXYZ(i, p.getX(i) + c[k][0], p.getY(i), p.getZ(i) + c[k][2]);
  }
  g.computeVertexNormals();
  return g;
}
/** Remembers how far the middle is above the bottom, so Set3.add stands it on the ground instead of sinking it halfway. */
const stand = (m, h, o) => { m.userData.lift = o.mid ? 0 : h / 2; return m; };
export const box = (w, h, d, color, o = {}) => stand(mesh(boxGeo(w, h, d, o.wonk), color, { ...o, y: (o.y || 0) + (o.mid ? 0 : h / 2) }), h, o);
export const cyl = (r1, r2, h, color, o = {}) => stand(mesh(new T.CylinderGeometry(r1, r2, h, o.seg || 16), color, { ...o, y: (o.y || 0) + (o.mid ? 0 : h / 2) }), h, o);
export const ball = (r, color, o = {}) => { const m = mesh(new T.SphereGeometry(r, o.seg || 18, o.seg2 || 12), color, o); if (o.sy) m.scale.y = o.sy; if (o.sx) m.scale.x = o.sx; if (o.sz) m.scale.z = o.sz; return m; };
export function group(...kids) { const g = new T.Group(); kids.flat().forEach((k) => k && g.add(k)); return g; }
export function put(o, x = 0, y = 0, z = 0, ry = 0, s = 1) { o.position.set(x, y, z); o.rotation.y = ry; o.scale.multiplyScalar(s); return o; }

// ---------- hand-drawn textures ----------
const TEX = new Map();
export function canvasTex(w, h, draw, repeat = true) {
  const c = document.createElement('canvas'); c.width = w; c.height = h;
  draw(c.getContext('2d'), w, h);
  const t = new T.CanvasTexture(c);
  t.colorSpace = T.SRGBColorSpace; t.anisotropy = 4;
  if (repeat) t.wrapS = t.wrapT = T.RepeatWrapping;
  return t;
}
const matsMap = new Map();
export function mapped(t, color = '#ffffff', o = {}) {
  const k = t.uuid + color + JSON.stringify(o);
  if (!matsMap.has(k)) {
    const m = new T.MeshToonMaterial({ map: t, color, gradientMap: GRAD, side: o.double ? T.DoubleSide : T.FrontSide });
    if (o.transparent) { m.transparent = true; m.alphaTest = 0.02; }
    if (o.glow) { m.emissive = new T.Color('#ffffff'); m.emissiveMap = t; m.emissiveIntensity = o.glow; }
    matsMap.set(k, m);
  }
  return matsMap.get(k);
}

function ln(g, x0, y0, x1, y1, R, w = 3, a = 0.55) {
  g.strokeStyle = `rgba(29,26,43,${a})`; g.lineWidth = w; g.lineCap = 'round';
  g.beginPath(); g.moveTo(x0, y0);
  const n = 5;
  for (let i = 1; i <= n; i++) g.lineTo(lerp(x0, x1, i / n) + R.f(-1.4, 1.4), lerp(y0, y1, i / n) + R.f(-1.4, 1.4));
  g.stroke();
}
function specks(g, w, h, R, n, colors, lo = 4, hi = 16, a = 0.35) {
  for (let i = 0; i < n; i++) {
    g.strokeStyle = R.pick(colors); g.globalAlpha = a; g.lineWidth = R.f(2, 4.5); g.lineCap = 'round';
    const x = R.f(0, w), y = R.f(0, h), an = R.f(0, 6.3), l = R.f(lo, hi);
    g.beginPath(); g.moveTo(x, y); g.lineTo(x + Math.cos(an) * l, y + Math.sin(an) * l); g.stroke();
  }
  g.globalAlpha = 1;
}
const DRAW = {
  planks(g, w, h, c, R) { const n = 5; for (let i = 0; i < n; i++) { g.fillStyle = mix(c, R.pick(['#ffffff', INK]), R.f(0, 0.1)); g.fillRect(i * w / n, 0, w / n + 1, h); ln(g, i * w / n, 0, i * w / n, h, R, 4); const y = R.f(0, h); ln(g, i * w / n, y, (i + 1) * w / n, y, R, 4); for (let k = 0; k < 3; k++) { const x = (i + R.f(0.2, 0.8)) * w / n, y0 = R.f(0, h * 0.8); ln(g, x, y0, x + R.f(-3, 3), y0 + R.f(30, 120), R, 2, 0.2); } } },
  siding(g, w, h, c, R) { const n = 7; for (let i = 0; i < n; i++) { g.fillStyle = mix(c, '#ffffff', R.f(0, 0.12)); g.fillRect(0, i * h / n, w, h / n + 1); ln(g, 0, i * h / n, w, i * h / n, R, 4); } },
  bricks(g, w, h, c, R) { const rows = 10, cols = 4; g.fillStyle = mix(c, '#fff3dc', 0.35); g.fillRect(0, 0, w, h); for (let y = 0; y < rows; y++) for (let x = -1; x < cols; x++) { g.fillStyle = mix(c, R.pick([INK, '#ffffff', '#ffb27a']), R.f(0, 0.2)); const bx = (x + (y % 2) * 0.5) * w / cols; g.fillRect(bx + 3, y * h / rows + 3, w / cols - 6, h / rows - 6); if (R.chance(0.35)) { g.strokeStyle = 'rgba(29,26,43,.45)'; g.lineWidth = 2.5; g.strokeRect(bx + 3, y * h / rows + 3, w / cols - 6, h / rows - 6); } } },
  blocks(g, w, h, c, R) { g.fillStyle = c; g.fillRect(0, 0, w, h); for (let y = 0; y < 5; y++) { ln(g, 0, y * h / 5, w, y * h / 5, R, 3, 0.4); for (let x = 0; x < 2; x++) { const bx = (x + (y % 2) * 0.5) * w / 2; ln(g, bx, y * h / 5, bx, (y + 1) * h / 5, R, 3, 0.4); } } specks(g, w, h, R, 30, [INK, '#ffffff'], 2, 8, 0.2); },
  checker(g, w, h, c, R, c2) { for (let y = 0; y < 4; y++) for (let x = 0; x < 4; x++) { g.fillStyle = (x + y) % 2 ? c : (c2 || '#f3ead6'); g.fillRect(x * w / 4, y * h / 4, w / 4 + 1, h / 4 + 1); } for (let i = 0; i < 4; i++) { ln(g, i * w / 4, 0, i * w / 4, h, R, 2, 0.35); ln(g, 0, i * h / 4, w, i * h / 4, R, 2, 0.35); } },
  tiles(g, w, h, c, R) { for (let y = 0; y < 4; y++) for (let x = 0; x < 4; x++) { g.fillStyle = mix(c, '#ffffff', R.f(0, 0.15)); g.fillRect(x * w / 4, y * h / 4, w / 4 + 1, h / 4 + 1); } for (let i = 0; i < 4; i++) { ln(g, i * w / 4, 0, i * w / 4, h, R, 3, 0.4); ln(g, 0, i * h / 4, w, i * h / 4, R, 3, 0.4); } },
  carpet(g, w, h, c, R) { g.fillStyle = c; g.fillRect(0, 0, w, h); specks(g, w, h, R, 260, [mix(c, INK, 0.5), mix(c, '#ffffff', 0.5)], 5, 16, 0.4); },
  grass(g, w, h, c, R) { g.fillStyle = c; g.fillRect(0, 0, w, h); for (let i = 0; i < 26; i++) { g.fillStyle = mix(c, R.pick(['#f2e36b', '#1f5a4a']), 0.25); g.globalAlpha = 0.4; g.beginPath(); g.ellipse(R.f(0, w), R.f(0, h), R.f(20, 60), R.f(12, 34), 0, 0, 7); g.fill(); } g.globalAlpha = 1; for (let i = 0; i < 150; i++) { const x = R.f(0, w), y = R.f(10, h); ln(g, x, y, x + R.f(-5, 5), y - R.f(8, 20), R, 2.5, 0.4); } },
  asphalt(g, w, h, c, R) { g.fillStyle = c; g.fillRect(0, 0, w, h); specks(g, w, h, R, 200, [mix(c, INK, 0.6), mix(c, '#ffffff', 0.35)], 1, 7, 0.5); for (let i = 0; i < 3; i++) { let x = R.f(0, w), y = R.f(0, h); for (let k = 0; k < 4; k++) { const nx = x + R.f(-60, 60), ny = y + R.f(-60, 60); ln(g, x, y, nx, ny, R, 2.5, 0.35); x = nx; y = ny; } } },
  paving(g, w, h, c, R) { for (let y = 0; y < 3; y++) for (let x = 0; x < 3; x++) { g.fillStyle = mix(c, R.pick([INK, '#ffffff']), R.f(0, 0.1)); g.fillRect(x * w / 3, y * h / 3, w / 3 + 1, h / 3 + 1); } for (let i = 0; i < 3; i++) { ln(g, i * w / 3, 0, i * w / 3, h, R, 4, 0.5); ln(g, 0, i * h / 3, w, i * h / 3, R, 4, 0.5); } specks(g, w, h, R, 40, [INK], 2, 8, 0.25); },
  cobbles(g, w, h, c, R) { g.fillStyle = mix(c, INK, 0.45); g.fillRect(0, 0, w, h); for (let y = 0; y < 7; y++) for (let x = -1; x < 6; x++) { g.fillStyle = mix(c, R.pick([INK, '#ffffff', '#ffcf8a']), R.f(0, 0.18)); g.beginPath(); g.ellipse((x + 0.5 + (y % 2) * 0.5) * w / 6, (y + 0.5) * h / 7, w / 13, h / 16, R.f(-0.2, 0.2), 0, 7); g.fill(); } },
  paper(g, w, h, c, R, c2) { g.fillStyle = c; g.fillRect(0, 0, w, h); for (let i = 0; i < 8; i += 2) { g.fillStyle = c2 || mix(c, '#ffffff', 0.18); g.fillRect(i * w / 8, 0, w / 8, h); } specks(g, w, h, R, 14, [INK], 4, 14, 0.12); },
  dots(g, w, h, c, R, c2) { g.fillStyle = c; g.fillRect(0, 0, w, h); g.fillStyle = c2 || mix(c, '#ffffff', 0.35); for (let y = 0; y < 5; y++) for (let x = 0; x < 5; x++) { g.beginPath(); g.arc((x + 0.5 + (y % 2) * 0.5) * w / 5, (y + 0.5) * h / 5, 12, 0, 7); g.fill(); } },
  plaster(g, w, h, c, R) { g.fillStyle = c; g.fillRect(0, 0, w, h); specks(g, w, h, R, 26, [INK, '#ffffff'], 4, 22, 0.16); },
  concrete(g, w, h, c, R) { g.fillStyle = c; g.fillRect(0, 0, w, h); specks(g, w, h, R, 70, [INK, '#ffffff'], 1, 9, 0.25); ln(g, 0, 2, w, 2, R, 3, 0.4); ln(g, 2, 0, 2, h, R, 3, 0.4); },
  sand(g, w, h, c, R) { g.fillStyle = c; g.fillRect(0, 0, w, h); for (let i = 0; i < 12; i++) { const y = R.f(0, h), x = R.f(0, w * 0.7); g.strokeStyle = 'rgba(120,80,40,.35)'; g.lineWidth = 3; g.beginPath(); g.moveTo(x, y); g.quadraticCurveTo(x + 40, y - 12, x + 90, y); g.stroke(); } specks(g, w, h, R, 90, ['#8a6a3a', '#ffffff'], 1, 5, 0.5); },
  water(g, w, h, c, R) { g.fillStyle = c; g.fillRect(0, 0, w, h); for (let i = 0; i < 34; i++) { const y = R.f(0, h), x = R.f(-30, w), l = R.f(26, 90); g.strokeStyle = R.chance(0.6) ? 'rgba(255,255,255,.5)' : 'rgba(20,30,80,.35)'; g.lineWidth = R.f(2, 5); g.lineCap = 'round'; g.beginPath(); g.moveTo(x, y); g.quadraticCurveTo(x + l / 2, y - 8, x + l, y); g.stroke(); } },
  snow(g, w, h, c, R) { g.fillStyle = c; g.fillRect(0, 0, w, h); for (let i = 0; i < 18; i++) { g.strokeStyle = 'rgba(90,120,190,.3)'; g.lineWidth = 4; const x = R.f(0, w), y = R.f(0, h); g.beginPath(); g.arc(x, y, R.f(14, 44), 3.6, 5.6); g.stroke(); } },
  roof(g, w, h, c, R) { g.fillStyle = c; g.fillRect(0, 0, w, h); for (let y = 0; y < 6; y++) for (let x = -1; x < 6; x++) { g.fillStyle = mix(c, R.pick([INK, '#ffffff']), R.f(0, 0.16)); g.strokeStyle = 'rgba(29,26,43,.5)'; g.lineWidth = 3; g.beginPath(); g.arc((x + 0.5 + (y % 2) * 0.5) * w / 5, y * h / 6, w / 10, 0, Math.PI); g.lineTo((x + (y % 2) * 0.5) * w / 5, y * h / 6); g.fill(); g.stroke(); } },
  corrugated(g, w, h, c, R) { for (let i = 0; i < 12; i++) { g.fillStyle = i % 2 ? c : mix(c, INK, 0.16); g.fillRect(i * w / 12, 0, w / 12 + 1, h); } ln(g, 0, h * 0.5, w, h * 0.5, R, 3, 0.35); specks(g, w, h, R, 16, ['#8a4a2a'], 4, 18, 0.3); },
  soil(g, w, h, c, R) { g.fillStyle = c; g.fillRect(0, 0, w, h); specks(g, w, h, R, 160, [mix(c, INK, 0.5), mix(c, '#ffd9a0', 0.4), '#6d7f3f'], 3, 15, 0.5); for (let i = 0; i < 8; i++) { g.fillStyle = mix(c, '#c9c2b8', 0.5); g.strokeStyle = 'rgba(29,26,43,.5)'; g.lineWidth = 3; g.beginPath(); g.ellipse(R.f(0, w), R.f(0, h), R.f(6, 15), R.f(5, 9), 0, 0, 7); g.fill(); g.stroke(); } },
  books(g, w, h, c, R) { g.fillStyle = mix(c, INK, 0.55); g.fillRect(0, 0, w, h); for (let s = 0; s < 4; s++) { let x = 4; const y1 = (s + 1) * h / 4 - 10; while (x < w - 16) { const bw = R.f(12, 28), bh = R.f(h / 4 * 0.55, h / 4 * 0.86); g.fillStyle = R.pick(['#c4483d', '#3a6ea8', '#e0b04a', '#3f8a63', '#7a4f9a', '#e8dcc0', '#d9803f', '#27577a']); g.strokeStyle = 'rgba(29,26,43,.8)'; g.lineWidth = 3; g.fillRect(x, y1 - bh, bw, bh); g.strokeRect(x, y1 - bh, bw, bh); x += bw + (R.chance(0.1) ? 18 : 1); } g.fillStyle = c; g.fillRect(0, y1, w, 11); ln(g, 0, y1, w, y1, R, 3, 0.8); } },
  files(g, w, h, c, R) { g.fillStyle = mix(c, INK, 0.5); g.fillRect(0, 0, w, h); for (let s = 0; s < 4; s++) { let x = 4; const y1 = (s + 1) * h / 4 - 10; while (x < w - 40) { const bw = R.f(42, 66), bh = R.f(h / 4 * 0.6, h / 4 * 0.8); g.fillStyle = R.pick(['#d9b98a', '#c9a878', '#e6cfa6', '#b9c2cc']); g.strokeStyle = 'rgba(29,26,43,.8)'; g.lineWidth = 3.5; g.fillRect(x, y1 - bh, bw, bh); g.strokeRect(x, y1 - bh, bw, bh); g.fillStyle = '#fffaf0'; g.fillRect(x + bw * 0.25, y1 - bh * 0.6, bw * 0.5, bh * 0.25); x += bw + 4; } g.fillStyle = c; g.fillRect(0, y1, w, 11); ln(g, 0, y1, w, y1, R, 3, 0.8); } },
  goods(g, w, h, c, R) { g.fillStyle = mix(c, INK, 0.35); g.fillRect(0, 0, w, h); for (let s = 0; s < 4; s++) { let x = 4; const y1 = (s + 1) * h / 4 - 10; while (x < w - 30) { const n = R.i(2, 4), bw = R.f(22, 40), bh = R.f(h / 4 * 0.45, h / 4 * 0.8), col = R.pick(['#e0503f', '#3f8fd0', '#f0c040', '#4fae6a', '#e88ab0', '#f3ead6', '#8a5ac9', '#f08a3c']), round = R.chance(0.4); for (let k = 0; k < n && x < w - bw; k++) { g.fillStyle = col; g.strokeStyle = 'rgba(29,26,43,.8)'; g.lineWidth = 3; g.beginPath(); g.roundRect(x, y1 - bh, bw, bh, round ? 9 : 2); g.fill(); g.stroke(); g.fillStyle = 'rgba(255,250,240,.85)'; g.fillRect(x + 4, y1 - bh * 0.65, bw - 8, bh * 0.28); x += bw + 2; } x += 5; } g.fillStyle = c; g.fillRect(0, y1, w, 11); ln(g, 0, y1, w, y1, R, 3, 0.8); } },
};
/** Texture by name, colour and seed. metres = how many metres one repeat covers. */
export function tex(name, color, seed = 0, c2) {
  const k = [name, color, seed, c2].join('|');
  if (!TEX.has(k)) TEX.set(k, canvasTex(512, 512, (g, w, h) => DRAW[name](g, w, h, color, rng(k), c2)));
  return TEX.get(k);
}
/** Flat textured panel w x h metres, facing +z (floor: true lays it flat). */
export function panel(w, h, name, color, o = {}) {
  const g = new T.PlaneGeometry(w, h), uv = g.attributes.uv, m = o.metres || 2;
  for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) * w / m, uv.getY(i) * h / m);
  const p = new T.Mesh(g, mapped(tex(name, color, o.seed, o.c2), '#ffffff', { double: o.double }));
  p.receiveShadow = true; p.castShadow = !!o.cast;
  if (o.floor) p.rotation.x = -Math.PI / 2;
  p.position.set(o.x || 0, o.y || 0, o.z || 0);
  if (o.ry) p.rotation.y = o.ry;
  return p;
}
/** Textured box: every face carries the texture at the same scale. */
export function tbox(w, h, d, name, color, o = {}) {
  const g = boxGeo(w, h, d, o.wonk), uv = g.attributes.uv, m = o.metres || 2, dims = [[d, h], [d, h], [w, d], [w, d], [w, h], [w, h]];
  for (let i = 0; i < uv.count; i++) { const f = dims[Math.floor(i / 4)]; uv.setXY(i, uv.getX(i) * f[0] / m, uv.getY(i) * f[1] / m); }
  return stand(mesh(g, '#ffffff', { ...o, y: (o.y || 0) + (o.mid ? 0 : h / 2), mat: mapped(tex(name, color, o.seed, o.c2)) }), h, o);
}

/** A drawn sign or sheet of paper: draw(g, w, h) on a canvas, as a w x h metre panel. */
export function sheet(w, h, draw, o = {}) {
  const px = o.px || 256, t = canvasTex(Math.round(px * w / Math.max(w, h)), Math.round(px * h / Math.max(w, h)), draw, false);
  const m = new T.Mesh(new T.PlaneGeometry(w, h), mapped(t, '#ffffff', { double: true, transparent: !!o.transparent, glow: o.glow }));
  m.position.set(o.x || 0, o.y || 0, o.z || 0); m.rotation.set(o.rx || 0, o.ry || 0, o.rz || 0);
  m.receiveShadow = !o.glow;   // a lit screen shows no shadows
  return m;
}
export function label(g, s, x, y, size, color = INK, maxW = 1e9, align = 'center') {
  g.font = `900 ${size}px Case, "Arial Black", sans-serif`;
  const w = g.measureText(s).width;
  if (w > maxW) g.font = `900 ${Math.floor(size * maxW / w)}px Case, "Arial Black", sans-serif`;
  g.fillStyle = color; g.textAlign = align; g.textBaseline = 'middle'; g.fillText(s, x, y);
}

// ---------- light and sky ----------
// sun: colour, strength, direction. amb: sky colour, ground colour, strength.
export const TIMES = {
  day:      { sky: ['#3f8fe0', '#8cc8f5', '#e8f4ff'], sun: ['#fff0d0', 2.7, [5, 8, 6]], amb: ['#bcd4ff', '#a89a86', 1.55], fog: '#cfe4fa' },
  golden:   { sky: ['#4a5fb8', '#f08a5c', '#ffd98a'], sun: ['#ffb05c', 3.1, [8, 4, 4]], amb: ['#9a94e0', '#8a5a6a', 1.35], fog: '#ffc48a' },
  dawn:     { sky: ['#5a6fc8', '#e8a0b8', '#ffe3b8'], sun: ['#ffd0a8', 2.3, [-8, 4, 5]], amb: ['#a8b0f0', '#7a6a8a', 1.5], fog: '#f0c4c8' },
  overcast: { sky: ['#8fa0b4', '#b4c0cc', '#d6dce0'], sun: ['#e4ecf6', 1.5, [3, 9, 5]], amb: ['#c4d2e6', '#8a8a90', 1.9], fog: '#c2ccd4' },
  dusk:     { sky: ['#231c5c', '#7a3f94', '#ff8a6a'], sun: ['#ff9a70', 1.7, [-8, 4, 3]], amb: ['#7a7af0', '#5a3f7a', 1.45], fog: '#8a559a' },
  night:    { sky: ['#0c1040', '#1f2a7a', '#3a4aa8'], sun: ['#9ab4ff', 1.35, [-5, 8, 5]], amb: ['#6d7ce8', '#3a3572', 1.6], fog: '#25307e', dark: true },
};

export function skyDome(time, R) {
  const P = TIMES[time], g = new T.Group();
  const t = canvasTex(1024, 512, (c, w, h) => {
    const gr = c.createLinearGradient(0, 0, 0, h * 0.52);
    gr.addColorStop(0, P.sky[0]); gr.addColorStop(0.62, P.sky[1]); gr.addColorStop(1, P.sky[2]);
    c.fillStyle = gr; c.fillRect(0, 0, w, h);
    if (P.dark || time === 'dusk') for (let i = 0; i < 220; i++) { c.fillStyle = `rgba(255,250,225,${R.f(0.3, 0.95)})`; const s = R.f(0.8, 2.1); c.beginPath(); c.arc(R.f(0, w), R.f(0, h * 0.42), s, 0, 7); c.fill(); }
    const n = time === 'overcast' ? 26 : P.dark ? 8 : 14;
    for (let i = 0; i < n; i++) {
      const x = R.f(0, w), y = R.f(h * 0.2, h * 0.46), s = R.f(16, 46);
      c.fillStyle = P.dark ? 'rgba(90,110,210,.35)' : time === 'overcast' ? 'rgba(120,132,150,.35)' : 'rgba(255,250,244,.78)';
      c.beginPath();
      for (let k = 0; k < 6; k++) { const cx = x + (k - 2.5) * s * 0.55, cy = y - Math.abs(Math.sin(k * 1.3)) * s * 0.42; c.moveTo(cx + s * 0.6, cy); c.ellipse(cx, cy, s * 0.6, s * 0.36, 0, 0, Math.PI * 2); }
      c.fill();   // one fill, so the puffs do not show through each other
    }
  }, false);
  const dome = new T.Mesh(new T.SphereGeometry(70, 32, 20), new T.MeshBasicMaterial({ map: t, side: T.BackSide, fog: false }));
  dome.rotation.y = R.f(0, 6.28);
  g.add(dome);
  if (time !== 'overcast') {
    const moon = P.dark || time === 'dusk', x = R.f(-7, 7), y = R.f(13, 19);
    const disc = new T.Mesh(new T.CircleGeometry(moon ? 1.8 : 2.4, 32), new T.MeshBasicMaterial({ color: moon ? '#fff6d8' : '#fff2b0', fog: false }));
    disc.position.set(x, y, -52); g.add(disc);
    const halo = new T.Mesh(new T.CircleGeometry(moon ? 3.6 : 5.4, 32), new T.MeshBasicMaterial({ color: moon ? '#aebcff' : '#ffe9a0', transparent: true, opacity: 0.22, fog: false, depthWrite: false }));
    halo.position.set(x, y, -52.5); g.add(halo);
  }
  return g;
}

/** Additive light shaft (window beam, torch, lamp cone). */
export function beam(w0, w1, len, color = '#ffe2a0', a = 0.28) {
  const g = new T.BufferGeometry();
  g.setAttribute('position', new T.Float32BufferAttribute([-w0 / 2, 0, 0, w0 / 2, 0, 0, -w1 / 2, -len, 0, w1 / 2, -len, 0], 3));
  g.setAttribute('uv', new T.Float32BufferAttribute([0, 1, 1, 1, 0, 0, 1, 0], 2));
  g.setIndex([0, 2, 1, 1, 2, 3]);
  const m = new T.Mesh(g, new T.ShaderMaterial({
    transparent: true, depthWrite: false, side: T.DoubleSide, blending: T.AdditiveBlending,
    uniforms: { c: { value: new T.Color(color) }, a: { value: a } },
    vertexShader: 'varying vec2 u; void main(){ u = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.); }',
    fragmentShader: 'varying vec2 u; uniform vec3 c; uniform float a; void main(){ float e = smoothstep(0.,.18,u.x)*smoothstep(1.,.82,u.x); gl_FragColor = vec4(c, a * e * (.15 + .85*u.y)); }',
  }));
  m.userData.beam = true;
  return m;
}
/** Soft pool of light on a floor or wall. */
export function pool(r, color = '#ffd890', a = 0.4) {
  const m = new T.Mesh(new T.CircleGeometry(r, 32), new T.ShaderMaterial({
    transparent: true, depthWrite: false, blending: T.AdditiveBlending, polygonOffset: true, polygonOffsetFactor: -2,
    uniforms: { c: { value: new T.Color(color) }, a: { value: a } },
    vertexShader: 'varying vec2 u; void main(){ u = uv - .5; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.); }',
    fragmentShader: 'varying vec2 u; uniform vec3 c; uniform float a; void main(){ gl_FragColor = vec4(c, a * smoothstep(.5,.12,length(u))); }',
  }));
  m.rotation.x = -Math.PI / 2; m.position.y = 0.02;
  return m;
}
