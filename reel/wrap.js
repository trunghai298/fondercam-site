'use strict';
// The "2026 wrap" effect: a calendar, twelve frames, a wall of photos, your numbers, 2026 and a sunrise, with
// one red dot running through all of it. draw(t) is the whole frame at t seconds and keeps nothing between
// frames, so the preview can be scrubbed and a slow phone drops frames instead of falling behind.
// Everything is counted in beats of the featured track.
//
// makeWrap(ctx) gives { beat, total, sounds, fonts, draw, free }. "o" below is what the visitor typed:
//   { title: [2], labels: [12], words: [3], name, numbers: [[value, label], up to 4] }
// With no numbers that part is left out, and the reel is SKIP beats shorter.
window.makeWrap = ctx => {
  const W = 1080, H = 1920, B = 60 / 126.7, BEATS = 74, SKIP = 5;
  const SY = 300, SH = 1120, CX = 540, CY = SH / 2;         // the stage: full width, clear of Instagram's buttons
  const PAPER = '#f5f1e9', INK = '#15130f', RED = '#ff4a1c', GREY = '#8d867a', CELL = '#e6e0d4';
  const g = ctx;
  let P = [], o = null;                                      // this frame's photos and words

  // ---- motion
  const cl = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), mix = (a, b, k) => a + (b - a) * k;
  const io = x => { x = cl(x); return x * x * x * (x * (6 * x - 15) + 10); };   // no jerk at either end
  const ramp = (t, a, b) => io((t - a) / (b - a));
  const inn = x => cl(x) ** 3;
  // A spring let go at 0 and settling on 1, in closed form. f: speed, z: damping (1 = no overshoot).
  function sp(t, f = 1.9, z = .68) {
    if (t <= 0) return 0;
    const w = 2 * Math.PI * f;
    if (z >= 1) return 1 - Math.exp(-w * t) * (1 + w * t);
    const d = w * Math.sqrt(1 - z * z);
    return 1 - Math.exp(-z * w * t) * (Math.cos(d * t) + z * w / d * Math.sin(d * t));
  }
  // A value that springs to each new target; the moves overlap and add up, so it never jumps.
  const track = (keys, t, f, z) => keys.reduce((v, [b, x], i) => i ? v + (x - keys[i - 1][1]) * sp(t - b * B, f, z) : x, 0);

  // ---- photos
  // Each photo is cropped to about the shape it is shown in and kept at a few sizes, so a small print is
  // never shrunk from a big photo on every frame. The background gets a blurred copy, made by hand: Safari has no canvas blur.
  const newCanvas = (w, h) => { const c = document.createElement('canvas'); c.width = Math.round(w); c.height = Math.round(h); const x = c.getContext('2d'); x.imageSmoothingQuality = 'high'; return [c, x]; };
  function prints(p) {
    if (p.wrap) return p.wrap;
    const iw = p.img.naturalWidth, ih = p.img.naturalHeight, shape = cl(iw / ih, .5, .85);
    const sw = Math.min(iw, ih * shape), sh = sw / shape, w = Math.min(sw, Math.max(540, 720 * shape) * 1.04);
    const sizes = []; let from = null;
    for (let k = w; !from || k > 130; k /= 2) {
      const [c, x] = newCanvas(k, k / shape);
      if (from) x.drawImage(from, 0, 0, c.width, c.height);
      else x.drawImage(p.img, (iw - sw) / 2, (ih - sh) * .3, sw, sh, 0, 0, c.width, c.height);
      sizes.push(c); from = c;
    }
    const [soft, x] = newCanvas(150, 200);                   // many faint copies, each a little to the side: a blur
    for (let k = 0; k < 49; k++) {
      x.globalAlpha = 1 / (k + 1);
      x.drawImage(from, 15 + (k % 7 - 3) * 4, 20 + (Math.floor(k / 7) - 3) * 4, 120, 160);
    }
    x.globalAlpha = 1; x.globalCompositeOperation = 'destination-in';   // and its edges fade out
    for (const [ex, ey] of [[150, 0], [0, 200]]) {
      const v = x.createLinearGradient(0, 0, ex, ey);
      v.addColorStop(.04, 'rgba(0,0,0,0)'); v.addColorStop(.2, '#000'); v.addColorStop(.8, '#000'); v.addColorStop(.96, 'rgba(0,0,0,0)');
      x.fillStyle = v; x.fillRect(0, 0, 150, 200);
    }
    return (p.wrap = { sizes, soft });
  }
  function free(p) {
    if (!p.wrap) return;
    for (const c of [...p.wrap.sizes, p.wrap.soft]) c.width = c.height = 0;   // Safari frees a dropped canvas late
    p.wrap = null;
  }
  // Which photo goes where, for any number of photos. The twelve frames take them in order.
  const pic = k => P[((k % P.length) + P.length) % P.length];
  const spread = (k, of, from = 0) => pic(from + Math.floor(k * Math.max(1, P.length / of)));
  const wallPic = k => {                                     // five in a row, and never the same photo above itself
    const n = P.length, shift = [2, 1, 3].find(s => (5 + s) % n > 1) || 1;
    return pic(n >= 20 ? k : k % 5 + Math.floor(k / 5) * (5 + shift));
  };

  // ---- drawing
  function rr(x, y, w, h, r) {
    g.beginPath();
    if (g.roundRect) g.roundRect(x, y, w, h, Math.max(0, Math.min(r, w / 2, h / 2))); else g.rect(x, y, w, h);
  }
  // One soft shadow, drawn once and stretched under every photo: a live blur is slow on a phone.
  let shadow = null;
  function shadowSprite() {
    const [c, x] = newCanvas(280, 340);
    x.shadowColor = 'rgba(20,14,6,.34)'; x.shadowBlur = 24; x.shadowOffsetX = 1000; x.shadowOffsetY = 6;
    x.fillRect(42 - 1000, 42, 196, 256);
    return c;
  }
  function photo(p, cx, cy, w, h, { r = 22, rot = 0, a = 1, sh = 1, tint = 0, k = 1 } = {}) {
    if (a <= .003 || w * k < 2) return;
    const { sizes } = prints(p), need = Math.max(w, h * sizes[0].width / sizes[0].height) * k * .9;
    let im = sizes[0]; for (const c of sizes) if (c.width >= need) im = c;
    const s = Math.max(w / im.width, h / im.height), sw = w / s, ih = h / s;
    g.save(); g.globalAlpha *= a; g.translate(cx, cy); g.rotate(rot); g.scale(k, k);
    if (sh > .02) {
      const all = g.globalAlpha; g.globalAlpha = all * sh;
      g.drawImage(shadow || (shadow = shadowSprite()), -w * .7, -h * (170 / 260), w * 1.4, h * (340 / 260));
      g.globalAlpha = all;
    }
    rr(-w / 2, -h / 2, w, h, r); g.clip();
    g.drawImage(im, (im.width - sw) / 2, (im.height - ih) * .3, sw, ih, -w / 2, -h / 2, w, h);
    if (tint > .003) { g.globalAlpha *= tint; g.fillStyle = RED; g.fillRect(-w / 2, -h / 2, w, h); }
    g.restore();
  }
  // Instrument Serif has no Vietnamese letters, so a line that needs them is set in Be Vietnam Pro as a whole.
  const VIET = /[\u0102\u0103\u0110\u0111\u0128\u0129\u0168\u0169\u01A0\u01A1\u01AF\u01B0\u1EA0-\u1EF9]/;
  const font = (f, size, s) => f === 'Big' ? `700 ${size}px "Wrap Big", sans-serif`
    : f === 'San' ? `500 ${size}px "Be Vietnam Pro", sans-serif`
    : VIET.test(s) ? `italic 500 ${size * .74}px "Be Vietnam Pro", sans-serif` : `italic 400 ${size}px "Instrument Serif", serif`;
  function text(s, x, y, size, f, color, { a = 1, al = 'left', ls = 0 } = {}) {
    if (a <= .003 || !s) return;
    g.save(); g.globalAlpha *= a; g.fillStyle = color; g.textAlign = al; g.textBaseline = 'alphabetic';
    if ('letterSpacing' in g) g.letterSpacing = ls + 'px';
    g.font = font(f, size, s); g.fillText(s, x, y); g.restore();
  }
  let widths = new Map();                                    // measured at 100 px, emptied when a font arrives
  function wide(s, size, f) {
    const key = f + s;
    if (!widths.has(key)) { g.save(); g.font = font(f, 100, s); widths.set(key, g.measureText(s).width / 100); g.restore(); }
    return widths.get(key) * size;
  }
  const fit = (s, size, f, max) => Math.min(size, size * max / (wide(s, size, f) || 1));
  const circle = (x, y, r, c) => { if (r > 0) { g.fillStyle = c; g.beginPath(); g.arc(x, y, r, 0, 7); g.fill(); } };
  const clip = (x, y, w, h) => { g.beginPath(); g.rect(x, y, w, h); g.clip(); };

  // ---- behind the stage: the photos float up, dim and out of focus
  function backdrop(t) {
    g.fillStyle = '#0b0907'; g.fillRect(0, 0, W, H);
    [[130, 250, 46, 0], [420, 210, 64, 5], [690, 270, 52, 11], [970, 230, 70, 17]].forEach(([x, w, v, from], c) => {
      const step = 470, n = 6, span = step * n;
      for (let k = 0; k < n; k++) {
        const y = ((k * step + c * 190 - t * v) % span + span) % span - 300, h = w * 4 / 3;
        if (y > SY + 200 && y < SY + SH - 200) continue;
        g.save(); g.globalAlpha = .5; g.translate(x, y); g.rotate((c % 2 ? 1 : -1) * (.03 + k * .008));
        g.drawImage(prints(pic(k * 5 + from)).soft, -w * .625, -h * .625, w * 1.25, h * 1.25); g.restore();
      }
    });
    const v = g.createLinearGradient(0, 0, 0, H);
    v.addColorStop(0, 'rgba(11,9,7,.85)'); v.addColorStop(.15, 'rgba(11,9,7,.25)'); v.addColorStop(.75, 'rgba(11,9,7,.25)'); v.addColorStop(1, 'rgba(11,9,7,.92)');
    g.fillStyle = v; g.fillRect(0, 0, W, H);
  }

  // ---- 1. December 2026: the dot walks to the 31st, and the view falls into it (beats 0 to 8)
  const cell = d => { const i = d + 1; return [60 + (i % 7 + .5) * 137, 610 + (Math.floor(i / 7) + .5) * 98]; };
  const STEPS = [[0, 27], [1.5, 28], [3, 29], [4, 30], [5, 31]], dayAt = t => track(STEPS, t, 2.6, .8);
  function calendar(t) {
    const at = dayAt(t), x = cell(27)[0] + (at - 27) * 137, y = cell(27)[1];
    const z = inn((t - 5.9 * B) / (2.1 * B)), s = (1.05 - .05 * sp(t + .1, .8, 1)) * Math.exp(z * 3.5), px = mix(CX, x, cl(z * 40)), py = mix(CY, y, cl(z * 40));
    g.save(); g.translate(mix(px, CX, io(z)), mix(py, CY, io(z))); g.scale(s, s); g.translate(-px, -py);
    const size = Math.min(...o.title.map(l => fit(l, 176, 'Ser', 968)));
    text(o.title[0], 56, 190, size, 'Ser', INK); text(o.title[1], 56, 350, size, 'Ser', INK);
    text('december', 60, 500, 40, 'San', INK);
    text(`day ${Math.round(334 + at)} of 365`, 1020, 500, 34, 'San', GREY, { al: 'right' });
    rr(60, 524, 960, 8, 4); g.fillStyle = CELL; g.fill(); rr(60, 524, 960 * Math.min(1, (334 + at) / 365), 8, 4); g.fillStyle = RED; g.fill();
    'smtwtfs'.split('').forEach((c, i) => text(c, 60 + (i + .5) * 137, 590, 28, 'San', GREY, { al: 'center' }));
    circle(x, y, 44, RED);
    for (let d = 1; d <= 31; d++) {
      const [dx, dy] = cell(d), near = cl(1 - Math.abs(d - at) * 1.6);
      text(String(d), dx, dy + 14, 40, 'San', INK, { al: 'center', a: 1 - near });
      text(String(d), dx, dy + 14, 40, 'San', '#fff', { al: 'center', a: near * (1 - ramp(z, .1, .5)) });
    }
    g.restore();
  }

  // ---- 2. six photos land on the beat, then the dot pulls them all in (8 to 14)
  const COL = [[40, 40, 320, 640], [380, 500, 320, 580], [720, 40, 320, 560], [40, 700, 320, 380], [380, 40, 320, 440], [720, 620, 320, 460]];
  function collage(t) {
    const pull = inn((t - 12.4 * B) / (1.5 * B)), ang = pull * 1.5, q = 1 - pull;
    COL.forEach(([x, y, w, h], k) => {
      const u = t - (8.5 + k * .5) * B; if (u <= 0) return;
      const s = sp(u, 1.7, .7), dx = x + w / 2 - CX, dy = y + h / 2 - CY, far = q * mix(.15, 1, s);
      photo(spread(k, 6), CX + (dx * Math.cos(ang) - dy * Math.sin(ang)) * far, CY + (dx * Math.sin(ang) + dy * Math.cos(ang)) * far, w, h,
        { rot: (k % 2 ? .28 : -.28) * (1 - s) + Math.sin(t * 1.3 + k * 1.7) * .006 + ang * .8, k: mix(.12, 1, s) * mix(1, .05, pull), a: cl(u / .1) * (1 - ramp(pull, .85, 1)), r: 26 });
    });
  }

  // ---- 3. twelve frames (14 to 34)
  const TWELVE = Array.from({ length: 12 }, (_, k) => k), frameBeat = k => k ? 16 + (k - 1) * 1.5 + .9 : 14;
  const FRAME_KEYS = TWELVE.map(k => [frameBeat(k), k]);
  const slot = k => [40 + (k % 6) * 169.4 + 76.5, 790 + Math.floor(k / 6) * 163 + 72, 153, 144];
  const LX = 640, LY = 560, ROW = 84;
  function frames(t) {
    const open = sp(t - 15 * B, 1.5, .85), now = track(FRAME_KEYS, t, 2.3, .82), px = mix(CX, 320, open), py = mix(CY, 405, open);
    for (const k of TWELVE) {                                // the empty places the small prints fly to
      const [x, y, w, h] = slot(k), a = sp(t - (15.1 + k * .06) * B, 1.8, .9);
      g.save(); g.globalAlpha = cl(a); rr(x - w / 2, y - h / 2 + (1 - a) * 120, w, h, 16); g.fillStyle = CELL; g.fill(); g.restore();
    }
    for (const k of TWELVE) {                                // each photo rises over the one before
      const u = t - frameBeat(k) * B; if (u <= 0 || k < now - 2.2) continue;
      if (!k) {
        const m = sp(u, 1.9, .78);
        photo(pic(0), px, py, mix(150, 540, m), mix(150, 720, m), { r: mix(75, 28, cl(m)), tint: 1 - ramp(t, 14.1 * B, 15 * B) });
      } else {
        const s = sp(u, 2, .8);
        photo(pic(k), px, py + (1 - s) * 900, 540, 720, { rot: (1 - s) * (k % 2 ? .12 : -.12), r: 28, k: mix(.86, 1, s), a: cl(u / .06) });
      }
    }
    for (const k of TWELVE) {
      const u = t - (k ? frameBeat(k) + .38 : 15.4) * B; if (u <= 0) continue;
      const [x, y, w, h] = slot(k), s = sp(u, 1.7, .78);
      photo(pic(k), mix(px, x, s), mix(py + 120, y, s) - Math.sin(Math.PI * cl(s)) * 60, mix(230, w, s), mix(300, h, s), { r: 16, rot: (1 - s) * .25, a: cl(u / .1), sh: 1 - .8 * cl(s) });
    }
    // the counter and the rolling list
    g.save(); g.translate((1 - open) * 700, 0);
    g.save(); clip(LX - 20, 44, 460, 216);
    for (let k = Math.floor(now) - 1; k <= Math.floor(now) + 2; k++) if (k >= 0 && k < 12) text(String(k + 1).padStart(2, '0'), LX - 8, 236 + (k - now) * 230, 236, 'Big', INK, { ls: -10 });
    g.restore();
    text('of 12', LX + 300, 236, 34, 'San', GREY);
    g.save(); clip(LX - 40, 300, 480, 462);
    o.labels.forEach((s, k) => {
      const d = k - now, near = cl(1 - Math.abs(d)), a = cl(1.05 - Math.abs(d) * .36); if (a <= 0) return;
      const size = fit(s, 84, 'Ser', 340), q = mix(.62, 1, near);
      g.save(); g.translate(LX + 4 + 42 * near, LY + d * ROW); g.scale(q, q);
      text(s, 0, size * .28, size, 'Ser', GREY, { a: a * .75 * (1 - near) }); text(s, 0, size * .28, size, 'Ser', RED, { a: near }); g.restore();
    });
    g.restore(); g.restore();
  }

  // ---- 4. this year was ... (34 to 42), and the last pair takes its place on the wall (42 to 47)
  const WB = [34.4, 36.9, 39.4], WB_KEYS = WB.map((b, k) => [b, k]), PAIR = [[40, 440, 490, 640], [550, 440, 490, 640]];
  const WC = k => [26 + (k % 5) * 208 + 98, 20 + Math.floor(k / 5) * 273 + 130.5, 196, 261];
  const WALL_PAIR = [15, 18], PAIR_AT = [[2, 9], [11, 5], WALL_PAIR];   // places on the wall; the last two fly there
  const wordSize = k => fit(o.words[k], 250, 'Ser', 880), wordW = k => wide(o.words[k], wordSize(k), 'Ser');
  function words(t) {
    const i = track(WB_KEYS, t, 2.2, .85), out = ramp(t, 41.3 * B, 42.3 * B), a = 1 - out, hl = sp(t - 40.1 * B, 1.7, 1);
    g.save(); g.translate(0, -160 * out);
    text('this year was', 62, 120, 50, 'San', GREY, { a });
    if (hl > 0 && o.words[2]) { g.save(); g.globalAlpha = a; g.fillStyle = '#ffd23f'; g.transform(1, 0, -.12, 1, 0, 0); rr(82, 236, (wordW(2) + 26) * hl, 104, 10); g.fill(); g.restore(); }
    g.save(); clip(0, 135, W, 262);
    o.words.forEach((s, k) => { if (Math.abs(k - i) < 1.3) text(s, 58, 330 + (k - i) * 262, wordSize(k), 'Ser', INK, { a }); });
    g.restore(); g.restore();
  }
  function pairs(t) {
    PAIR_AT.forEach((places, k) => places.forEach((place, j) => {
      const u = t - (WB[k] - (k ? 0 : .3) + j * .3) * B; if (u <= 0 || (k < 2 && t > (WB[k + 1] + 2.4) * B)) return;
      const s = sp(u, 1.7, .8), [x, y, w, h] = PAIR[j], cx = x + w / 2, cy = y + h / 2 + (1 - s) * 820, rot = (1 - s) * (j ? .1 : -.1);
      if (k === 2) {
        const m = sp(t - (41.8 + j * .15) * B, 1.5, .85), c = WC(place), q = gather(t), [gx, gy] = q(mix(cx, c[0], m), mix(cy, c[1], m));
        photo(wallPic(place), gx, gy, mix(w, c[2], m), mix(h, c[3], m), { r: mix(28, 18, m), rot: rot + q.ang, k: q.k, a: q.a });
      } else photo(wallPic(place), cx, cy, w, h, { r: 28, rot, sh: 1 - ramp(t, (WB[k + 1] + .6) * B, (WB[k + 1] + 2) * B) });
    }));
  }
  // everything on the wall spirals into the dot (45.6 to 47.2)
  function gather(t) {
    const p = inn((t - 45.6 * B) / (1.6 * B)), an = p * 1.3, c = Math.cos(an), s = Math.sin(an), q = 1 - p;
    const f = (x, y) => [CX + ((x - CX) * c - (y - CY) * s) * q, CY + ((x - CX) * s + (y - CY) * c) * q];
    f.k = mix(1, .06, p); f.ang = an * .8; f.a = 1 - ramp(p, .85, 1); return f;
  }
  function wall(t) {
    const q = gather(t);
    for (let k = 0; k < 20; k++) {
      if (WALL_PAIR.includes(k)) continue;
      const [x, y, w, h] = WC(k), u = t - (41.8 + Math.hypot(x - CX, y - CY) / 400 + (k * 7 % 5) * .08) * B; if (u <= 0) continue;
      const s = sp(u, 1.8, .72), near = mix(.7, 1, s), [cx, cy] = q(mix(CX, x, near), mix(CY, y, near));
      photo(wallPic(k), cx, cy, w, h, { r: 18, k: mix(.3, 1, s) * q.k, rot: (1 - s) * (k % 2 ? .3 : -.3) + q.ang, a: cl(u / .12) * q.a, sh: .7 });
    }
  }

  // ---- 5. the year in numbers (47 to 53), left out when there are none
  // A plain number counts up; anything else, like "12k" or "4.9", is shown as typed.
  const NUM_AT = i => 47.3 + i * .35;
  function numbers(t) {
    const gone = i => inn((t - (52 + i * .05) * B) / (.9 * B)), rows = Math.ceil(o.numbers.length / 2);
    text('2026 in numbers', 104, 96, 42, 'San', INK, { a: ramp(t, 47.4 * B, 48.2 * B) * (1 - gone(0)) });
    o.numbers.forEach(([v, label], i) => {
      const u = t - NUM_AT(i) * B, e = sp(u, 1.6, .9), a = cl(u / .2) * (1 - gone(i)), plain = /^\d{1,3}(,?\d{3})*$/.test(v) || /^\d+$/.test(v);
      const full = plain ? Number(v.replace(/,/g, '')).toLocaleString('en-US') : v;
      const shown = plain ? Math.round(Number(v.replace(/,/g, '')) * (1 - Math.pow(1 - cl(u / 1.25), 4))).toLocaleString('en-US') : v;
      const x = 60 + (i % 2) * 500, y = 268 + Math.floor(i / 2) * 240 + (1 - e) * 70 - gone(i) * 90;
      text(shown, x - 6, y, fit(full, 168, 'Big', 450), 'Big', INK, { a, ls: -6 });
      text(label, x, y + 60, fit(label, 34, 'San', 450), 'San', GREY, { a });
    });
    const top = 268 + (rows - 1) * 240 + 116, h = 1070 - top;
    for (let k = 0; k < 4; k++) {
      const s = sp(t - (47.9 + k * .3) * B, 1.7, .78); if (s <= 0) continue;
      photo(spread(k, 4, 1), 60 + 112.5 + k * 245, top + h / 2 + (1 - s) * (h + 80) + gone(k) * 900, 225, h, { r: 24, rot: (1 - s) * (k % 2 ? .12 : -.12), a: 1 - gone(k) });
    }
  }

  // From here on the scenes run on their own clock, l: t, or SKIP beats ahead of it when the numbers are left out.
  // ---- 6. 2026, with the dot as its zero (53 to 60)
  const upAt = l => sp(l - 55.4 * B, 1.5, .85);
  const offAt = l => -96 * mix(1, .56, upAt(l)) * (sp(l - 53 * B, 1.8, .8) - sp(l - 59.5 * B, 1.6, 1));
  const TURN = [[55, -2.6], [55.5, 0], [56.7, 1], [57.7, 2], [58.7, 3]];
  function title(l, y) {
    const s = sp(l - 53.3 * B, 1.6, .76), up = upAt(l), z = mix(1, .56, up);
    g.save(); g.translate(CX + offAt(l), y); g.scale(z, z);
    text('2', -170 - (1 - s) * 800, 128, 360, 'Big', PAPER, { al: 'right', a: cl(s * 2) }); text('26', 166 + (1 - s) * 800, 128, 360, 'Big', PAPER, { a: cl(s * 2), ls: -8 });
    g.restore();
    if (l < 55.2 * B) return;
    const n = 8, p = track(TURN, l, 1.7, .84), cy = 690 + (1 - up) * 1000;
    Array.from({ length: n }, (_, k) => [k, ((k - p + n / 2) % n + n) % n - n / 2]).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1])).forEach(([k, d]) => {
      const e = Math.abs(d); if (e > 3.2) return;
      const x = CX + Math.sign(d) * (330 * e - 34 * e * e), q = 1 - .17 * e, a = cl(3.2 - e);
      photo(spread(k, 8), x, cy, 510, 680, { r: 30, k: q, rot: d * .035, a });
      if (e > .02) { g.save(); g.globalAlpha = Math.min(.6, e * .28) * a; g.fillStyle = INK; g.translate(x, cy); g.rotate(d * .035); g.scale(q, q); rr(-255, -340, 510, 680, 30); g.fill(); g.restore(); }
    });
  }

  // ---- 7. a roll of film runs to the horizon, and the dot rises as the sun (60 to 68)
  const HY = 330, road = (x, z) => [CX + x / z, HY + (SH + 20 - HY) / z];
  function quad(x0, x1, z0, z1, c) { g.fillStyle = c; g.beginPath(); g.moveTo(...road(x0, z0)); g.lineTo(...road(x1, z0)); g.lineTo(...road(x1, z1)); g.lineTo(...road(x0, z1)); g.fill(); }
  function strip(l) {
    const open = sp(l - 60.7 * B, 1.3, .92), far = mix(1.02, 60, inn(open)), run = Math.max(0, l - 60.7 * B) * 1.5, wd = 330 * cl(open);
    const sky = g.createLinearGradient(0, 0, 0, HY); sky.addColorStop(0, 'rgba(255,170,110,0)'); sky.addColorStop(1, 'rgba(255,150,90,.5)');
    g.save(); g.globalAlpha = ramp(l, 61 * B, 64 * B); g.fillStyle = sky; g.fillRect(0, 0, W, HY); g.restore();
    circle(...sun(l), RED);
    g.fillStyle = PAPER; g.fillRect(0, HY, W, SH - HY);
    quad(-wd, wd, .9, far, INK);
    for (let k = 0; k < 90; k++) {
      const z = k * .25 - (run % .25) + .8, z0 = Math.max(.85, z), z1 = Math.min(far, z + .11); if (z1 <= z0) continue;
      quad(-wd * .92, -wd * .8, z0, z1, PAPER); quad(wd * .8, wd * .92, z0, z1, PAPER);
    }
    for (let k = 0; k < 24; k++) { const z = k - (run % 1) + .7, z0 = Math.max(.85, z), z1 = Math.min(far, z + .035); if (z1 > z0) quad(-wd * .66, wd * .66, z0, z1, '#5a5046'); }
    // the photos stand along both sides and pass by, the furthest drawn first
    for (let k = 11; k >= 0; k--) {
      const z = 3.1 + Math.floor(k / 2) * 1.15 + (k % 2) * .5 - Math.max(0, l - 61 * B) * 1.55; if (z <= .55 || z >= 9) continue;
      const [x, y] = road((k % 2 ? 1 : -1) * 620, z), w = 520 / z, h = w * 4 / 3;
      photo(pic(k * 5 + 3), x, y - h / 2, w, h, { r: 24 / z, rot: k % 2 ? .03 : -.03, a: ramp(l, 61 * B, 62.2 * B) * ramp(9 - z, 0, 2.5), sh: cl(1.4 / z) });
    }
    if (l < 62.6 * B) circle(...roll(l), RED);
  }
  // The dot rolls down the film to the horizon (60.3 to 62.6), then comes up behind it as the sun.
  const Z0 = (SH + 20 - HY) / (CY - HY);
  const roll = l => { const z = Z0 * Math.exp(4.2 * io((l - 60.3 * B) / (2.3 * B))), q = Z0 / z, [x, y, r] = dotAt(l - late(), l); return [CX + (x - CX) * q, road(0, z)[1] + (y - CY) * q, r * q]; };
  const sun = l => { const r = ramp(l, 62.2 * B, 67.4 * B); return [CX, HY + 24 - r * 44, 24 * ramp(l, 62.2 * B, 62.9 * B) + r * 170]; };

  // ---- 8. the sun fills the stage (67 to 74)
  function ending(l) {
    const k = ramp(l, 67 * B, 68.4 * B), [x, y, r] = sun(l), a = sp(l - 68.2 * B, 1.5, .85), b = sp(l - 69 * B, 1.5, .85), c = sp(l - 70 * B, 1.5, .95);
    g.save(); clip(0, 0, W, HY + (SH - HY) * inn((l - 67 * B) / (.8 * B)));   // it comes out from behind the horizon
    circle(x, y, mix(r, 1500, inn(k) * .4 + k * .6), RED); g.restore();
    text('2026, done.', CX, 520 + (1 - a) * 120, 178, 'Big', PAPER, { a: cl(a), al: 'center', ls: -7 });
    text('see you in 2027', CX, 670 + (1 - b) * 120, 138, 'Ser', INK, { a: cl(b), al: 'center' });
    text(o.name, CX, 790 + (1 - c) * 60, fit(o.name, 42, 'San', 900), 'San', PAPER, { a: cl(c), al: 'center' });
  }

  // ---- the dot: one unbroken path from the first cut to the last
  const late = () => o.numbers.length ? 0 : SKIP * B;
  function dotAt(t, l) {
    const b = t / B, lb = l / B, counted = o.numbers.length > 0;
    const wx = 58 + track(WB.map((q, k) => [q, wordW(k)]), t, 2.2, .9) + 34;
    const stops = [[8, CX, CY], [15, LX + 12, LY], [33.6, wx, 312], [41.5, CX, CY], ...(counted ? [[47.4, 74, 82], [52.1, CX, CY]] : [])];
    let x = CX, y = CY;
    for (let i = 1; i < stops.length; i++) { const s = sp(t - stops[i][0] * B, 1.5, .88); x += (stops[i][1] - stops[i - 1][1]) * s; y += (stops[i][2] - stops[i - 1][2]) * s; }
    const up = upAt(l); y += (170 - CY) * (up - sp(l - 59.5 * B, 1.6, 1)); x += offAt(l);
    const swell = inn((b - 45.6) / 1.6) * 70 * (1 - sp(t - 47.2 * B, 2, 1));
    let r;
    if (b < 14) r = 1500 * (1 - sp(t - 8 * B, 1.5, 1)) + 26 + inn((b - 12.4) / 1.5) * 49;   // opens the paper up from full red
    else r = track([[14, 0], [15, 13], [33.6, 20], [41.5, 24], ...(counted ? [[47.4, 16], [52.1, 30]] : [[46, 30]])], t, 1.8, .85);
    if (lb > 53) r = mix(r, 128, sp(l - 53 * B, 1.8, .7)) * mix(1, .56, up) + (80 - 128 * .56) * sp(l - 59.5 * B, 1.4, 1);
    return [x, y, r + swell];
  }

  function draw(t, photos, said) {
    P = photos.slice(0, MOST); o = said;
    const l = t + late(), b = t / B, lb = l / B, dot = dotAt(t, l);
    P.forEach(prints);                                       // all made on the first frame, before the clock starts
    backdrop(t);
    g.save(); g.translate(0, SY); clip(0, 0, W, SH);
    g.fillStyle = PAPER; g.fillRect(0, 0, W, SH);
    if (b < 8) calendar(t);
    if (b >= 8 && b < 14.05) collage(t);
    const pan = ramp(t, 33 * B, 34.8 * B);                   // the frames slide off while the next page comes in
    if (b >= 14 && b < 34.9) { g.save(); g.translate(-1140 * pan, 0); frames(t); g.restore(); }
    if (b >= 33 && b < 47.3) { if (b < 42.4) { g.save(); g.translate(1140 * (1 - pan), 0); words(t); g.restore(); } if (b > 41.5) wall(t); pairs(t); }
    if (o.numbers.length && b >= 47.2 && b < 53.4) numbers(t);
    if (lb >= 52.4 && lb < 60.9) {
      g.save(); g.beginPath(); g.arc(dot[0], dot[1], 1500 * inn((lb - 52.4) / 1.2), 0, 7); g.clip(); g.fillStyle = INK; g.fillRect(0, 0, W, SH); if (lb > 53) title(l, dot[1]); g.restore();
    }
    if (lb >= 59.3 && lb < 61) circle(dot[0], dot[1], 1600 * inn((lb - 59.3) / 1.1), PAPER);
    if (lb >= 60.4) strip(l);
    if (lb >= 67) ending(l);
    if (b >= 8 && lb <= 60.4) circle(...dot, RED);
    g.restore();
  }

  // What the made-for-it score plays, as [seconds, kind].
  function sounds(said) {
    const off = said.numbers.length ? 0 : SKIP, list = [];
    const at = (b, kind) => list.push([b * B, kind]), end = (b, kind) => at(b - off, kind);
    STEPS.slice(1).forEach(([b]) => at(b, 'tick')); at(7, 'dive');
    COL.forEach((_, k) => at(8.5 + k * .5, k % 2 ? 'tick' : 'land')); at(13, 'dive');
    TWELVE.forEach(k => at(frameBeat(k), 'land'));
    WB.forEach(b => at(b, 'land')); at(41.8, 'dive'); at(46.2, 'dive');
    said.numbers.forEach((_, i) => at(NUM_AT(i), 'land'));
    end(53, 'land'); [55.4, 56.7, 57.7, 58.7].forEach(b => end(b, 'tick')); end(59.3, 'dive'); end(62.4, 'land'); end(67, 'dive'); end(68.2, 'land'); end(69, 'land');
    return list;
  }

  // The fonts a canvas needs have to be asked for by the letters they will draw.
  const MOST = 24;
  const fonts = said => {
    const all = [...said.title, ...said.labels, ...said.words, said.name, ...said.numbers.flat(), 'this year was 0123456789'].join(' ');
    const wanted = [['Big', all], ['San', all], ['Ser', all.replace(new RegExp(VIET, 'g'), '')]];
    return Promise.all([...wanted.map(([f, s]) => document.fonts.load(font(f, 40, s), s)), document.fonts.load('italic 500 40px "Be Vietnam Pro"', all)])
      .catch(() => { /* the fallback fonts still draw */ }).then(() => { widths = new Map(); });
  };
  return { beat: B, most: MOST, total: said => (BEATS - (said.numbers.length ? 0 : SKIP)) * B, sounds, fonts, draw, free };
};
