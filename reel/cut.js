// Cuts the objects out of a photo, in the visitor's own browser: no photo is ever sent anywhere.
// The page loads this file, and the 10 MB tool behind it, only when someone opens "piece by piece".
// The tool is Google's MediaPipe interactive segmenter (Apache-2.0, /vendor/mediapipe): give it a point
// in a picture and it answers with the mask of the thing at that point.
import { InteractiveSegmenter } from '/vendor/mediapipe/vision_bundle.mjs';

const LOOK = 1024;          // the long side of the picture the tool looks at
const KEEP = 1600;          // the long side a cut-out is kept at
const MOST = 8;             // pieces per photo
const SMALLEST = 0.004, LARGEST = 0.42;   // of the photo; anything bigger is the background

let tool = null;
export function ready() {
  return tool ||= InteractiveSegmenter.createFromOptions(
    { wasmLoaderPath: '/vendor/mediapipe/vision_wasm_internal.js', wasmBinaryPath: '/vendor/mediapipe/vision_wasm_internal.wasm' },
    { baseOptions: { modelAssetPath: '/vendor/mediapipe/magic_touch.tflite', delegate: 'CPU' }, outputConfidenceMasks: true, outputCategoryMask: false },
  ).catch(e => { tool = null; throw e; });
}

const canvas = (w, h) => { const c = document.createElement('canvas'); c.width = Math.max(1, Math.round(w)); c.height = Math.max(1, Math.round(h)); return c; };
// Lets the page draw and answer taps in between. Not a timer: browsers slow those down to one a second, or
// less, in a tab that was left for the App Store.
export const breathe = () => new Promise(r => { const c = new MessageChannel(); c.port1.onmessage = () => { c.port1.close(); r(); }; c.port2.postMessage(0); });
const ramp = (v, lo, hi) => v <= lo ? 0 : v >= hi ? 1 : (v - lo) / (hi - lo);

// How much of the pixel (x, y) a finished piece owns, 0 to 1. Its mask covers only its own box, to save memory.
const owns = (o, x, y) => x < o.x0 || y < o.y0 || x >= o.x1 || y >= o.y1 ? 0 : o.mask[(y - o.y0) * (o.x1 - o.x0) + x - o.x0] / 255;

// What the tool sees at (x, y), both 0 to 1, in this picture.
function look(seg, pic, x, y) {
  let out = null;
  seg.segment(pic, { keypoint: { x, y } }, r => { const m = r.confidenceMasks[0]; out = m.getAsFloat32Array().slice(); m.close(); });
  return out;
}

// The part of a mask joined to the point, and how big and how certain it is. Null when the point is not on anything.
function blobAt(m, w, h, px, py) {
  const at = py * w + px, on = new Uint8Array(w * h);
  if (m[at] < 0.5) return null;
  const todo = [at]; on[at] = 1;
  let n = 0, sure = 0, x0 = w, x1 = 0, y0 = h, y1 = 0;
  while (todo.length) {
    const k = todo.pop(), x = k % w, y = (k - x) / w;
    n++; if (m[k] > 0.85) sure++;
    if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
    if (x > 0 && !on[k - 1] && m[k - 1] >= 0.5) { on[k - 1] = 1; todo.push(k - 1); }
    if (x < w - 1 && !on[k + 1] && m[k + 1] >= 0.5) { on[k + 1] = 1; todo.push(k + 1); }
    if (y > 0 && !on[k - w] && m[k - w] >= 0.5) { on[k - w] = 1; todo.push(k - w); }
    if (y < h - 1 && !on[k + w] && m[k + w] >= 0.5) { on[k + w] = 1; todo.push(k + w); }
  }
  return { on, n, sure: sure / n, x0, x1: x1 + 1, y0, y1: y1 + 1 };
}

