import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { GLTFExporter } from 'three/examples/jsm/exporters/GLTFExporter.js';
import { zipSync, strToU8 } from 'fflate';

// ---------------------------------------------------------------- prices (GBP ex VAT)
// s = supplier page price (aluminium-profile.co.uk / RS), e = estimate
const PR = {
  p45: { v: 14.30, s: 1, n: '45×45L profile, per m (KJN992425)' },
  p30: { v: 9.00, s: 1, n: '30×30 profile, per m (KJN990720)' },
  cut: { v: 0.99, s: 1, n: 'cutting charge, per length' },
  bracket: { v: 3.63, s: 1, n: '45×45 bracket with fixings (KJN523561)' },
  cap: { v: 0.99, s: 1, n: '45×45 end cap (KJN502674)' },
  wheel: { v: 10.82, s: 1, n: 'support wheel, 10 slot (KJN218940)' },
  pack: { v: 0.94, s: 1, n: 'wheel install pack (KJN218940A)' },
  castor: { v: 13.44, s: 1, n: '125 mm braked swivel castor (KJN259791)' },
  tnut: { v: 0.36, s: 1, n: 'M8 T-nut, 10 slot (KJN530287)' },
  stopbolt: { v: 0.40, s: 0, n: 'M8 stop bolt + washer' },
  clamp: { v: 1.00, s: 0, n: 'M8 T-bolt + flange nut (rail clamp)' },
  lipcon: { v: 3.00, s: 0, n: '30×30 corner connector' },
  foot: { v: 6.00, s: 0, n: 'levelling foot M10' },
  ply: { v: 50.00, s: 0, n: 'exterior ply 2440×1220×18' },
  liner: { v: 30.00, s: 0, n: 'PVC liner, per table' },
  tank: { v: 30.00, s: 0, n: '25 L tank, outlet + hose, per table' },
  rackBudget: { v: 25.00, s: 0, n: 'steel rack m2 20×20, per 1 m (budget supplier)' },
  rackRS: { v: 88.34, s: 1, n: 'steel rack m2 20×20, per 1 m (RS 876-2425)' },
  pinion: { v: 9.06, s: 1, n: 'steel pinion m2 z15, 12 bore (RS 521-6553)' },
  shaft: { v: 8.00, s: 0, n: '12 mm silver steel shaft, per m' },
  pillow: { v: 5.00, s: 0, n: 'pillow block bearing 12 mm' },
  sprocket: { v: 10.00, s: 0, n: '3/8in sprocket z19, 12 bore' },
  chain: { v: 5.00, s: 0, n: '3/8in roller chain, per m' },
  worm: { v: 80.00, s: 0, n: 'worm gearbox 20:1 + hand crank' },
  rackfix: { v: 0.56, s: 0, n: 'M6 screw + T-nut for rack' },
};

const P = 45, LIP = 30, DECK_T = 18, FOOT_H = 30, WHEEL_H = 45, CASTOR_H = 155, WALL_GAP = 75, DOOR_W = 760;
const N_CROSS = 3, N_TOP = 4;

const $ = (id) => document.getElementById(id);
const S = {
  roomLen: 4267, roomW: 3048, len: 3050, depth: 1000, post: 1500, deck: 750,
  pullA: 0, pullB: 0, lift: 'crank', gear: 'rails', travel: 600, rackSrc: 'budget',
};

// ---------------------------------------------------------------- model
function derive(s) {
  const d = {};
  d.baseZ = s.gear === 'rails' ? FOOT_H + P + WHEEL_H : CASTOR_H;
  d.deckMin = d.baseZ + P + P + DECK_T;
  d.deckMax = d.baseZ + P + s.post + DECK_T - (s.lift === 'crank' ? 30 : 0);
  d.deck = Math.min(Math.max(s.deck, d.deckMin), d.deckMax);
  d.topZ = d.deck - DECK_T - P;
  d.travel = s.roomW - 2 * WALL_GAP - 2 * s.depth;
  d.x0 = WALL_GAP;
  d.railLen = s.roomW - 58;
  d.doorClear = s.roomLen - WALL_GAP - s.len;
  d.xs = Array.from({ length: N_CROSS }, (_, i) => i * (s.len - P) / (N_CROSS - 1));
  d.xt = Array.from({ length: N_TOP }, (_, i) => i * (s.len - P) / (N_TOP - 1));
  return d;
}

