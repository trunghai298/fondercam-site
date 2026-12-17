// Chapter 00 in 3D: "Load a roll". The film canister is the app's own (its lathe profile and
// unrolled label are baked from the app's Canister3D.swift by tools/build_canister3d.py), laid
// exactly over the poster image the page paints first. Once the scene has drawn, the poster fades
// out and the canister turns. Scrolling through the pinned hero pulls a strip of negatives out of
// its slot, then one frame lifts off, grows into a print and develops.
//
// It is an add-on, never a dependency: the head only opts in (html.hero3d) when motion runs and
// WebGL2 exists, three.js loads after the page has painted, and any failure (no context, a lost
// context, a missing file, an exception) hands back to the poster and the CSS leader through
// FonderHome.heroFallback() without touching the other chapters. Frames are drawn only when
// something moves: the scroll, the short intro turn, or the slow idle sway while the hero is in view.
const root = document.documentElement;
const canvas = document.querySelector('#ch0 canvas.hero3d-canvas');
const Home = window.FonderHome || {};

function fallback() {
  if (Home.heroFallback) Home.heroFallback();
  else root.classList.remove('hero3d', 'hero3d-on');
}

if (canvas && root.classList.contains('hero3d')) {
  const go = () => start().catch((e) => { console.warn('hero3d:', e); fallback(); });
  // After first paint and the poster: three.js never competes with the LCP image.
  if (document.readyState === 'complete') setTimeout(go, 0);
  else addEventListener('load', () => setTimeout(go, 0), { once: true });
}