// Every separate part of a picture where is(k) holds, within a box: which part each pixel is in (from 1), and their sizes.
function islands(is, w, h, X0, Y0, X1, Y1) {
  X0 = Math.max(0, X0); Y0 = Math.max(0, Y0); X1 = Math.min(w, X1); Y1 = Math.min(h, Y1);
  const label = new Int32Array(w * h), parts = [], todo = [];
  for (let y = Y0; y < Y1; y++) for (let x = X0; x < X1; x++) {
    const start = y * w + x; if (label[start] || !is(start)) continue;
    const p = { n: 0, x0: x, x1: x, y0: y, y1: y }, id = parts.push(p);
    label[start] = id; todo.push(start);
    while (todo.length) {
      const k = todo.pop(), i = k % w, j = (k - i) / w;
      p.n++; if (i < p.x0) p.x0 = i; if (i >= p.x1) p.x1 = i + 1; if (j < p.y0) p.y0 = j; if (j >= p.y1) p.y1 = j + 1;
      if (i > X0 && !label[k - 1] && is(k - 1)) { label[k - 1] = id; todo.push(k - 1); }
      if (i < X1 - 1 && !label[k + 1] && is(k + 1)) { label[k + 1] = id; todo.push(k + 1); }
      if (j > Y0 && !label[k - w] && is(k - w)) { label[k - w] = id; todo.push(k - w); }
      if (j < Y1 - 1 && !label[k + w] && is(k + w)) { label[k + w] = id; todo.push(k + w); }
    }
  }
  return { label, parts };
}

// A deep point of a blob: the middle of its widest run of pixels, which is safely inside it.
function heart(on, w, b) {
  let best = 0, bx = b.x0, by = b.y0;
  for (let y = b.y0; y < b.y1; y++) {
    let run = 0;
    for (let x = b.x0; x <= b.x1; x++) {
      if (x < b.x1 && on[y * w + x]) { run++; continue; }
      const score = run * (1 - 0.6 * Math.abs((y - b.y0) / (b.y1 - b.y0) - 0.5));
      if (score > best) { best = score; bx = x - Math.ceil(run / 2); by = y; }
      run = 0;
    }
  }
  return [bx, by];
}

// Is it an object, or a patch of sky, wall or shadow? An object has a crisp outline that lies on a real edge
// in the picture, and little of that outline is the edge of the photo. 0 to 1.
function objectness(b, m, w, h, rgb) {
  let line = 0, border = 0, clean = 0, real = 0, checked = 0;
  for (let y = b.y0; y < b.y1; y++) for (let x = b.x0; x < b.x1; x++) {
    const k = y * w + x;
    if (!b.on[k]) continue;
    if (x === 0 || y === 0 || x === w - 1 || y === h - 1) { border++; continue; }
    const dx = (b.on[k + 1] ? 0 : 1) - (b.on[k - 1] ? 0 : 1), dy = (b.on[k + w] ? 0 : 1) - (b.on[k - w] ? 0 : 1);
    if (!dx && !dy) continue;
    line++;
    const ix = x - dx * 4, iy = y - dy * 4, ox = x + dx * 4, oy = y + dy * 4;
    if (Math.min(ix, iy, ox, oy) < 0 || Math.max(ix, ox) >= w || Math.max(iy, oy) >= h) continue;
    const i = (iy * w + ix) * 4, o = (oy * w + ox) * 4; checked++;
    if (m[iy * w + ix] > 0.85 && m[oy * w + ox] < 0.15) clean++;
    if (Math.abs(rgb[i] - rgb[o]) + Math.abs(rgb[i + 1] - rgb[o + 1]) + Math.abs(rgb[i + 2] - rgb[o + 2]) > 45) real++;
  }
  return { crisp: checked ? clean / checked : 0, edge: checked ? real / checked : 0, inside: line / (line + border) };
}

