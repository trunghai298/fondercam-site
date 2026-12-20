// The Film Roll chapter's canister in 3D: the same mesh and label as the hero and the film pages
// (home/canister3d.js), laid over the flat canister that home.js moves through the scene (into the
// camera back's chamber, then into the tank). Each frame it follows that picture's box and opacity,
// and turns by Home.roll.spin, which the scroll sets.
//
// An add-on only: it loads when the chapter comes near, with motion allowed, WebGL2 and no
// Save-Data, and anything that fails (a lost context included) leaves the flat canister showing.
// It draws only while the chapter is on screen and something has changed.
import { addLights, loadImage, loadProfile, makeCanister } from './canister3d.js';

const root = document.documentElement;
const stage = document.querySelector('#ch2b .roll-stage');
const poster = stage && stage.querySelector('.roll-canister');
const conn = navigator.connection;
const allowed = poster && root.classList.contains('motion') && 'WebGL2RenderingContext' in window && !(conn && conn.saveData);

if (allowed) {
  const near = new IntersectionObserver(([e]) => {
    if (!e.isIntersecting) return;
    near.disconnect();
    start().catch((err) => { console.warn('roll3d:', err); root.classList.remove('roll3d-on'); });
  }, { rootMargin: '150% 0px' });
  near.observe(stage);
}

async function start() {
  const film = poster.dataset.film;
  const [THREE, profile, labelImg] = await Promise.all([
    import('/vendor/three/0.185.0/three.module.min.js'), loadProfile(film), loadImage(`/img/films3d/${film}.webp`),
  ]);

  const canvas = document.createElement('canvas');
  canvas.className = 'roll3d-canvas';
  canvas.setAttribute('aria-hidden', 'true');
  poster.after(canvas);
  const gl = canvas.getContext('webgl2', { alpha: true, antialias: true, premultipliedAlpha: true });
  if (!gl) { canvas.remove(); throw new Error('no WebGL2'); }
  const renderer = new THREE.WebGLRenderer({ canvas, context: gl, alpha: true, antialias: true });
  renderer.setClearColor(0x000000, 0);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  canvas.addEventListener('webglcontextlost', (e) => {
    e.preventDefault(); root.classList.remove('roll3d-on'); canvas.remove(); stopped = true;
  }, { once: true });

  // World units are the canvas's CSS pixels on the z = 0 plane.
  const scene = new THREE.Scene();
  const FOV = 14, camera = new THREE.PerspectiveCamera(FOV, 1, 10, 20000);
  addLights(THREE, scene);
  const { group: can } = makeCanister(THREE, renderer, profile, labelImg);
  scene.add(can);

  let W = 0, H = 0, last = '', raf = 0, onScreen = true, stopped = false;
  function size() {
    const cr = canvas.getBoundingClientRect();
    W = Math.max(1, cr.width); H = Math.max(1, cr.height);
    renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 2)); renderer.setSize(W, H, false);
    camera.aspect = W / H; camera.position.set(0, 0, H / 2 / Math.tan(FOV / 2 * Math.PI / 180)); camera.lookAt(0, 0, 0); camera.updateProjectionMatrix();
    last = '';
  }

  // Lay the canister over the flat picture: the profile says where it sits in its square art.
  function frame() {
    raf = 0;
    if (stopped) return;
    const cr = canvas.getBoundingClientRect(), pr = poster.getBoundingClientRect();
    const opacity = getComputedStyle(poster).opacity;
    const spin = (window.FonderHome && window.FonderHome.roll && window.FonderHome.roll.spin) || 0;
    const key = [pr.left - cr.left, pr.top - cr.top, pr.height, opacity, spin.toFixed(4)].map((v) => Math.round(v * 100)).join();
    if (key !== last) {
      last = key;
      const a = profile.art, k = pr.height / a.size, canH = (a.bottom - a.top) * k;
      can.scale.setScalar(canH / 2);
      can.position.set(pr.left - cr.left + a.centre * k - W / 2, H / 2 - (pr.top - cr.top + (a.top + a.bottom) / 2 * k), 0);
      can.rotation.y = spin;
      canvas.style.opacity = opacity;
      renderer.render(scene, camera);
    }
    if (onScreen) raf = requestAnimationFrame(frame);
  }
  new IntersectionObserver(([e]) => {
    onScreen = e.isIntersecting;
    if (onScreen && !raf) raf = requestAnimationFrame(frame);
  }).observe(stage);

  size();
  frame();
  // The flat canister gives way only once the 3D one has drawn.
  root.classList.add('roll3d-on');
  let rt = 0;
  addEventListener('resize', () => { clearTimeout(rt); rt = setTimeout(size, 120); });
}