async function start() {
  const THREE = await import('/vendor/three/0.185.0/three.module.min.js');
  const pin = canvas.parentElement, poster = pin.querySelector('.canister');
  const caption = pin.querySelector('.hero3d-caption');
  const film = canvas.dataset.film, frameIds = canvas.dataset.frames.split(','), developId = canvas.dataset.develop;
  const filmName = canvas.dataset.filmName.toUpperCase();

  const gl = canvas.getContext('webgl2', { alpha: true, antialias: true, premultipliedAlpha: true, powerPreference: 'default' });
  if (!gl) throw new Error('no WebGL2');
  const renderer = new THREE.WebGLRenderer({ canvas, context: gl, alpha: true, antialias: true });
  renderer.setClearColor(0x000000, 0);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.NoToneMapping;
  canvas.addEventListener('webglcontextlost', (e) => { e.preventDefault(); fallback(); }, { once: true });

  const loadImg = (src) => new Promise((res, rej) => { const i = new Image(); i.decoding = 'async'; i.onload = () => res(i); i.onerror = () => rej(new Error(`hero3d: ${src}`)); i.src = src; });
  const [profile, labelImg, printImg, ...frameImgs] = await Promise.all([
    fetch(`/img/films3d/${film}.json`).then((r) => { if (!r.ok) throw new Error('hero3d: profile'); return r.json(); }),
    loadImg(`/img/films3d/${film}.webp`),
    loadImg(`/img/home/hero3d/${developId}-print.webp`),
    ...frameIds.map((id) => loadImg(`/img/home/hero3d/${id}.webp`)),
  ]);
  await document.fonts.ready;

  // ---------- helpers ----------
  const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
  const seg = (t, a, b) => clamp((t - a) / (b - a));
  const lerp = (a, b, t) => a + (b - a) * t;
  const eOut = (x) => 1 - Math.pow(1 - x, 3), eInOut = (x) => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2);
  const tex = (img, srgb = true) => { const t = img instanceof HTMLCanvasElement ? new THREE.CanvasTexture(img) : new THREE.Texture(img);
    t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace; t.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy()); t.needsUpdate = true; return t; };

  // ---------- scene: world units are CSS pixels on the z = 0 plane ----------
  const scene = new THREE.Scene();
  const FOV = 14, camera = new THREE.PerspectiveCamera(FOV, 1, 10, 40000);
  scene.add(new THREE.HemisphereLight(0xfff8f0, 0x3a3028, 1.6));
  const key = new THREE.DirectionalLight(0xfff4ea, 1.5); key.position.set(-0.6, 0.35, 1); scene.add(key);
  const rim = new THREE.DirectionalLight(0xffe2c4, 0.9); rim.position.set(1, 0.2, -0.4); scene.add(rim);

  // The canister: one ring per row of the app's mesh (y, radius, v, slope), spun round as the app
  // spins it (x = r sin t, z = r cos t, so the label's front, u = 0, faces the camera), plus flat ends.
  function canisterGeometry(p, segments = 96) {
    const pos = [], nrm = [], uv = [], idx = [], stride = segments + 1;
    for (let k = 0; k < p.rings; k++) {
      const y = p.y[k], r = p.r[k], ny = p.slope[k], len = Math.hypot(ny, 1);
      for (let s = 0; s <= segments; s++) {
        const t = s / segments * Math.PI * 2;
        pos.push(r * Math.sin(t), y, r * Math.cos(t)); nrm.push(Math.sin(t) / len, ny / len, Math.cos(t) / len); uv.push(s / segments, p.v[k]);
      }
    }
    for (let k = 0; k < p.rings - 1; k++) for (let s = 0; s < segments; s++) { const a = k * stride + s, b = a + stride; idx.push(a, b, a + 1, a + 1, b, b + 1); }
    for (const [k, up] of [[0, true], [p.rings - 1, false]]) {
      const c = pos.length / 3; pos.push(0, p.y[k], 0); nrm.push(0, up ? 1 : -1, 0); uv.push(0.5, p.v[k]);
      const base = pos.length / 3;
      for (let s = 0; s <= segments; s++) { const t = s / segments * Math.PI * 2; pos.push(p.r[k] * Math.sin(t), p.y[k], p.r[k] * Math.cos(t)); nrm.push(0, up ? 1 : -1, 0); uv.push(s / segments, p.v[k]); }
      for (let s = 0; s < segments; s++) idx.push(...(up ? [c, base + s + 1, base + s] : [c, base + s, base + s + 1]));
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(nrm, 3));
    g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(idx); return g;
  }
  const label = tex(labelImg); label.flipY = false; label.wrapS = THREE.RepeatWrapping;
  const can = new THREE.Group(); scene.add(can);
  const canMesh = new THREE.Mesh(canisterGeometry(profile), new THREE.MeshStandardMaterial({ map: label, roughness: 0.42, metalness: 0 }));
  can.add(canMesh);
  const bodyR = Math.max(...profile.r.slice(Math.round(profile.rings * 0.3), Math.round(profile.rings * 0.7)));
  // The felt light trap, a dark lip down the right side where the film comes out.
  const lip = new THREE.Mesh(new THREE.BoxGeometry(0.045, 1.22, 0.07), new THREE.MeshStandardMaterial({ color: 0x15110f, roughness: 1 }));
  lip.position.set(bodyR + 0.012, -0.04, 0.02); can.add(lip);
  // A soft shadow behind and below, like the poster's drop shadow.
  const blob = (() => { const c = document.createElement('canvas'); c.width = c.height = 128; const x = c.getContext('2d'), g = x.createRadialGradient(64, 64, 0, 64, 64, 64);
    g.addColorStop(0, 'rgba(0,0,0,.55)'); g.addColorStop(1, 'rgba(0,0,0,0)'); x.fillStyle = g; x.fillRect(0, 0, 128, 128); return tex(c); })();
  const shadow = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({ map: blob, transparent: true, depthWrite: false }));
  scene.add(shadow);

  // ---------- the strip: negatives with an orange mask, sprocket holes cut out, a tongue leader ----------
  const FRAMES = frameImgs.length, LEADER = 0.55, PITCH = 1.086, TAIL = 1.6;          // in strip heights (35 mm film, 38 mm pitch)
  const STRIP_L = LEADER + FRAMES * PITCH + TAIL;                                       // in strip heights
  function stripCanvas() {
    const H = 256, W = Math.round(STRIP_L * H), c = document.createElement('canvas'); c.width = W; c.height = H;
    const g = c.getContext('2d'), X = (d) => W - d * H;                                // the leader is at the right edge
    g.fillStyle = '#b2602a';
    g.beginPath(); g.moveTo(W, H * 0.42); g.lineTo(X(LEADER * 0.8), H * 0.05); g.lineTo(X(LEADER * 0.8), 0); g.lineTo(0, 0); g.lineTo(0, H); g.lineTo(W, H); g.closePath(); g.fill();
    const fw = PITCH * 0.95 * H, fh = 24 / 35 * H;
    frameImgs.forEach((img, i) => {
      const x = X(LEADER + (i + 1) * PITCH) + PITCH * 0.025 * H, y = (H - fh) / 2;
      const s = Math.max(fw / img.width, fh / img.height), sw = fw / s, sh = fh / s;
      g.save(); g.beginPath(); g.rect(x, y, fw, fh); g.clip();
      g.drawImage(img, (img.width - sw) / 2, (img.height - sh) / 2, sw, sh, x, y, fw, fh);
      g.globalCompositeOperation = 'difference'; g.fillStyle = '#fff'; g.fillRect(x, y, fw, fh);
      g.globalCompositeOperation = 'multiply'; g.fillStyle = '#e99a58'; g.fillRect(x, y, fw, fh);
      g.restore();
      g.fillStyle = '#f3cf77'; g.font = `600 ${Math.round(H * 0.05)}px "Bricolage Grotesque", sans-serif`; g.textBaseline = 'alphabetic';
      g.fillText(String(i + 1), x + H * 0.03, H * 0.895); g.fillText(`▶${i + 1}A`, x + fw * 0.55, H * 0.895);
    });
    // Edge print sits between the sprocket holes (0.028–0.09 H) and the frames (from 0.157 H).
    g.fillStyle = '#f3cf77'; g.font = `600 ${Math.round(H * 0.05)}px "Bricolage Grotesque", sans-serif`;
    for (let d = LEADER + 0.5; d < STRIP_L - 0.5; d += 2.2) g.fillText(`${filmName}`, X(d), H * 0.148);
    g.globalCompositeOperation = 'destination-out';
    const pitch = 4.75 / 35 * H, hw = pitch * 0.42, hh = H * 0.062;
    for (let x = X(LEADER * 0.95) - hw; x > 0; x -= pitch) for (const y of [H * 0.028, H - H * 0.028 - hh]) { g.beginPath(); g.roundRect(x, y, hw, hh, 3); g.fill(); }
    return c;
  }
  const stripTex = tex(stripCanvas());
  const stripGeo = new THREE.PlaneGeometry(1, 1, 240, 1), stripUV = stripGeo.attributes.uv.array.slice();
  const strip = new THREE.Mesh(stripGeo, new THREE.MeshStandardMaterial({ map: stripTex, alphaTest: 0.5, side: THREE.DoubleSide, roughness: 0.35 }));
  strip.frustumCulled = false; scene.add(strip);

  // ---------- the print: a paper card with the photo, developing from negative to positive ----------
  const printTex = tex(printImg);
  const photoMat = new THREE.ShaderMaterial({
    uniforms: { map: { value: printTex }, develop: { value: 0 } },
    vertexShader: 'varying vec2 vUv;void main(){vUv=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
    fragmentShader: `uniform sampler2D map;uniform float develop;varying vec2 vUv;
      void main(){vec3 pos=texture2D(map,vUv).rgb;
        vec3 neg=(1.-pow(pos,vec3(.4545)))*vec3(.93,.6,.34);neg=pow(neg,vec3(2.2));
        float f=smoothstep(0.,1.,clamp(develop*1.5-(1.-vUv.y)*.5,0.,1.));
        vec3 c=mix(neg,vec3(.55,.5,.45)*.35,smoothstep(0.,.35,f)*(1.-smoothstep(.35,1.,f)));
        c=mix(c,pos,smoothstep(.35,1.,f));gl_FragColor=vec4(c,1.);
        #include <colorspace_fragment>
      }`,
  });
  const print = new THREE.Group(); scene.add(print);
  const paper = new THREE.Mesh(new THREE.PlaneGeometry(1.08, 1.08 * 2 / 3 + 0.08), new THREE.MeshStandardMaterial({ color: 0xfaf7f0, roughness: 0.7 }));
  const photo = new THREE.Mesh(new THREE.PlaneGeometry(1, 2 / 3), photoMat); photo.position.z = 0.002;
  // Lifted off the strip and towards the camera, the print always draws over the strip and canister:
  // sharing their depth let the strip's twist slice through its corner and show it through the holes.
  for (const [m, order] of [[paper, 10], [photo, 11]]) { m.material.depthTest = false; m.material.depthWrite = false; m.renderOrder = order; }
  print.add(paper, photo);

  // ---------- layout: lay the canister over the poster, size everything from it ----------
  let W = 1, H = 1, dpr = 1, canH = 100, stripH = 60, rest = new THREE.Vector3(), printAt = new THREE.Vector3(), printW = 300;
  function layout() {
    const cr = canvas.getBoundingClientRect(), pr = poster.getBoundingClientRect();
    W = Math.max(1, cr.width); H = Math.max(1, cr.height);
    dpr = Math.min(devicePixelRatio || 1, W < 700 ? 1.5 : 2);
    renderer.setPixelRatio(dpr); renderer.setSize(W, H, false);
    camera.aspect = W / H; camera.position.set(0, 0, H / 2 / Math.tan(FOV / 2 * Math.PI / 180)); camera.lookAt(0, 0, 0); camera.updateProjectionMatrix();
    const a = profile.art, k = pr.height / a.size;                                  // poster px per art px
    canH = (a.bottom - a.top) * k;
    const cx = pr.left - cr.left + a.centre * k, cy = pr.top - cr.top + (a.top + a.bottom) / 2 * k;
    rest.set(cx - W / 2, H / 2 - cy, 0);
    can.scale.setScalar(canH / 2);
    stripH = canH * 0.6;
    shadow.scale.set(canH * 0.75, canH * 1.05, 1); shadow.position.set(rest.x, rest.y - canH * 0.11, -bodyR * canH);
    // The print: in the empty right half on a wide screen, over the canister and dimmed headline on a phone.
    if (W >= 900) {
      // Wide: the empty right half, under the strip.
      printW = Math.min(460, W * 0.32);
      printAt.set(W / 2 - printW * 0.6 - 56, H * 0.04, canH * 0.2);
    } else {
      // Phone: below the headline (which has moved up 40 px by then), over the dimmed lead, sized so
      // the print and its caption end above the button. Offsets are from the pin, which the canvas fills.
      const h1 = pin.querySelector('h1'), cta = pin.querySelector('.cta-line');
      const top = h1.offsetTop + h1.offsetHeight - 40 + 18, room = cta.offsetTop - 40 - top - 30;
      printW = Math.max(150, Math.min(W * 0.62, 300, room / 0.8));   // the paper is 0.8 of its width tall
      printAt.set(0, H / 2 - (top + printW * 0.4), canH * 0.2);
    }
    render();
  }

  // ---------- the strip's path: out of the slot to the right, a gentle twist and lift ----------
  const slit = new THREE.Vector3(), tmp = new THREE.Vector3();
  function pathPoint(d, v, out) {                       // d: strip heights out of the slot, v: 0..1 across
    const ramp = Math.min(1, d / 1.4), twist = 0.3 * Math.sin(d * 0.45) * ramp, across = (v - 0.5) * stripH;
    return out.set(slit.x + (0.04 + d) * stripH, slit.y + across * Math.cos(twist) - 0.035 * d * stripH,
      slit.z + 0.5 * Math.sin(d * 0.5) * ramp * stripH + across * Math.sin(twist));
  }
  function updateStrip(out) {                           // out: strip heights pulled out
    const pos = stripGeo.attributes.position.array;
    for (let i = 0, n = pos.length / 3; i < n; i++) {
      const u = stripUV[i * 2], v = stripUV[i * 2 + 1];
      pathPoint(Math.max(0, out - (1 - u) * STRIP_L), v, tmp);
      pos[i * 3] = tmp.x; pos[i * 3 + 1] = tmp.y; pos[i * 3 + 2] = tmp.z;
    }
    stripGeo.attributes.position.needsUpdate = true; stripGeo.computeVertexNormals();
    strip.visible = out > 0.02;
  }

  // ---------- one frame of the scene: intro (seconds since ready), scroll (0..1), idle sway ----------
  let scroll = Home.heroT || 0, intro = 0, sway = 0, raf = 0, visible = true, ready = false, t0 = 0;
  const DEV = 2;                                       // the developing frame's index on the strip
  function render() {
    if (!ready) return;
    const p = scroll;
    const spin = eOut(seg(intro, 0, 1.8));
    can.rotation.set(0.04 * Math.sin(spin * Math.PI), (1 - spin) * Math.PI * 2 + sway * (1 - seg(p, 0, 0.15)) - 0.28 * eInOut(seg(p, 0, 0.5)), 0);
    can.position.copy(rest);
    can.updateMatrixWorld();
    slit.set(bodyR + 0.02, -0.04, 0); can.localToWorld(slit);

    // The strip: out over the first half of the pin, the leader first.
    const room = (W / 2 - slit.x) / stripH + 0.4;      // strip heights to the right edge of the screen
    const out = lerp(0, Math.min(STRIP_L, Math.max(room, LEADER + (DEV + 2) * PITCH)), eOut(seg(p, 0.02, 0.5)));
    updateStrip(out);

    // The print: lifts off frame DEV, grows to its place, develops.
    const lift = eInOut(seg(p, 0.5, 0.78));
    print.visible = lift > 0;
    const z = lift > 0 ? '2' : '';
    if (canvas.style.zIndex !== z) canvas.style.zIndex = z;
    if (print.visible) {
      const d = Math.max(0, out - (LEADER + (DEV + 0.5) * PITCH));
      const from = pathPoint(d, 0.5, new THREE.Vector3());
      print.position.copy(from).lerp(printAt, lift);
      print.position.z += Math.sin(lift * Math.PI) * canH * 0.6 + 2;
      print.scale.setScalar(lerp(stripH * 0.95 * PITCH, printW, lift));
      print.rotation.set(lerp(0, -0.05, lift), lerp(0.3, -0.1, lift), lerp(0.06, 0.015, lift));
      photoMat.uniforms.develop.value = eInOut(seg(p, 0.66, 0.97));
    }
    if (caption) {
      const show = seg(p, 0.88, 0.97);
      caption.style.opacity = String(show);
      if (show > 0) {
        print.updateMatrixWorld();
        tmp.set(0, -(2 / 3 + 0.08) / 2, 0).applyMatrix4(print.matrixWorld).project(camera);
        caption.style.transform = `translate(${(tmp.x + 1) / 2 * W}px, ${(1 - tmp.y) / 2 * H + 10}px) translateX(-50%)`;
      }
    }
    renderer.render(scene, camera);
  }

  // The intro turn and the idle sway run on rAF only while the hero is on screen and at the top.
  function tick(now) {
    raf = 0;
    if (!visible || document.hidden) return;
    const s = (now - t0) / 1000;
    intro = s; sway = s > 1.8 ? 0.22 * Math.sin((s - 1.8) * 0.9) * Math.min(1, (s - 1.8) / 1.5) : 0;
    render();
    if (s < 1.8 || scroll < 0.15) raf = requestAnimationFrame(tick);
  }
  const wake = () => { if (!raf && visible && !document.hidden) raf = requestAnimationFrame(tick); };

  layout();
  ready = true; t0 = performance.now();
  render();
  // Cross-fade: the canvas comes in over the poster only once it has a frame to show.
  root.classList.add('hero3d-on');
  wake();

  Home.hero3d = { scroll(t) { scroll = t; if (!raf) render(); if (t < 0.15) wake(); } };
  new IntersectionObserver(([e]) => { visible = e.isIntersecting; if (visible) { render(); wake(); } }).observe(pin);
  document.addEventListener('visibilitychange', wake);
  let rt = 0;
  addEventListener('resize', () => { clearTimeout(rt); rt = setTimeout(layout, 120); });
}
