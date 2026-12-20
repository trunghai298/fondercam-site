// A film page's canister in 3D: the same mesh and label as the app (home/canister3d.js), laid
// exactly over the page's canister image. It turns once to show it is real, then you can drag or
// swipe it round its vertical axis, with a little inertia, to read the back of the label. At rest it
// sways slowly either side of where it was left and floats gently, and stops while you hold it.
//
// The image stays the page's picture: the 3D loads when the browser is idle (or on the first touch
// of the canister), only with motion allowed, WebGL2 and no Save-Data, and anything that fails, a
// lost context included, leaves the image showing. Frames are drawn only while it is on screen.
import { addLights, loadImage, loadProfile, makeCanister } from '/home/canister3d.js';

const wrap = document.querySelector('.film-canister-wrap');
const poster = wrap && wrap.querySelector('.film-canister');
const conn = navigator.connection;
const allowed = poster && !matchMedia('(prefers-reduced-motion: reduce)').matches
  && 'WebGL2RenderingContext' in window && !(conn && conn.saveData);

if (allowed) {
  let started = false;
  const go = () => {
    if (started) return;
    started = true;
    start().catch((e) => { console.warn('film3d:', e); wrap.classList.remove('film3d-on'); });
  };
  poster.addEventListener('pointerdown', go, { once: true });
  const idle = () => (window.requestIdleCallback ? requestIdleCallback(go, { timeout: 2500 }) : setTimeout(go, 600));
  if (document.readyState === 'complete') idle(); else addEventListener('load', idle, { once: true });
}

async function start() {
  const film = poster.dataset.film;
  const [THREE, profile, labelImg] = await Promise.all([
    import('/vendor/three/0.185.0/three.module.min.js'), loadProfile(film), loadImage(`/img/films3d/${film}.webp`),
  ]);

  const canvas = document.createElement('canvas');
  canvas.className = 'film3d';
  canvas.setAttribute('aria-hidden', 'true');
  wrap.append(canvas);
  const gl = canvas.getContext('webgl2', { alpha: true, antialias: true, premultipliedAlpha: true });
  if (!gl) { canvas.remove(); throw new Error('no WebGL2'); }
  const renderer = new THREE.WebGLRenderer({ canvas, context: gl, alpha: true, antialias: true });
  renderer.setClearColor(0x000000, 0);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  canvas.addEventListener('webglcontextlost', (e) => { e.preventDefault(); wrap.classList.remove('film3d-on'); }, { once: true });

  // World units are the canvas's CSS pixels on the z = 0 plane.
  const scene = new THREE.Scene();
  const FOV = 14, camera = new THREE.PerspectiveCamera(FOV, 1, 10, 20000);
  addLights(THREE, scene);
  const { group: can } = makeCanister(THREE, renderer, profile, labelImg);
  scene.add(can);

  // Lay the canister over the image: the profile says where it sits in its square art.
  function layout() {
    const cr = canvas.getBoundingClientRect(), pr = poster.getBoundingClientRect();
    const W = Math.max(1, cr.width), H = Math.max(1, cr.height);
    renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 2)); renderer.setSize(W, H, false);
    camera.aspect = W / H; camera.position.set(0, 0, H / 2 / Math.tan(FOV / 2 * Math.PI / 180)); camera.lookAt(0, 0, 0); camera.updateProjectionMatrix();
    const a = profile.art, k = pr.height / a.size, canH = (a.bottom - a.top) * k;
    can.scale.setScalar(canH / 2);
    baseY = H / 2 - (pr.top - cr.top + (a.top + a.bottom) / 2 * k);
    can.position.set(pr.left - cr.left + a.centre * k - W / 2, baseY, 0);
    render();
  }

  // Turning: one intro turn, then drag with inertia. Angles in radians about the vertical axis.
  // At rest: a slow sway either side of where it was left and a gentle float, easing in once it
  // settles and stopping the moment you take hold of it.
  const SWAY = 0.26, SWAY_T = 8;                         // radians (about 15°) either way, seconds a full sway
  const FLOAT = 0.018, FLOAT_T = 5;                      // share of the canister's height, seconds a full float
  let angle = 0, vel = 0, dragging = false, lastX = 0, lastT = 0, raf = 0, intro = performance.now();
  let idle = 0, sway = 0, lift = 0, last = 0, baseY = 0, onScreen = true;
  const INTRO = 1.6;
  const ease = (x) => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2);
  const render = () => {
    can.rotation.y = angle + sway;
    can.position.y = baseY + lift * FLOAT * can.scale.x * 2 * Math.sin(performance.now() / 1000 / FLOAT_T * Math.PI * 2);
    renderer.render(scene, camera);
  };
  function tick(now) {
    raf = 0;
    const s = (now - intro) / 1000;
    if (intro && s < INTRO) {
      angle = -Math.PI * 2 * Math.pow(1 - s / INTRO, 3);     // one turn, easing out to the front
    } else {
      if (intro) { intro = 0; angle = 0; }
      if (!dragging) { angle += vel; vel *= 0.94; }
      if (dragging || Math.abs(vel) > 0.0004) idle = 0;
      else if (!idle) { vel = 0; idle = now; }
    }
    const dt = last ? Math.min(0.1, (now - last) / 1000) : 0; last = now;
    const since = (now - idle) / 1000;
    sway = idle ? SWAY * ease(Math.min(1, since / 1.5)) * Math.sin(since / SWAY_T * Math.PI * 2) : 0;
    lift += ((idle ? 1 : 0) - lift) * (1 - Math.exp(-dt / (idle ? 0.6 : 0.2)));
    if (lift < 0.01) lift = 0;                           // held: quite still within a few frames
    render();
    if (onScreen) raf = requestAnimationFrame(tick);
    else last = 0;
  }
  const wake = () => { if (!raf) raf = requestAnimationFrame(tick); };
  // Off screen it stops drawing, and picks up again when it comes back.
  new IntersectionObserver(([e]) => { onScreen = e.isIntersecting; if (onScreen) wake(); }).observe(wrap);

  canvas.addEventListener('pointerdown', (e) => {
    angle += sway; sway = 0; idle = 0;                   // take it from where the sway had it
    dragging = true; intro = 0; vel = 0; lastX = e.clientX; lastT = e.timeStamp;
    canvas.setPointerCapture(e.pointerId); wrap.classList.add('film3d-grab'); wake();
  });
  canvas.addEventListener('pointermove', (e) => {
    if (!dragging) return;
    const r = can.scale.x * 0.47;                         // the body's radius in px: a drag of r turns it ~1 radian
    const d = (e.clientX - lastX) / r, dt = Math.max(1, e.timeStamp - lastT);
    angle += d; vel = d / dt * 16; lastX = e.clientX; lastT = e.timeStamp;
  });
  const release = () => { if (!dragging) return; dragging = false; wrap.classList.remove('film3d-grab'); wake(); };
  canvas.addEventListener('pointerup', release);
  canvas.addEventListener('pointercancel', release);

  layout();
  // Cross-fade: the canvas takes over from the image only once it has drawn.
  wrap.classList.add('film3d-on');
  intro = performance.now(); wake();
  let rt = 0;
  addEventListener('resize', () => { clearTimeout(rt); rt = setTimeout(layout, 120); });
}