function bom(s, d) {
  const cut = [], hw = {};
  const add = (k, q) => { hw[k] = (hw[k] || 0) + q; };
  const pc = (prof, name, len, qty) => cut.push({ prof, name, len: Math.round(len), qty });
  const L = s.len, D = s.depth, n = N_CROSS, nt = N_TOP;
  pc('45×45L', 'base long rail', L, 4);
  pc('45×45L', 'top long rail', L, 4);
  pc('45×45L', 'post (upright)', s.post, 4 * n);
  pc('45×45L', 'base cross', D - 2 * P, 2 * n);
  pc('45×45L', 'top cross', D - 4 * P, 2 * nt);
  pc('30×30', 'lip long', L, 4);
  pc('30×30', 'lip end', D - 2 * P - 2 * LIP, 4);
  add('bracket', 2 * (2 * n + 4 * n + 2 * nt + 2 * n));
  add('cap', 2 * (4 + 4 + 2 * n));
  add('tnut', 4 * n); add('stopbolt', 4 * n); add('clamp', 8 * n);
  add('lipcon', 8);
  add('ply', 2 * Math.ceil(L / 2440) * Math.ceil((D - 2 * P) / 1220));
  add('liner', 2); add('tank', 2);
  if (s.gear === 'rails') {
    pc('45×45L', 'floor rail', d.railLen, n);
    pc('45×45L', 'rail tie', d.xs[1] - d.xs[0] - P, 2 * (n - 1));
    add('bracket', 4 * (n - 1) + 2 * n);
    add('cap', 2 * n); add('foot', 4 * n);
    add('wheel', 4 * n); add('pack', 4 * n);
  } else {
    add('castor', 4 * n);
  }
  if (s.lift === 'crank') {
    const rackLen = s.travel + 100;
    const perMetre = rackLen <= 1000 ? Math.floor(1000 / rackLen) : 0;
    const metres = perMetre ? Math.ceil(4 * n / perMetre) : 4 * n * Math.ceil(rackLen / 1000);
    add(s.rackSrc === 'rs' ? 'rackRS' : 'rackBudget', metres);
    add('pinion', 4 * n);
    add('shaft', Math.ceil(2 * n * (D + 60) / 1000));
    add('pillow', 4 * n); add('sprocket', 2 * n);
    add('chain', Math.ceil(2 * (2 * (d.xs[n - 1] - d.xs[0]) / 1000 + 0.3)));
    add('worm', 2); add('rackfix', 16 * n);
    d.rackLen = rackLen;
  }
  return { cut, hw };
}

function price(b) {
  const lines = [];
  for (const c of b.cut) {
    const rate = c.prof === '30×30' ? PR.p30.v : PR.p45.v;
    lines.push({ grp: 'Profile', name: `${c.prof} ${c.name}`, qty: c.qty, unit: c.len / 1000 * rate + PR.cut.v, s: 1, len: c.len });
  }
  const grpOf = (k) => (['rackBudget', 'rackRS', 'pinion', 'shaft', 'pillow', 'sprocket', 'chain', 'worm', 'rackfix', 'tnut', 'stopbolt', 'clamp'].includes(k) ? 'Height system'
    : ['wheel', 'pack', 'castor', 'foot'].includes(k) ? 'Running gear'
    : ['ply', 'liner', 'tank'].includes(k) ? 'Deck and runoff' : 'Connectors');
  for (const [k, q] of Object.entries(b.hw)) lines.push({ grp: grpOf(k), name: PR[k].n, qty: q, unit: PR[k].v, s: PR[k].s });
  lines.forEach((l) => { l.cost = l.qty * l.unit; });
  return lines;
}

// ---------------------------------------------------------------- 3D
const fig = $('view');
let renderer = null;
try {
  renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  fig.appendChild(renderer.domElement);
} catch (e) {
  renderer = null;
  fig.innerHTML = '<p class="nogl">This browser could not start 3D graphics, so the model is hidden. Sizes, cut list and prices below still work.</p>';
}
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(38, 1, 0.05, 100);
camera.position.set(6.2, 4.6, 3.4);
const controls = new OrbitControls(camera, renderer ? renderer.domElement : document.createElement('div'));
controls.enableDamping = true;
controls.target.set(2.1, 0.6, -1.5);
controls.maxPolarAngle = Math.PI * 0.49;
scene.add(new THREE.HemisphereLight(0xfafff4, 0x6b5434, 1.4));
const sun = new THREE.DirectionalLight(0xffffff, 2.2);
sun.position.set(5, 8, 4); scene.add(sun);

