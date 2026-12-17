// /films/: take a film off the shelf. A click on a canister opens a panel with the film's line, its
// recipes and a link to its page, instead of going straight to the page. With motion allowed, WebGL2
// and no Save-Data, the app's own 3D canister (home/canister3d.js) comes out of its slot on the shelf,
// turns once and lands in the panel, where it can be dragged round; closing puts it back in its slot.
//
// Without this script every canister is a plain link to its film's page. Without the 3D, or if any of
// it fails (a lost context included), the panel shows the canister's picture instead.
import { addLights, loadImage, loadProfile, makeCanister } from '/home/canister3d.js';

const shelf = document.querySelector('.shelf');
const dialog = document.querySelector('.shelf-pick');
const DATA = JSON.parse(document.getElementById('shelf-data').textContent);
const L = JSON.parse(document.getElementById('shelf-labels').textContent);
const conn = navigator.connection;
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
const allow3d = !reduced && 'WebGL2RenderingContext' in window && !(conn && conn.saveData);
const CLOSE = 300;                                 // ms: the card's own way out (recipes/page.css, pick-out)

const FLY = 0.8;                                   // seconds, out of the slot or back into it
const LATE = 450;                                  // ms: assets slower than this skip the flight and turn in place
const clamp = (x) => Math.min(1, Math.max(0, x));
const ease = (x) => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2);
// At rest the canister is never quite still: a slow sway either side of where it was left and a
// gentle float, both easing in once it settles and stopping the moment you take hold of it.
const SWAY = 0.26, SWAY_T = 8;                     // radians (about 15°) either way, seconds a full sway
const FLOAT = 0.018, FLOAT_T = 5;                  // share of the canister's height, seconds a full float

function el(tag, attrs, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) n.setAttribute(k, v);
  for (const k of kids) if (k != null) n.append(k);
  return n;
}

// ---------------------------------------------------------------- the panel

let session = null;                                // the film that is out: { fid, link, card, stage, ... }

function card(fid) {
  const d = DATA[fid];
  const close = el('button', { class: 'pick-close', type: 'button', 'aria-label': L.close }, '×');
  const poster = el('img', { class: 'pick-img', src: `/img/films/${fid}.webp`, width: '320', height: '320', alt: '' });
  const stage = el('div', { class: 'pick-stage' }, poster, el('p', { class: 'pick-drag', 'aria-hidden': 'true' }, L.drag));
  const text = el('div', { class: 'pick-text' },
    d.coming ? el('p', { class: 'kicker' }, L.soon) : null,
    el('h2', { id: 'shelf-pick-name' }, d.name),
    el('p', { class: 'lead' }, d.line),
    el('h3', {}, L.recipes),
    el('ul', { class: 'pick-recipes' }, ...d.recipes.map((r) => el('li', {}, el('a', { href: r.href }, r.name)))),
    el('a', { class: 'pick-open', href: d.href }, `${L.open} →`));
  const c = el('div', { class: 'pick-card' }, close, stage, text);
  close.addEventListener('click', putBack);
  return { card: c, stage, poster };
}

function takeOut(link) {
  const fid = link.dataset.film;
  const { card: c, stage, poster } = card(fid);
  session = { fid, link, li: link.parentElement, card: c, stage, poster, t0: performance.now() };
  dialog.replaceChildren(c);
  document.documentElement.classList.add('shelf-open');
  dialog.showModal();
  if (allow3d) start3d(session).catch((e) => { console.warn('shelf:', e); drop3d(session); });
}

function putBack() {
  const s = session;
  if (!s || s.closing) return;
  s.closing = true;
  // The card sinks away at once; the room clears while the canister flies home, or with the card
  // when there is no canister in flight.
  const flying = s.can && s.phase !== 'gone';
  dialog.classList.add('closing');
  dialog.classList.toggle('quick', !flying);
  if (flying) {
    s.a0 = s.angle + s.sway; s.sway = 0; s.idle = 0; s.phase = 'out'; s.p0 = performance.now(); s.from = slotOf(s); s.dragging = false;
    s.li.classList.add('shelf-out'); wake();
  }
  else setTimeout(() => finish(s), reduced ? 0 : CLOSE);
}

function finish(s) {
  drop3d(s);
  if (session === s) session = null;
  dialog.close();
  dialog.classList.remove('closing', 'quick');
  dialog.replaceChildren();
  document.documentElement.classList.remove('shelf-open');
  s.link.focus({ preventScroll: true });
}

