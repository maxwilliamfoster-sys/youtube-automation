// The continuity supervisor. Acts a shot out and measures the small things a viewer would notice:
// faces cut off, covered or too dark, people inside furniture or each other, feet off the ground,
// hands inside heads, jerky moves, close-ups that are cropped or covered. stage.js re-stages a shot
// until this finds nothing; the same measurements, taken again while filming, go to scene3d/qc.py.
import { T } from './core.js';

const HR = 0.3;
export const LIMITS = {
  cut: 0.12,       // share of a face outside the picture
  hidden: 2,       // of 5 points on a face, how many may NOT be covered
  text: 0.02,      // share of a face or object under text
  stand: 0.07,     // metres: something above the floor where the feet are
  float: 0.05,     // metres of air under the feet
  apart: 0.36,     // metres between two people
  hand: 0.06,      // metres a hand may be inside a head or body
  jump: 0.17,      // metres a head or hand may move in 1/30 s
  eyes: 0.5,       // share of the shot in which at least one eye must be in view
  dark: 34, faceDark: 48, flat: 11, // brightness 0-255, and its spread
};
const solid = (o) => o.isMesh && !o.userData.outline && !o.userData.pool && !o.material.transparent && o.material.side !== T.BackSide;
const share = (b, z) => { const w = Math.min(b[2], z[2]) - Math.max(b[0], z[0]), h = Math.min(b[3], z[3]) - Math.max(b[1], z[1]); return w > 0 && h > 0 ? w * h / Math.max(1, (b[2] - b[0]) * (b[3] - b[1])) : 0; };
const V = (x = 0, y = 0, z = 0) => new T.Vector3(x, y, z);

/** Screen box of the solid parts of a 3D object. */
function screenBox(S, o) {
  o.updateWorldMatrix(true, true); const v = V(), b = [1e9, 1e9, -1e9, -1e9];
  o.traverse((m) => {
    if (!m.isMesh || m.userData.outline || m.userData.pool || (m.material.transparent && !m.material.color?.getHex)) return;
    const p = m.geometry.attributes.position, step = Math.max(1, Math.floor(p.count / 60));
    for (let i = 0; i < p.count; i += step) {
      v.fromBufferAttribute(p, i).applyMatrix4(m.matrixWorld).project(S.cam); const x = (v.x + 1) / 2 * S.W, y = (1 - v.y) / 2 * S.H;
      b[0] = Math.min(b[0], x); b[1] = Math.min(b[1], y); b[2] = Math.max(b[2], x); b[3] = Math.max(b[3], y);
    }
  });
  return b;
}
const outside = (S, b) => 1 - share(b, [0, 0, S.W, S.H]);