const M = (c, m = 0.1, r = 0.6, o = {}) => new THREE.MeshStandardMaterial({ color: c, metalness: m, roughness: r, ...o });
const MAT = {
  alu: M(0xc8cdd2, 0.75, 0.32), lip: M(0x9aa3ab, 0.7, 0.35), dark: M(0x30353b, 0.5, 0.5),
  ply: M(0xd9b77e, 0, 0.8), liner: M(0x2d3a33, 0, 0.6), bag: M(0x1c1c1c, 0, 0.95),
  stem: M(0x3f7d32, 0, 0.8), leaf: M(0x4f9a3c, 0, 0.7), fruit: M(0xd8342a, 0.05, 0.35),
  floor: M(0xa47e57, 0, 0.9), wall: M(0xe8efe9, 0, 1, { transparent: true, opacity: 0.18, side: THREE.DoubleSide }),
  door: M(0x5b88b5, 0, 0.6, { transparent: true, opacity: 0.55 }),
  steel: M(0x6c7177, 0.8, 0.35), crank: M(0xc8201c, 0.2, 0.5), green: M(0x2e7d4f, 0.3, 0.5),
};
for (const k in MAT) MAT[k].name = k;
const unit = new THREE.BoxGeometry(1, 1, 1);
const cyl = new THREE.CylinderGeometry(1, 1, 1, 24);
const ball = new THREE.SphereGeometry(1, 14, 10);
let group = new THREE.Group(); scene.add(group);

// world mm (x along wall, y across room, z up) -> three metres (x, z, -y): a true rotation, not a mirror
function box(x, y, z, sx, sy, sz, mat) {
  const m = new THREE.Mesh(unit, mat);
  m.scale.set(sx / 1000, sz / 1000, sy / 1000);
  m.position.set((x + sx / 2) / 1000, (z + sz / 2) / 1000, -(y + sy / 2) / 1000);
  group.add(m); return m;
}
function cylinder(cx, cy, cz, r, len, axis, mat) {
  const m = new THREE.Mesh(cyl, mat);
  m.scale.set(r / 1000, len / 1000, r / 1000);
  if (axis === 'x') m.rotation.z = Math.PI / 2;
  if (axis === 'y') m.rotation.x = Math.PI / 2;
  m.position.set(cx / 1000, cz / 1000, -cy / 1000);
  group.add(m); return m;
}
function sphere(cx, cy, cz, r, mat) {
  const m = new THREE.Mesh(ball, mat); m.scale.setScalar(r / 1000);
  m.position.set(cx / 1000, cz / 1000, -cy / 1000); group.add(m);
}
// 45 profile: bar plus dark slot lines on the four faces
function prof(x, y, z, len, axis, size = P, mat = MAT.alu) {
  const sx = axis === 'x' ? len : size, sy = axis === 'y' ? len : size, sz = axis === 'z' ? len : size;
  box(x, y, z, sx, sy, sz, mat);
  const g = size >= 40 ? 8 : 6, e = 0.6;
  if (axis === 'x') { box(x, y + size / 2 - g / 2, z + size - e, len, g, e * 2, MAT.dark); box(x, y + size / 2 - g / 2, z - e, len, g, e * 2, MAT.dark); box(x, y - e, z + size / 2 - g / 2, len, e * 2, g, MAT.dark); box(x, y + size - e, z + size / 2 - g / 2, len, e * 2, g, MAT.dark); }
  if (axis === 'y') { box(x + size / 2 - g / 2, y, z + size - e, g, len, e * 2, MAT.dark); box(x - e, y, z + size / 2 - g / 2, e * 2, len, g, MAT.dark); box(x + size - e, y, z + size / 2 - g / 2, e * 2, len, g, MAT.dark); }
  if (axis === 'z') { box(x + size / 2 - g / 2, y - e, z, g, e * 2, len, MAT.dark); box(x + size / 2 - g / 2, y + size - e, z, g, e * 2, len, MAT.dark); box(x - e, y + size / 2 - g / 2, z, e * 2, g, len, MAT.dark); box(x + size - e, y + size / 2 - g / 2, z, e * 2, g, len, MAT.dark); }
}

