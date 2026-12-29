// The app's film canister in three.js, shared by the homepage (home/hero3d.js, home/roll3d.js), the
// film pages (recipes/film3d.js) and the film shelf (recipes/shelf.js). As in the app, every film
// wears its flat label on one body: tools/build_canister3d.py packs the app's own files into
// img/films3d/. The body's `art` says where the canister sits in its square picture, so a page can
// lay the 3D over the picture, and the light is fitted to those pictures.

export const loadImage = (src) => new Promise((res, rej) => {
  const i = new Image(); i.decoding = 'async';
  i.onload = () => res(i); i.onerror = () => rej(new Error(`canister3d: ${src}`)); i.src = src;
});

// Everything a film's canister is made of: { body, studio, pressed, label }. All but the label are the
// same for every film, so they are fetched once.
let shared = null;
export function loadCanister(film) {
  shared ??= Promise.all([loadBody(), loadImage('/img/films3d/studio.webp'), loadImage('/img/films3d/pressed.webp')]);
  shared.catch(() => { shared = null; });
  return Promise.all([shared, loadImage(`/img/films3d/${film}.webp`)])
    .then(([[body, studio, pressed], label]) => ({ body, studio, pressed, label }));
}

// canister.bin, as tools/build_canister3d.py packs it: a header, then columns of int16, each value the
// difference from the one before it.
async function loadBody() {
  const r = await fetch('/img/films3d/canister.bin');
  if (!r.ok) throw new Error('canister3d: canister.bin');
  const raw = await new Response(r.body.pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
  const start = 4 + new DataView(raw).getUint32(0, true);
  const head = JSON.parse(new TextDecoder().decode(new Uint8Array(raw, 4, start - 4)));
  const packed = new Int16Array(raw, start);
  let at = 0;
  const read = (count, size, step) => {
    const out = new Float32Array(count * size);
    for (let c = 0; c < size; c++) for (let i = c, v = 0; i < out.length; i += size) out[i] = (v += packed[at++]) * step;
    return out;
  };
  const n = head.vertices;
  return {
    ...head, position: read(n, 3, head.step), uv: read(n, 2, head.uvStep), normal: read(n, 3, 1 / 127), shade: read(n, 1, 1 / 255),
    index: new Uint16Array(read(head.parts.reduce((a, b) => a + b), 1, 1)),
  };
}

// The app's materials (CanisterStudio.swift), in the order of the body's parts. Colours are linear;
// `pressed` is how deep the texture is.
const LABEL = { roughness: 0.91, specularIntensity: 0.35, pressed: 0.15 };
const HARDWARE = [
  { rgb: [0.010, 0.010, 0.011], roughness: 0.28, pressed: 0.30 },      // enamel: the caps and the lip
  { rgb: [0.016, 0.016, 0.017], roughness: 0.38, pressed: 0.36 },      // the spool
  { rgb: [0.006, 0.0058, 0.0056], roughness: 1, pressed: 0 },          // the felt in the lip
];
// The studio round it: its soft boxes as the light the canister reflects, and the key and rims again
// as lights. Levels fitted to the flat pictures.
export const LIGHT = { studio: 14.2, key: 1.8, rimLeft: 1.6, rimRight: 1.15 };

export function addLights(THREE, scene) {
  for (const [name, x, y, z] of [['key', -3.2, 2.3, 3.6], ['rimLeft', -2.6, 1.1, -3.0], ['rimRight', 2.9, 1.5, -2.6]]) {
    const l = new THREE.DirectionalLight(0xffffff, LIGHT[name]); l.name = name; l.position.set(x, y, z); scene.add(l);
  }
}

const studios = new WeakMap();                       // one per renderer, whatever films it draws
function studioLight(THREE, renderer, img) {
  if (!studios.has(renderer)) {
    const t = new THREE.Texture(img); t.mapping = THREE.EquirectangularReflectionMapping; t.colorSpace = THREE.SRGBColorSpace; t.needsUpdate = true;
    const pmrem = new THREE.PMREMGenerator(renderer);
    studios.set(renderer, pmrem.fromEquirectangular(t).texture);
    pmrem.dispose(); t.dispose();
  }
  return studios.get(renderer);
}

// How open each point is to the studio's light: baked per vertex, and for the label the dark line
// under each crimp.
function shaded(material) {
  material.onBeforeCompile = (s) => {
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nattribute float shade; varying float vShade;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvShade = shade;');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nvarying float vShade;')
      .replace('#include <aomap_fragment>', `
        float ambientOcclusion = vShade;
        #ifdef USE_MAP
          ambientOcclusion = smoothstep(0.004, 0.024, min(vMapUv.y, 1.0 - vMapUv.y));
        #endif
        reflectedLight.indirectDiffuse *= ambientOcclusion;
        reflectedLight.indirectSpecular *= computeSpecularOcclusion(saturate(dot(geometryNormal, geometryViewDir)), ambientOcclusion, material.roughness);`);
  };
  return material;
}

// The canister (2 units tall, centred on the origin, its front towards +z). bodyR is the label's
// radius and lipX the edge of the lip the film comes out of, on its right.
export function makeCanister(THREE, renderer, { body, studio, pressed, label }) {
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(body.position, 3));
  g.setAttribute('normal', new THREE.BufferAttribute(body.normal, 3));
  g.setAttribute('uv', new THREE.BufferAttribute(body.uv, 2));
  g.setAttribute('shade', new THREE.BufferAttribute(body.shade, 1));
  g.setIndex(new THREE.BufferAttribute(body.index, 1));
  body.parts.reduce((from, count, i) => { g.addGroup(from, count, i); return from + count; }, 0);

  const texture = (img, across = 1, down = 1) => {
    const t = new THREE.Texture(img);
    t.flipY = false; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(across, down);
    t.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy()); t.needsUpdate = true;
    return t;
  };
  const light = { envMap: studioLight(THREE, renderer, studio), envMapIntensity: LIGHT.studio, envMapRotation: new THREE.Euler(0, Math.PI, 0) };
  // The texture's rows run down the canister, hence the minus.
  const press = (depth, map) => (depth ? { normalMap: map, normalScale: new THREE.Vector2(depth, -depth) } : {});
  const print = texture(label); print.colorSpace = THREE.SRGBColorSpace; print.wrapT = THREE.ClampToEdgeWrapping;
  // One repeat of the pressed texture covers the same 0.4 units on the label as on the hardware.
  const onLabel = texture(pressed, 8, 4), onHardware = texture(pressed);
  const materials = [
    new THREE.MeshPhysicalMaterial({ map: print, roughness: LABEL.roughness, specularIntensity: LABEL.specularIntensity, ...press(LABEL.pressed, onLabel), ...light }),
    ...HARDWARE.map((h) => new THREE.MeshStandardMaterial({ color: new THREE.Color(...h.rgb), roughness: h.roughness, ...press(h.pressed, onHardware), ...light })),
  ].map(shaded);
  const group = new THREE.Group();
  group.add(new THREE.Mesh(g, materials));
  const dispose = () => { for (const x of [g, print, onLabel, onHardware, ...materials]) x.dispose(); };
  return { group, art: body.art, bodyR: body.bodyR, lipX: body.lipX, dispose };
}