/** Everything measured at one moment. The scene must already be posed and the camera aimed. */
export function measure(S, sh, L, t, spare = 0) { // spare: how much stricter to be about cut-off faces (the inspection only looks at every 6th picture)
  const out = [], add = (what, much, limit) => { if (!(much <= limit)) out.push([what, Math.round(much * 1000) / 1000]); };
  const zones = (S.spec.zones || []).filter((z) => t >= z.t0 && t < z.t1), ray = S.ray || (S.ray = new T.Raycaster()); ray.camera = S.cam;
  const hits = (from, to, objs, spare = 0) => { const d = to.clone().sub(from), len = d.length(); ray.set(from, d.normalize()); ray.near = 0.03; ray.far = Math.max(0.05, len - spare); return ray.intersectObjects(objs, true).filter((h) => solid(h.object)); };
  L.root.updateMatrixWorld(true);
  if (sh.set) {
    const name = sh.clue.name, b = screenBox(S, sh.obj);
    add(`the ${name} is cut off`, outside(S, b), 0.02);
    add(`the ${name} is tiny`, 0.16 - Math.max(b[2] - b[0], b[3] - b[1]) / S.W, 0);
    if (t - sh.t0 >= 0.25) for (const z of zones) { // the drop into place may pass a card, like in scene3d/qc.py check_layout
      add(`text covers the ${name}`, share(b, z.box), LIMITS.text);
      if (sh.tag) add('text covers the label', share(screenBox(S, sh.tag), z.box), LIMITS.text);
    }
    if (sh.mark) { const m = screenBox(S, sh.mark); add('the evidence marker is cut off', outside(S, m), 0.02); add(`the marker covers the ${name}`, share(b, m), 0.06); }
    if (sh.tag && t - sh.t0 > 0.25) { const g = screenBox(S, sh.tag); add('the label is cut off', outside(S, g), 0.02); add(`the label covers the ${name}`, share(g, b), 0.1); if (sh.mark) add('the label covers the marker', share(g, screenBox(S, sh.mark)), 0.1); }
    const c = new T.Box3().setFromObject(sh.obj, true).getCenter(V()); add(`something stands in front of the ${name}`, hits(S.cam.position, c, [L.root], 0.2).length ? 1 : 0, 0);
    return out;
  }
  sh.cast.forEach((c, i) => {
    const q = c.q, who = c.a.role, head = q.headWorld(), k = (t - sh.t0) / sh.dur, act = c.a.action;
    const entering = (act === 'walk_in' && t - sh.t0 < 1.15) || (sh.cast.length + (sh.mate ? 1 : 0) > 1 && ['walk', 'run', 'sneak', 'carry'].includes(act) && k < 0.6);
    if (!c.away) {
      const b = S.ballBox(head, HR), off = outside(S, b);
      if (!entering) add(`the ${who}'s face is cut off`, outside(S, S.ballBox(head, HR + 0.08)), LIMITS.cut - spare);   // with room for a hat
      if (/long|bob/.test(q.st.hairStyle)) { // long hair hangs behind the neck: in front of it, it looks like a beard
        const at = q.head.localToWorld(V(0, -0.36, 0)), from = q.head.localToWorld(V(0, -0.36, 0.6));
        add(`the ${who}'s hair is under their chin`, hits(from, at, [q.head]).length ? 1 : 0, 0);
      }
      if (off < 0.5) {
        for (const z of zones) add(`text covers the ${who}'s face`, share(b, z.box), LIMITS.text);
        const right = V(1, 0, 0).applyQuaternion(S.cam.quaternion), up = V(0, 1, 0).applyQuaternion(S.cam.quaternion), others = sh.cast.filter((o) => o !== c).map((o) => o.q.root);
        let n = 0;
        for (const [x, y] of [[0, 0], [0.17, 0], [-0.17, 0], [0, -0.17], [0, 0.12]]) if (hits(S.cam.position, head.clone().addScaledVector(right, x).addScaledVector(up, y), [L.root, ...others], 0.36).length) n++;
        add(`the ${who}'s face is hidden`, n, LIMITS.hidden - 1);
      }
    }
    // feet on the ground, nothing through the legs or chest
    const p = q.root.position, foot = Math.min(...q.legs.map((l) => l.tip.y)) * q.root.scale.y - 0.03;
    if (!c.a.seat && !c.s[3]) {
      const down = hits(V(p.x, p.y + 1.25, p.z), V(p.x, p.y - 1.5, p.z), [L.root])[0], ground = down ? down.point.y : -9;
      if (c.key !== 'bench') { add(`the ${who} is standing in something`, ground - p.y, LIMITS.stand); if (act !== 'cheer') add(`the ${who} is floating`, p.y + foot - ground, act === 'run' ? 0.1 : LIMITS.float); }
      for (const y of [0.3, 0.8]) { const at = V(p.x, p.y + y, p.z); let n = 0; for (let j = 0; j < 8; j++) if (hits(at, V(p.x + Math.cos(j * 0.785) * 0.2, p.y + y, p.z + Math.sin(j * 0.785) * 0.2), [L.root]).length) n++; add(`something goes through the ${who}`, n, 0); }
    }
    { const at = head.clone(); let n = 0; for (const [x, y, z] of [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, 0, 1], [0, 0, -1]]) if (hits(at, at.clone().add(V(x * 0.36, y * 0.42, z * 0.36)), [L.root]).length) n++; add(`something goes through the ${who}'s head`, n, 0); }
    for (const o of sh.cast.slice(i + 1)) add(`the ${who} and the ${o.a.role} are inside each other`, LIMITS.apart - Math.hypot(p.x - o.q.root.position.x, p.z - o.q.root.position.z), 0);
    // hands on the outside of the head and body
    q.root.updateMatrixWorld(true);
    q.arms.forEach((a) => {
      const w = q.root.localToWorld(a.tip.clone()), h = q.head.worldToLocal(w.clone()), b = q.body.worldToLocal(w.clone());
      add(`the ${who}'s hand is inside their head`, 0.31 - h.length(), LIMITS.hand);
      if (b.y > q.bodyBase - 0.5 && b.y < 0.5) add(`the ${who}'s hand is inside their body`, 0.18 - Math.hypot(b.x, b.z), LIMITS.hand);
    });
  });
  return out;
}