function build(s, d) {
  scene.remove(group); group = new THREE.Group(); scene.add(group);
  const L = s.len, D = s.depth, x0 = d.x0, zb = d.baseZ, zt = d.topZ;
  // room
  box(0, 0, -6, s.roomLen, s.roomW, 6, MAT.floor);
  box(0, -20, 0, s.roomLen, 20, 600, MAT.wall); box(0, s.roomW, 0, s.roomLen - DOOR_W - 40, 20, 600, MAT.wall);
  box(s.roomLen - DOOR_W - 40, s.roomW, 0, DOOR_W, 30, 1980, MAT.door);
  box(-20, 0, 0, 20, s.roomW, 600, MAT.wall);

  for (const [t, pull] of [['A', s.pullA], ['B', s.pullB]]) {
    const sy = t === 'A' ? 1 : -1;
    const yw = t === 'A' ? WALL_GAP + pull : s.roomW - WALL_GAP - pull;
    const Y = (yl, size) => (t === 'A' ? yw + yl : yw - yl - size);
    const W = (yl) => yw + sy * yl;
    for (const yl of [0, D - P]) prof(x0, Y(yl, P), zb, L, 'x');
    for (const x of d.xs) prof(x0 + x, Y(P, D - 2 * P), zb, D - 2 * P, 'y');
    d.xs.forEach((x, i) => {
      for (const yl of [0, D - P]) {
        prof(x0 + x, Y(yl, P), zb + P, s.post, 'z');
        box(x0 + x, Y(yl, P), zb + P + s.post, P, P, 4, MAT.dark);
        const ny = yl === 0 ? P : D - P;
        box(x0 + x + 3, Y(ny + (yl === 0 ? 0 : -40), 40), zt - 40, 39, 40, 40, MAT.dark); // shelf bracket
      }
    });
    for (const yl of [P, D - 2 * P]) prof(x0, Y(yl, P), zt, L, 'x');
    for (const x of d.xt) prof(x0 + x, Y(2 * P, D - 4 * P), zt, D - 4 * P, 'y');
    const dz = zt + P;
    box(x0, Y(P, D - 2 * P), dz, L, D - 2 * P, DECK_T, MAT.ply);
    box(x0 + LIP, Y(P + LIP, D - 2 * P - 2 * LIP), dz + DECK_T, L - 2 * LIP, D - 2 * P - 2 * LIP, 1.5, MAT.liner);
    const lz = dz + DECK_T;
    for (const yl of [P, D - P - LIP]) prof(x0, Y(yl, LIP), lz, L, 'x', LIP, MAT.lip);
    for (const x of [0, L - LIP]) prof(x0 + x, Y(P + LIP, D - 2 * P - 2 * LIP), lz, D - 2 * P - 2 * LIP, 'y', LIP, MAT.lip);
    // runoff outlet and tank at the door end
    cylinder(x0 + L - 70, W(P + 60), dz - 60, 12, 120, 'z', MAT.dark);
    box(x0 + L - 260, W(P + 20) - (t === 'A' ? 0 : 200), zb + P, 240, 200, 220, MAT.green);
    // bags + plants, two staggered lines of four
    const pitch = L / 4;
    for (const [frac, off] of [[0.3, 0.25], [0.7, 0.75]]) {
      for (let i = 0; i < 4; i++) {
        const cx = x0 + pitch * (i + off), cy = W(P + (D - 2 * P) * frac), cz = lz;
        cylinder(cx, cy, cz + 140, 150, 280, 'z', MAT.bag);
        cylinder(cx, cy, cz + 280 + 450, 9, 900, 'z', MAT.stem);
        for (let k = 0; k < 5; k++) sphere(cx + Math.sin(k * 2.2) * 90, cy + Math.cos(k * 2.2) * 90, cz + 420 + k * 150, 70, MAT.leaf);
        for (let k = 0; k < 3; k++) sphere(cx + Math.cos(k * 2.1 + i) * 60, cy + Math.sin(k * 2.1 + i) * 60, cz + 380 + k * 90, 32, MAT.fruit);
      }
    }
    // running gear
    for (const x of d.xs) for (const yl of [0, D - P]) {
      if (s.gear === 'rails') cylinder(x0 + x + P / 2, W(yl + P / 2), zb - WHEEL_H / 2, WHEEL_H / 2, 16, 'x', MAT.dark);
      else { box(x0 + x + 2, Y(yl, 0) - (t === 'A' ? 0 : 41) + (t === 'A' ? 2 : 0), CASTOR_H - 4, 41, 41, 4, MAT.dark); cylinder(x0 + x + P / 2, W(yl + P / 2), CASTOR_H * 0.4, CASTOR_H * 0.4, 30, 'x', MAT.dark); }
    }
    // crank lift
    if (s.lift === 'crank') {
      const zs = zt - 22, rackLen = s.travel + 100, rz = Math.max(zb + P, zs - 50 - s.travel / 2);
      const sxs = [];
      d.xs.forEach((x, i) => {
        const fx = i < N_CROSS - 1 ? x0 + x + P : x0 + x, sg = i < N_CROSS - 1 ? 1 : -1;
        const sx = fx + sg * 33; sxs.push(sx);
        for (const yl of [0, D - P]) {
          box(sg === 1 ? fx : fx - 20, W(yl + P / 2) - 10, rz, 20, 20, rackLen, MAT.steel);
          cylinder(sx, W(yl + P / 2), zs, 17, 20, 'y', MAT.steel);
        }
        cylinder(sx, W(D / 2), zs, 6, D + 60, 'y', MAT.steel);
        cylinder(sx, W(D / 2), zs, 32, 6, 'y', MAT.dark);
      });
      const ym = W(D / 2);
      box(sxs[0], ym - 3, zs + 29, sxs[2] - sxs[0], 6, 6, MAT.dark);
      box(sxs[0], ym - 3, zs - 35, sxs[2] - sxs[0], 6, 6, MAT.dark);
      const ymc = W(D / 2 + 60), sx = sxs[2];
      box(sx - 35, ymc - 35, zs - 35, 70, 70, 70, MAT.green);
      cylinder((sx + 35 + x0 + L + 90) / 2, ymc, zs, 6, x0 + L + 90 - sx - 35, 'x', MAT.steel);
      box(x0 + L + 90, ymc - 6, zs - 150, 12, 12, 150, MAT.crank);
      cylinder(x0 + L + 147, ymc, zs - 145, 10, 90, 'x', MAT.crank);
    }
  }
  if (s.gear === 'rails') {
    const y0 = (s.roomW - d.railLen) / 2;
    d.xs.forEach((x) => {
      prof(d.x0 + x, y0, FOOT_H, d.railLen, 'y');
      for (const f of [0.05, 0.33, 0.66, 0.95]) cylinder(d.x0 + x + P / 2, y0 + d.railLen * f, 4, 20, 8, 'z', MAT.dark);
      box(d.x0 + x + 3, WALL_GAP - 43, FOOT_H + P, 39, 43, 5, MAT.dark); box(d.x0 + x + 3, WALL_GAP - 6, FOOT_H + P, 39, 5, 43, MAT.dark);
      box(d.x0 + x + 3, s.roomW - WALL_GAP, FOOT_H + P, 39, 43, 5, MAT.dark); box(d.x0 + x + 3, s.roomW - WALL_GAP + 1, FOOT_H + P, 39, 5, 43, MAT.dark);
    });
    for (let i = 0; i < N_CROSS - 1; i++) {
      const gap = d.xs[i + 1] - d.xs[i] - P;
      prof(d.x0 + d.xs[i] + P, y0, FOOT_H, gap, 'x'); prof(d.x0 + d.xs[i] + P, y0 + d.railLen - P, FOOT_H, gap, 'x');
    }
  }
}

