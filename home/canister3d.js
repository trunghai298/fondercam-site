// The app's film canister in three.js, shared by the homepage hero (home/hero3d.js) and the film
// pages (recipes/film3d.js). Its lathe profile and unrolled label are baked from the app's own
// Canister3D.swift by tools/build_canister3d.py into img/films3d/<film>.{json,webp}; the profile
// also says where the canister sits in its square art, so a page can lay the mesh over its poster.

export const loadImage = (src) => new Promise((res, rej) => {
  const i = new Image(); i.decoding = 'async';
  i.onload = () => res(i); i.onerror = () => rej(new Error(`canister3d: ${src}`)); i.src = src;
});

export const loadProfile = (film) => fetch(`/img/films3d/${film}.json`)
  .then((r) => { if (!r.ok) throw new Error(`canister3d: ${film} profile`); return r.json(); });

// One ring per row of the app's mesh (y, radius, v, slope), spun round as the app spins it
// (x = r sin t, z = r cos t, so the label's front, u = 0, faces the camera), plus flat ends.
export function canisterGeometry(THREE, p, segments = 96) {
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

// The lights both pages use: a warm sky, a key from the upper left and a rim from behind right.
export function addLights(THREE, scene) {
  scene.add(new THREE.HemisphereLight(0xfff8f0, 0x3a3028, 1.6));
  const key = new THREE.DirectionalLight(0xfff4ea, 1.5); key.position.set(-0.6, 0.35, 1); scene.add(key);
  const rim = new THREE.DirectionalLight(0xffe2c4, 0.9); rim.position.set(1, 0.2, -0.4); scene.add(rim);
}

// The canister (2 units tall, centred on the origin) with its label, and the dark felt light trap
// down the right side where the film comes out. bodyR is the body's radius, between the end caps.
export function makeCanister(THREE, renderer, profile, labelImg) {
  const label = new THREE.Texture(labelImg);
  label.colorSpace = THREE.SRGBColorSpace; label.flipY = false; label.wrapS = THREE.RepeatWrapping;
  label.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy()); label.needsUpdate = true;
  const group = new THREE.Group();
  group.add(new THREE.Mesh(canisterGeometry(THREE, profile), new THREE.MeshStandardMaterial({ map: label, roughness: 0.42, metalness: 0 })));
  const bodyR = Math.max(...profile.r.slice(Math.round(profile.rings * 0.3), Math.round(profile.rings * 0.7)));
  const lip = new THREE.Mesh(new THREE.BoxGeometry(0.045, 1.22, 0.07), new THREE.MeshStandardMaterial({ color: 0x15110f, roughness: 1 }));
  lip.position.set(bodyR + 0.012, -0.04, 0.02); group.add(lip);
  return { group, bodyR };
}