/** Can we see at least one of their eyes? Not if the head is turned away, or a brim, a hand or anything else is in front. */
const EYES = [-1, 1].map((k) => { const a = k * 0.367, r = HR * 1.03; return V(Math.sin(a) * r, 0.17 * r, Math.cos(a) * r); });
function eyes(S, sh, L, c) {
  const ray = S.ray, all = [L.root, ...sh.cast.map((o) => o.q.root)], centre = c.q.headWorld();
  return EYES.some((e) => {
    const p = c.q.head.localToWorld(e.clone()), to = S.cam.position.clone().sub(p), far = to.length(); to.normalize();
    if (p.clone().sub(centre).normalize().dot(to) < 0.25) return false;
    ray.camera = S.cam; ray.set(p.addScaledVector(to, 0.012), to); ray.near = 0; ray.far = far - 0.1;
    return !ray.intersectObjects(all, true).some((h) => solid(h.object));
  });
}
/** Act the whole shot out. Returns { fault: worst value }. */
export function inspect(S, sh, L) {
  const found = {}, note = (list) => { for (const [what, much] of list) found[what] = Math.max(found[what] ?? -1e9, much); };
  const seen = []; let last = null, k = 0; const end = sh.t1 - 1e-3;
  for (let t = sh.t0; t <= end; t += 1 / 30, k++) {
    S.poseAll(sh, t, L);
    const now = tips(sh); note(jumps(sh, last, now)); last = now;
    if (k % 6 === 0 || t + 1 / 30 > end) { S.aim(sh, t, L, sh.o); S.showObj(sh, t); note(measure(S, sh, L, t, 0.05)); sh.cast.forEach((c, i) => { if (!c.away && c.a.action !== 'head_hands') (seen[i] = seen[i] || []).push(eyes(S, sh, L, c) ? 1 : 0); }); }
  }
  seen.forEach((l, i) => { const part = l.reduce((x, y) => x + y, 0) / l.length; if (part < LIMITS.eyes) found[`the ${sh.cast[i].a.role}'s eyes cannot be seen`] = Math.round(part * 100) / 100; });
  return found;
}
/** Where every head and hand is now. */
export const tips = (sh) => sh.cast.map((c) => { c.q.root.updateMatrixWorld(true); return [c.q.headWorld(), ...c.q.arms.map((a) => c.q.root.localToWorld(a.tip.clone()))]; });
export const jumps = (sh, a, b, dt = 1 / 30) => !a || a.length !== b.length ? [] : b.map((l, i) => [`the ${sh.cast[i].a.role} jerks (${sh.cast[i].a.action})`, Math.round(Math.max(...l.map((p, j) => p.distanceTo(a[i][j]))) * 1000 / (dt * 30)) / 1000]).filter((x, i) => x[1] > (sh.cast[i].a.action === 'run' ? 0.26 : LIMITS.jump));

/** Is the finished picture bright and clear enough? Reads the rendered canvas. */
export function picture(S, sh, spare = 0) {
  const w = 54, h = 96, c = S.tiny || (S.tiny = Object.assign(document.createElement('canvas'), { width: w, height: h })), g = c.getContext('2d', { willReadFrequently: true });
  g.drawImage(S.canvas, 0, 0, w, h); const d = g.getImageData(0, 0, w, h).data;
  const look = (x0, y0, x1, y1) => { let n = 0, s = 0, q = 0; for (let y = Math.max(0, Math.floor(y0)); y < Math.min(h, y1); y++) for (let x = Math.max(0, Math.floor(x0)); x < Math.min(w, x1); x++) { const i = (y * w + x) * 4, l = 0.299 * d[i] + 0.587 * d[i + 1] + 0.114 * d[i + 2]; n++; s += l; q += l * l; } const m = n ? s / n : 0; return [m, n ? Math.sqrt(Math.max(0, q / n - m * m)) : 0, n]; };
  const [m, sd] = look(0, 0, w, h), out = [];
  if (!(m >= LIMITS.dark + spare)) out.push(['the picture is too dark', Math.round(m)]);
  if (!(sd >= LIMITS.flat + spare / 4)) out.push(['the picture is almost blank', Math.round(sd)]);
  let face = 255;
  for (const c2 of sh.cast) if (!c2.away && !c2.q.st.shadow) {
    const b = S.ballBox(c2.q.headWorld(), 0.2), k = w / S.W, f = look(b[0] * k, b[1] * k, b[2] * k, b[3] * k);
    if (f[2] > 3) { face = Math.min(face, f[0]); if (!(f[0] >= LIMITS.faceDark + spare)) out.push([`the ${c2.a.role}'s face is too dark`, Math.round(f[0])]); }
  }
  return { out, stats: [Math.round(m), Math.round(sd), Math.round(face)] };
}