function resize() {
  const w = fig.clientWidth, h = fig.clientHeight;
  if (!renderer || !w || !h) return;
  renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix(); dirty = true;
}
let dirty = true;
controls.addEventListener('change', () => { dirty = true; });
const ro = new ResizeObserver(resize); ro.observe(fig);
(function loop() { if (!renderer) return; requestAnimationFrame(loop); if (controls.update() || dirty) { renderer.render(scene, camera); dirty = false; } })();

// ---------------------------------------------------------------- UI
const gbp = (v) => '£' + v.toLocaleString('en-GB', { minimumFractionDigits: 0, maximumFractionDigits: 0 });
const gbp2 = (v) => '£' + v.toLocaleString('en-GB', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const esc = (t) => String(t).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const SL = [
  ['len', 'Table length', 1500, 3600, 10], ['depth', 'Table depth', 600, 1200, 10], ['post', 'Upright height', 600, 1800, 10],
  ['deck', 'Deck height', 200, 1900, 5], ['travel', 'Crank travel', 300, 1000, 10],
  ['pullA', 'Pull out table A', 0, 1200, 10], ['pullB', 'Pull out table B', 0, 1200, 10],
  ['roomLen', 'Room length', 3000, 6000, 10], ['roomW', 'Room width', 2400, 4500, 10],
];
let lastLines = [], lastCut = [];

function update() {
  const d = derive(S);
  if (S.deck !== d.deck) S.deck = d.deck;
  const maxPull = Math.max(0, d.travel);
  S.pullA = Math.min(S.pullA, maxPull); S.pullB = Math.min(S.pullB, Math.max(0, maxPull - S.pullA));
  for (const [k, , min, max] of SL) {
    const el = $('r-' + k); const o = $('o-' + k);
    if (k === 'deck') { el.min = d.deckMin; el.max = d.deckMax; }
    if (k === 'pullA') el.max = maxPull;
    if (k === 'pullB') el.max = Math.max(0, maxPull - S.pullA);
    el.value = S[k]; o.textContent = Math.round(S[k]).toLocaleString('en-GB') + ' mm';
  }
  $('row-travel').hidden = S.lift !== 'crank';
  $('row-rack').hidden = S.lift !== 'crank';
  const b = bom(S, d); const lines = price(b); lastLines = lines; lastCut = b.cut;
  const total = lines.reduce((a, l) => a + l.cost, 0);
  const sup = lines.filter((l) => l.s).reduce((a, l) => a + l.cost, 0);
  $('total').textContent = gbp(total);
  $('totalvat').textContent = gbp(total * 1.2);
  $('supplier').textContent = gbp(sup);
  $('est').textContent = gbp(total - sup);
  const groups = ['Profile', 'Connectors', 'Running gear', 'Height system', 'Deck and runoff'];
  $('groups').innerHTML = groups.map((g) => {
    const v = lines.filter((l) => l.grp === g).reduce((a, l) => a + l.cost, 0);
    return `<div class="gr"><span>${g}</span><span class="bar"><i style="width:${(v / total * 100).toFixed(1)}%"></i></span><b>${gbp(v)}</b></div>`;
  }).join('');
  const metres = b.cut.reduce((a, c) => a + c.len * c.qty, 0) / 1000;
  $('cut').innerHTML = b.cut.map((c) => `<tr><td>${esc(c.prof)}</td><td>${esc(c.name)}</td><td class="n">${c.len.toLocaleString('en-GB')}</td><td class="n">${c.qty}</td><td class="n">${gbp2(c.qty * (c.len / 1000 * (c.prof === '30×30' ? PR.p30.v : PR.p45.v) + PR.cut.v))}</td></tr>`).join('')
    + `<tr class="sum"><td colspan="3">${b.cut.reduce((a, c) => a + c.qty, 0)} lengths, ${metres.toFixed(1)} m</td><td></td><td class="n">${gbp2(lines.filter((l) => l.grp === 'Profile').reduce((a, l) => a + l.cost, 0))}</td></tr>`;
  $('hw').innerHTML = lines.filter((l) => l.grp !== 'Profile').map((l) => `<tr><td>${esc(l.grp)}</td><td>${esc(l.name)}${l.s ? '' : ' <span class="est" title="estimate">est.</span>'}</td><td class="n">${l.qty}</td><td class="n">${gbp2(l.unit)}</td><td class="n">${gbp2(l.cost)}</td></tr>`).join('');
  const warn = [];
  if (d.travel < 600) warn.push(`Each table can only move ${Math.max(0, d.travel)} mm before it meets the other one. Reduce the depth for more access.`);
  if (S.gear === 'rails' && d.railLen > 3000) warn.push(`Floor rails are ${d.railLen} mm: the supplier adds a long-length charge over 3,000 mm.`);
  if (S.len > 3000) warn.push(`Lengths over 3,000 mm (${S.len} mm rails) carry the supplier's long-length charge.`);
  if (WALL_GAP + S.len > S.roomLen - DOOR_W - 40) warn.push('Table B runs across the door opening.');
  if (S.len > 3400) warn.push('Spans between posts are over 1.6 m: expect more sag; consider a fourth pair of posts.');
  if (S.post < S.deck - d.baseZ - P - DECK_T + 1) warn.push('Deck is above the top of the uprights.');
  $('warn').innerHTML = warn.length ? warn.map((w) => `<li>${esc(w)}</li>`).join('') : '<li class="ok">No clashes or supplier surcharges.</li>';
  $('facts').innerHTML = [
    ['Deck range', `${Math.round(d.deckMin)}–${Math.round(d.deckMax)} mm`],
    ['Access gap', `${Math.max(0, d.travel)} mm`],
    ['Clear at door end', `${Math.round(d.doorClear)} mm`],
    ['Loaded top, each', `≈ ${Math.round(8 * 22 + (S.len / 1000) * (S.depth / 1000) * 11 + (2 * S.len + 4 * (S.depth - 4 * P)) / 1000 * 1.6 + 7)} kg`],
  ].map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join('');
  build(S, d); dirty = true;
}

$('sliders').innerHTML = SL.map(([k, label, min, max, step]) => `<label class="sl" id="row-${k}"><span>${label}</span><output id="o-${k}"></output><input type="range" id="r-${k}" min="${min}" max="${max}" step="${step}"></label>`).join('');
for (const [k] of SL) $('r-' + k).addEventListener('input', (e) => { S[k] = +e.target.value; update(); });
document.querySelectorAll('input[name=lift],input[name=gear]').forEach((el) => el.addEventListener('change', (e) => { S[e.target.name] = e.target.value; update(); }));
$('rack').addEventListener('change', (e) => { S.rackSrc = e.target.value; update(); });
$('reset').addEventListener('click', () => { Object.assign(S, { len: 3050, depth: 1000, post: 1500, deck: 750, pullA: 0, pullB: 0, travel: 600, roomLen: 4267, roomW: 3048 }); update(); });
$('copy').addEventListener('click', async () => {
  const txt = ['CUT LIST', ...lastCut.map((c) => `${c.qty} x ${c.prof} ${c.name} @ ${c.len} mm`), '', 'HARDWARE', ...lastLines.filter((l) => l.grp !== 'Profile').map((l) => `${l.qty} x ${l.name}${l.s ? '' : ' (estimate)'}`), '', `Total ex VAT ${$('total').textContent}`].join('\n');
  try { await navigator.clipboard.writeText(txt); $('copy').textContent = 'Copied'; } catch (e) { $('copy').textContent = 'Copy blocked'; }
  setTimeout(() => { $('copy').textContent = 'Copy order list'; }, 1600);
});
$('views').addEventListener('click', (e) => {
  const v = e.target.dataset.v; if (!v) return;
  const c = { iso: [6.2, 4.6, 3.4], front: [2.1, 1.2, 4.2], end: [7.6, 1.2, -1.5], top: [2.1, 7.5, -1.51] }[v];
  camera.position.set(...c); controls.target.set(2.1, 0.6, -1.5); dirty = true;
});
// ---- export: GLB (any 3D viewer), OBJ and STL in mm, Z up, same axes as the FreeCAD model
// plants, grow bags and the room shell stay out of the export: it is the frame for KJN to look over
const SKIP = new Set(['bag', 'stem', 'leaf', 'fruit', 'floor', 'wall', 'door']);
const keep = (o) => o.isMesh && !SKIP.has(o.material.name);
function meshTris(cb) {
  group.updateMatrixWorld(true);
  const v = new THREE.Vector3();
  group.traverse((o) => {
    if (!keep(o)) return;
    const pos = o.geometry.attributes.position, idx = o.geometry.index;
    const n = idx ? idx.count : pos.count, pts = [];
    for (let i = 0; i < n; i++) {
      v.fromBufferAttribute(pos, idx ? idx.getX(i) : i).applyMatrix4(o.matrixWorld);
      pts.push([v.x * 1000, -v.z * 1000, v.y * 1000]);
    }
    cb(o.material.name || 'part', pts);
  });
}
function toObjStl() {
  const byMat = {}; let tris = 0;
  meshTris((name, pts) => { (byMat[name] ||= []).push(pts); tris += pts.length / 3; });
  const f = (x) => (Math.round(x * 100) / 100).toString();
  const obj = ['# Greenhouse tables, millimetres, Z up', `mtllib greenhouse-tables.mtl`]; let vi = 1;
  const stl = new DataView(new ArrayBuffer(84 + tris * 50)); stl.setUint32(80, tris, true); let off = 84;
  const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3();
  for (const [name, list] of Object.entries(byMat)) {
    obj.push(`g ${name}`, `usemtl ${name}`);
    for (const pts of list) {
      for (const p of pts) obj.push(`v ${f(p[0])} ${f(p[1])} ${f(p[2])}`);
      for (let i = 0; i < pts.length; i += 3) {
        obj.push(`f ${vi + i} ${vi + i + 1} ${vi + i + 2}`);
        a.fromArray(pts[i]); b.fromArray(pts[i + 1]); c.fromArray(pts[i + 2]);
        const nrm = b.clone().sub(a).cross(c.clone().sub(a)).normalize();
        for (const q of [nrm, a, b, c]) { stl.setFloat32(off, q.x, true); stl.setFloat32(off + 4, q.y, true); stl.setFloat32(off + 8, q.z, true); off += 12; }
        off += 2;
      }
      vi += pts.length;
    }
  }
  const mtl = Object.keys(byMat).map((k) => { const col = MAT[k] ? MAT[k].color : new THREE.Color(0.7, 0.7, 0.7); return `newmtl ${k}\nKd ${col.r.toFixed(3)} ${col.g.toFixed(3)} ${col.b.toFixed(3)}${MAT[k] && MAT[k].transparent ? `\nd ${MAT[k].opacity}` : ''}`; }).join('\n\n');
  return { obj: obj.join('\n') + '\n', mtl: mtl + '\n', stl: new Uint8Array(stl.buffer) };
}
function toGlb() {
  return new Promise((res, rej) => new GLTFExporter().parse((() => { const g = new THREE.Group(); group.updateMatrixWorld(true); group.traverse((o) => { if (keep(o)) { const m = new THREE.Mesh(o.geometry, o.material); m.applyMatrix4(o.matrixWorld); g.add(m); } }); return g; })(), (r) => res(new Uint8Array(r)), rej, { binary: true }));
}
let downloads = null;
if (window.claude && window.claude.use) window.claude.use('downloads').then((d) => { downloads = d; }).catch(() => {});
$('export').addEventListener('click', async () => {
  const btn = $('export'), say = (t) => { btn.textContent = t; setTimeout(() => { btn.textContent = 'Export 3D model'; }, 2400); };
  btn.textContent = 'Building…';
  try {
    const { obj, mtl, stl } = toObjStl();
    const glb = await toGlb();
    const tag = `${S.len}x${S.depth}-post${S.post}-${S.lift}-${S.gear}`;
    const readme = `Greenhouse tables 3D model (${tag})\n\nAll files show both tables, floor rails and lift parts at the current slider settings. Plants, grow bags and the room are left out.\n\ngreenhouse-tables.obj + .mtl  millimetres, Z up, X along the long wall, Y across the room. FreeCAD: File > Import, choose the .obj (Mesh). Groups are by material (alu, steel, ply...).\ngreenhouse-tables.stl  the same geometry as one mesh, millimetres.\ngreenhouse-tables.glb  colours and parts for any 3D viewer (metres, Y up as glTF expects).\n\nThese are display meshes (profiles drawn as plain bars), not solid CAD bodies. Use the FreeCAD model for real profile sections.\n`;
    const zip = zipSync({ 'greenhouse-tables.obj': strToU8(obj), 'greenhouse-tables.mtl': strToU8(mtl), 'greenhouse-tables.stl': stl, 'greenhouse-tables.glb': glb, 'README.txt': strToU8(readme) }, { level: 6 });
    const filename = `greenhouse-tables-3d-${tag}.zip`;
    if (downloads) {
      try { await downloads.save({ filename, data: new Blob([zip]) }); say('Saved'); }
      catch (e) { say(e && e.code === 'declined' ? 'Cancelled' : 'Save not available here'); }
    } else if (window.claude) {
      say('Save not available here');
    } else {
      const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([zip], { type: 'application/zip' })); a.download = filename;
      document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000); say('Downloaded');
    }
  } catch (e) { say('Export failed'); }
});
update();