// Opens one photo for cutting. find() looks for objects by itself; tap(x, y) cuts the one at that point.
export async function open(img) {
  const seg = await ready(), iw = img.naturalWidth, ih = img.naturalHeight;
  const s = Math.min(1, LOOK / Math.max(iw, ih)), pic = canvas(iw * s, ih * s), w = pic.width, h = pic.height;
  const g = pic.getContext('2d', { willReadFrequently: true }); g.imageSmoothingQuality = 'high'; g.drawImage(img, 0, 0, w, h);

  const rgb = g.getImageData(0, 0, w, h).data;

  // A second, closer look: the tool sees every picture at the same size, so a small object comes out with
  // much cleaner edges from a crop of its own.
  function sharpen(b) {
    const pad = 0.18 * Math.max(b.x1 - b.x0, b.y1 - b.y0) + 8;
    const x0 = Math.max(0, Math.floor(b.x0 - pad)), y0 = Math.max(0, Math.floor(b.y0 - pad)), x1 = Math.min(w, Math.ceil(b.x1 + pad)), y1 = Math.min(h, Math.ceil(b.y1 + pad));
    const cw = x1 - x0, ch = y1 - y0, soft = new Float32Array(w * h);
    if (cw * ch > 0.6 * w * h) return null;
    const up = Math.min(4, 768 / Math.max(cw, ch)), crop = canvas(cw * up, ch * up), cg = crop.getContext('2d');
    cg.imageSmoothingQuality = 'high';
    cg.drawImage(img, x0 / s, y0 / s, cw / s, ch / s, 0, 0, crop.width, crop.height);
    const [hx, hy] = b.tap || heart(b.on, w, b), m = look(seg, crop, (hx - x0 + 0.5) / cw, (hy - y0 + 0.5) / ch);
    let both = 0, any = 0;
    for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) {
      const v = m[Math.min(crop.height - 1, Math.floor((y - y0 + 0.5) * crop.height / ch)) * crop.width + Math.min(crop.width - 1, Math.floor((x - x0 + 0.5) * crop.width / cw))];
      const k = y * w + x; soft[k] = v;
      if (v >= 0.5 || b.on[k]) { any++; if (v >= 0.5 && b.on[k]) both++; }
    }
    return both / any > 0.72 ? soft : null;                    // a closer look that sees something else is no help
  }

  const candidate = (x, y) => {
    const px = Math.min(w - 1, Math.floor(x * w)), py = Math.min(h - 1, Math.floor(y * h)), m = look(seg, pic, x, y), b = blobAt(m, w, h, px, py);
    if (!b) return null;
    return { ...b, m, area: b.n / (w * h), tap: [px, py], ...objectness(b, m, w, h, rgb) };
  };

  // The finished piece: a canvas with the object on nothing, and where it sits in the photo (0 to 1).
  function finish(b, others) {
    const soft = sharpen(b) || b.m, a = new Float32Array(w * h);
    for (let k = 0; k < a.length; k++) a[k] = ramp(soft[k], 0.42, 0.88);
    // The closer look draws the edge; well inside the object, the first look counts too, so a coat stays solid.
    const D = 6;
    for (let y = b.y0 + D; y < b.y1 - D; y++) for (let x = b.x0 + D; x < b.x1 - D; x++) {
      const k = y * w + x;
      if (a[k] < 1 && b.on[k] && b.on[k - D] && b.on[k + D] && b.on[k - D * w] && b.on[k + D * w] && b.on[k - 4 * w - 4] && b.on[k - 4 * w + 4] && b.on[k + 4 * w - 4] && b.on[k + 4 * w + 4]) a[k] = Math.max(a[k], ramp(b.m[k], 0.42, 0.8));
    }
    for (const o of others) for (let y = o.y0; y < o.y1; y++) for (let x = o.x0; x < o.x1; x++) { const k = y * w + x; if (a[k]) a[k] *= 1 - ramp(owns(o, x, y), 0.5, 1); }
    // Keep what hangs together: the biggest part, and other parts that are not just crumbs.
    const { label, parts } = islands(k => a[k] >= 0.5, w, h, b.x0 - 12, b.y0 - 12, b.x1 + 12, b.y1 + 12);
    if (!parts.length) return null;
    const most = Math.max(...parts.map(p => p.n)), good = parts.map(p => p.n > 0.12 * most), on = new Uint8Array(w * h);
    let n = 0, x0 = w, x1 = 0, y0 = h, y1 = 0;
    parts.forEach((p, i) => { if (good[i]) { n += p.n; x0 = Math.min(x0, p.x0); x1 = Math.max(x1, p.x1); y0 = Math.min(y0, p.y0); y1 = Math.max(y1, p.y1); } });
    if (n < SMALLEST * 0.6 * w * h) return null;
    for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) { const k = y * w + x; if (label[k] && good[label[k] - 1]) on[k] = 1; }
    // Pinholes the tool left in a coat or a wall are filled; a real opening, like a basket's handle, is bigger.
    const holes = islands(k => !on[k], w, h, x0, y0, x1, y1);
    const fill = holes.parts.map(o => o.x0 > x0 && o.y0 > y0 && o.x1 < x1 && o.y1 < y1 && o.n < 0.03 * n);
    for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) {
      const k = y * w + x, i = holes.label[k];
      if (i && fill[i - 1] && !others.some(o => owns(o, x, y) > 0.2)) { on[k] = 1; a[k] = 1; }
    }
    x0 = Math.max(0, x0 - 3); y0 = Math.max(0, y0 - 3); x1 = Math.min(w, x1 + 3); y1 = Math.min(h, y1 + 3);
    for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) {  // soft edges only next to a part that stays
      const k = y * w + x; if (!a[k] || on[k]) continue;
      let near = false;
      for (let j = Math.max(0, y - 2); j <= Math.min(h - 1, y + 2) && !near; j++) for (let i = Math.max(0, x - 2); i <= Math.min(w - 1, x + 2); i++) if (on[j * w + i]) { near = true; break; }
      if (!near) a[k] = 0;
    }
    const bw = x1 - x0, bh = y1 - y0, mask = canvas(bw, bh), mg = mask.getContext('2d'), id = mg.createImageData(bw, bh), core = mg.createImageData(bw, bh), bytes = new Uint8ClampedArray(bw * bh);
    for (let y = 0; y < bh; y++) for (let x = 0; x < bw; x++) { const v = a[(y + y0) * w + x + x0], k = (y * bw + x) * 4 + 3; id.data[k] = bytes[y * bw + x] = v * 255; core.data[k] = v > 0.97 ? 255 : 0; }
    mg.putImageData(core, 0, 0);
    const z = Math.min(1 / s, KEEP / Math.max(w, h)), cut = canvas(bw * z, bh * z), cg = cut.getContext('2d');
    cg.imageSmoothingQuality = 'high';
    // The very edge still holds some of the background's colour: the inside of the object, nudged outwards, covers it.
    const inside = canvas(cut.width, cut.height), ig = inside.getContext('2d'); ig.imageSmoothingQuality = 'high';
    ig.drawImage(mask, 0, 0, cut.width, cut.height); ig.globalCompositeOperation = 'source-in';
    ig.drawImage(img, x0 / s, y0 / s, bw / s, bh / s, 0, 0, cut.width, cut.height);
    cg.drawImage(img, x0 / s, y0 / s, bw / s, bh / s, 0, 0, cut.width, cut.height);
    for (const d of [3, 2, 1]) for (let q = 0; q < 8; q++) cg.drawImage(inside, d * z * Math.cos(q * Math.PI / 4), d * z * Math.sin(q * Math.PI / 4));
    cg.drawImage(inside, 0, 0);
    mg.putImageData(id, 0, 0); cg.globalCompositeOperation = 'destination-in'; cg.drawImage(mask, 0, 0, cut.width, cut.height);
    inside.width = inside.height = 0;
    return { cut, mask: bytes, x0, x1, y0, y1, x: x0 / w, y: y0 / h, w: bw / w, h: bh / h };
  }

  return {
    // Looks at a spread of points, waiting its turn before each, keeps the clearest objects, and gives each pixel to one of them only.
    async find(turn = breathe) {
      const found = [], spots = [];
      for (let r = 0; r < 5; r++) for (let c = 0; c < 5; c++) spots.push([(c + 0.5 + (r % 2 ? 0.2 : -0.2)) / 5, (r + 0.55) / 5]);
      for (const [x, y] of spots) {
        const k = Math.floor(y * h) * w + Math.floor(x * w);
        if (found.some(b => b.on[k] && b.crisp > 0.7)) continue;
        await turn();
        const b = candidate(x, y);
        if (b && b.area > SMALLEST && b.area < LARGEST && b.crisp > 0.8 && b.edge > 0.5 && b.inside > 0.5) found.push(b);
      }
      found.sort((p, q) => q.crisp - p.crisp);
      const kept = [];
      for (const b of found) {
        if (kept.length >= MOST) break;
        let left = 0;
        for (let k = 0; k < b.on.length; k++) if (b.on[k] && !kept.some(o => owns(o, k % w, Math.floor(k / w)) > 0.5)) left++;
        if (left < SMALLEST * w * h || left < 0.3 * b.n) continue;
        await turn();
        const p = finish(b, kept);
        if (p) kept.push(p);
      }
      return kept;
    },
    // Cuts what is at this point, leaving alone what the other pieces already have. Null when nothing is there.
    tap(x, y, others) {
      const b = candidate(x, y);
      return b && b.area < 0.85 ? finish(b, others) : null;
    },
    // Which of these pieces is at this point, or -1.
    at: (x, y, pieces) => pieces.findIndex(p => owns(p, Math.floor(x * w), Math.floor(y * h)) > 0.5),
  };
}