shelf.addEventListener('click', (e) => {
  const link = e.target.closest('.shelf-can');
  if (!link || !dialog.showModal || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  e.preventDefault();
  takeOut(link);
});
dialog.addEventListener('cancel', (e) => { e.preventDefault(); putBack(); });            // Esc
dialog.addEventListener('click', (e) => { if (e.target === dialog) putBack(); });       // outside the card

// ---------------------------------------------------------------- the 3D canister

let engine = null, enginePromise = null;
const assets = new Map();

function getEngine() {
  enginePromise ??= (async () => {
    const THREE = await import('/vendor/three/0.185.0/three.module.min.js');
    const canvas = el('canvas', { class: 'shelf-fly', 'aria-hidden': 'true' });
    const gl = canvas.getContext('webgl2', { alpha: true, antialias: true, premultipliedAlpha: true });
    if (!gl) throw new Error('no WebGL2');
    const renderer = new THREE.WebGLRenderer({ canvas, context: gl, alpha: true, antialias: true });
    renderer.setClearColor(0x000000, 0);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(14, 1, 10, 20000);
    addLights(THREE, scene);
    canvas.addEventListener('webglcontextlost', (e) => {
      e.preventDefault(); engine = null; enginePromise = null; if (session) drop3d(session);
    }, { once: true });
    engine = { THREE, canvas, renderer, scene, camera };
    return engine;
  })();
  return enginePromise.catch((e) => { enginePromise = null; throw e; });
}

function getAssets(fid) {
  if (!assets.has(fid)) {
    const p = Promise.all([loadProfile(fid), loadImage(`/img/films3d/${fid}.webp`)]);
    p.catch(() => assets.delete(fid));
    assets.set(fid, p);
  }
  return assets.get(fid);
}

// The canvas fills the screen and its world units are CSS pixels on the z = 0 plane, so a canister
// can be laid over any picture of it: the profile says where the canister sits in its square art.
function fit() {
  const { renderer, camera } = engine, W = innerWidth, H = innerHeight;
  renderer.setPixelRatio(Math.min(devicePixelRatio || 1, W < 700 ? 1.5 : 2)); renderer.setSize(W, H, false);
  camera.aspect = W / H; camera.position.set(0, 0, H / 2 / Math.tan(7 * Math.PI / 180)); camera.lookAt(0, 0, 0); camera.updateProjectionMatrix();
}
function over(img, profile) {
  const r = img.getBoundingClientRect(), a = profile.art, k = r.height / a.size;
  return { x: r.left + a.centre * k - innerWidth / 2, y: innerHeight / 2 - (r.top + (a.top + a.bottom) / 2 * k), h: (a.bottom - a.top) * k };
}
const slotOf = (s) => over(s.link.querySelector('.shelf-img'), s.profile);

async function start3d(s) {
  const [eng, [profile, img]] = await Promise.all([getEngine(), getAssets(s.fid)]);
  if (session !== s || s.closing) return;
  const { THREE, canvas, renderer, scene } = eng;
  s.profile = profile;
  s.can = makeCanister(THREE, renderer, profile, img).group;
  scene.add(s.can);
  dialog.append(canvas);
  fit();
  s.to = over(s.poster, profile);
  s.inPlace = performance.now() - s.t0 > LATE;                       // slow assets: turn in place, no flight
  s.from = s.inPlace ? s.to : slotOf(s);
  s.angle = 0; s.vel = 0; s.phase = 'in'; s.p0 = performance.now();
  s.idle = 0; s.sway = 0; s.lift = 0; s.last = 0;
  s.card.classList.add('pick-3d');
  if (!s.inPlace) s.li.classList.add('shelf-out');
  // And once more when the card has stopped, in case the flight landed first.
  s.card.addEventListener('animationend', (e) => {
    if (e.target !== s.card || session !== s || !s.can || s.phase !== 'rest') return;
    s.to = s.from = over(s.poster, s.profile); wake();
  });
  bindDrag(s);
  wake();
}

function drop3d(s) {
  s.phase = 'gone';
  s.card.classList.remove('pick-3d');
  s.li.classList.remove('shelf-out');
  if (s.can && engine) {
    engine.scene.remove(s.can);
    s.can.traverse((o) => { if (o.isMesh) { o.geometry.dispose(); if (o.material.map) o.material.map.dispose(); o.material.dispose(); } });
    engine.renderer.clear();
  }
  s.can = null;
  if (engine) engine.canvas.remove();
}

function bindDrag(s) {
  let lastX = 0, lastT = 0;
  s.stage.addEventListener('pointerdown', (e) => {
    if (s.phase !== 'rest') return;
    s.angle += s.sway; s.sway = 0; s.idle = 0;          // take it from where the sway had it
    s.dragging = true; s.vel = 0; lastX = e.clientX; lastT = e.timeStamp;
    s.stage.setPointerCapture(e.pointerId); wake();
  });
  s.stage.addEventListener('pointermove', (e) => {
    if (!s.dragging) return;
    const d = (e.clientX - lastX) / (s.to.h * 0.235), dt = Math.max(1, e.timeStamp - lastT);   // a body radius ≈ 1 radian
    s.angle += d; s.vel = d / dt * 16; lastX = e.clientX; lastT = e.timeStamp;
  });
  const up = () => { if (s.dragging) { s.dragging = false; wake(); } };
  s.stage.addEventListener('pointerup', up);
  s.stage.addEventListener('pointercancel', up);
}

let raf = 0;
const wake = () => { if (!raf) raf = requestAnimationFrame(frame); };

function frame(now) {
  raf = 0;
  const s = session;
  if (!s || !s.can || !engine) return;
  let t, z = 0;
  // The card rises into place as the canister flies (recipes/page.css, pick-in): keep the landing spot
  // on the card's picture as it moves, so the canister settles where the picture finally is.
  if (s.phase === 'in') { s.to = over(s.poster, s.profile); if (s.inPlace) s.from = s.to; }
  if (s.phase === 'in' || s.phase === 'out') {
    // t runs 0 (in the slot) to 1 (in the panel); the canister comes towards you on the way and turns
    // once, so it leaves and arrives label-front, matching the picture on the shelf.
    const u = clamp((now - s.p0) / 1000 / FLY), e = ease(u);
    t = s.phase === 'in' ? e : 1 - e;
    s.angle = s.phase === 'in' ? -Math.PI * 2 * (1 - e) : s.a0 + (Math.PI * 2 - s.a0) * e;
    z = Math.sin(t * Math.PI) * s.to.h * 0.8 * (s.phase === 'in' && s.inPlace ? 0 : 1);
    if (u >= 1) {
      if (s.phase === 'out') { finish(s); return; }
      s.phase = 'rest'; s.angle = 0;
    }
  } else {
    t = 1;
    if (!s.dragging) { s.angle += s.vel; s.vel *= 0.94; }
    if (s.dragging || Math.abs(s.vel) > 0.0004) s.idle = 0;
    else if (!s.idle) { s.vel = 0; s.angle = ((s.angle % (Math.PI * 2)) + Math.PI * 3) % (Math.PI * 2) - Math.PI; s.idle = now; }
  }
  // Idle life: the sway starts from nothing where it settled; the float fades in and out with it.
  const dt = s.last ? Math.min(0.1, (now - s.last) / 1000) : 0; s.last = now;
  const since = (now - s.idle) / 1000;
  s.sway = s.idle ? SWAY * ease(clamp(since / 1.5)) * Math.sin(since / SWAY_T * Math.PI * 2) : 0;
  s.lift += ((s.idle ? 1 : 0) - s.lift) * (1 - Math.exp(-dt / (s.idle ? 0.6 : 0.2)));
  if (s.lift < 0.01) s.lift = 0;                     // held: quite still within a few frames
  const A = s.from, B = s.to, h = A.h + (B.h - A.h) * t;
  const lift = s.lift * FLOAT * h * Math.sin(now / 1000 / FLOAT_T * Math.PI * 2);
  s.can.position.set(A.x + (B.x - A.x) * t, A.y + (B.y - A.y) * t + lift, z);
  s.can.scale.setScalar(h / 2);
  s.can.rotation.set(0.08 * Math.sin(t * Math.PI), s.angle + s.sway, 0);
  engine.renderer.render(engine.scene, engine.camera);
  raf = requestAnimationFrame(frame);                // runs while the panel is open; finish() ends it
}

let rt = 0;
addEventListener('resize', () => {
  clearTimeout(rt);
  rt = setTimeout(() => { const s = session; if (engine && s && s.can) { fit(); s.to = over(s.poster, s.profile); if (s.phase === 'rest') s.from = s.to; wake(); } }, 120);
});

// Warm up: three.js once the page is idle, a film's label as the pointer reaches it.
if (allow3d) {
  const idle = () => (window.requestIdleCallback ? requestIdleCallback(() => getEngine().catch(() => {}), { timeout: 3000 }) : setTimeout(() => getEngine().catch(() => {}), 800));
  if (document.readyState === 'complete') idle(); else addEventListener('load', idle, { once: true });
  shelf.addEventListener('pointerover', (e) => { const a = e.target.closest('.shelf-can'); if (a) getAssets(a.dataset.film).catch(() => {}); });
  shelf.addEventListener('focusin', (e) => { const a = e.target.closest('.shelf-can'); if (a) getAssets(a.dataset.film).catch(() => {}); });
}
