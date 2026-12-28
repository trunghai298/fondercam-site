'use strict';
// The "round room" effect: one curved band on black, like standing inside a round screen. The band never moves; what
// is on it does: panels fill it one by one, photos cut past, a slit opens from the middle and closes again, a wall of
// two rows fills up, and at the end the band slides to the last photo and off into black.
// draw(t) is the whole frame at t seconds and keeps nothing between frames. Everything is counted in beats of the
// featured track.
//
// makeRound(ctx) gives { beat, plan, total, sounds, draw, free }. "o" below is the page's settings:
//   { curve: 0 flat, 1 as measured; cut: beats per fast cut; colour: whether the slit opens in black and white }
window.makeRound = ctx => {
  const W = 1080, H = 1920, B = 60 / 126.7, MOST = 24, BEATS = 36;
  const MID = 958, TALL = 380;                               // the middle of the band, and how tall it is there
  const COLS = 5, COL = 300, SW = COLS * COL, SH = 570;      // the band laid flat, before it is bent
  const SLIT = 12, COLOUR = 14, CLOSE = 14.5, WALL = 16, LAST = 27, GAP = .12;

  const cl = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), soft = k => { k = cl(k); return k * k * (3 - 2 * k); };
  const shape = p => cl(p.img.naturalWidth / p.img.naturalHeight, .5, 3);

  // ---- the plan: which photo is where on the flat band, and when. x and w are in columns, y and h in band heights,
  // `at` and `to` in beats. An upright photo is always a panel; only a landscape one gets the whole band.
  function plan(photos, cut) {
    const P = photos.slice(0, MOST), n = P.length, cells = [], wide = i => shape(P[i]) > 1;
    // Photos wait in a line and go to the back of it once used. The last photo is kept for the end when there are enough.
    const line = P.map((_, i) => i).slice(0, n > 6 ? -1 : n);
    const take = q => { const [i] = line.splice(q, 1); line.push(i); return i; };
    const next = () => take(0), upright = () => take(Math.max(0, line.findIndex(i => !wide(i))));   // with no upright one, just the next
    const put = (i, x, w, at, to, y = 0, h = 1) => cells.push({ i, x, y, w, h, at, to });
    // Two columns: one landscape photo or two upright ones, each half a beat after the other. Gives the beat after them.
    function pair(x, at, to, y, h) {
      const i = next();
      if (wide(i)) { put(i, x, 2, at, to, y, h); return at + .5; }
      put(i, x, 1, at, to, y, h);
      if (at + .5 < to) put(upright(), x + 1, 1, at + .5, to, y, h);
      return at + 1;
    }
    // The whole band at once: a landscape photo, or an upright one with a neighbour on each side.
    function full(at, to) {
      const i = next(), w = COLS / 3;
      if (wide(i)) { put(i, 0, COLS, at, to); return; }
      put(upright(), 0, w, at, to); put(i, w, w, at, to); put(upright(), 2 * w, w, at, to);
    }
    const cuts = (at, to) => { for (; at < to; at += cut) full(at, Math.min(to, at + cut)); };

    const first = next();
    put(first, wide(first) ? 0 : 2, wide(first) ? COLS : 1, 0, 6);
    pair(0, 1.5, 6); pair(3, 2.5, 6); pair(0, 3.5, 6); pair(3, 4.5, 6); put(upright(), 2, 1, 5.5, 6);
    cuts(6, 8.5);
    for (let q = 0; q < 6; q++) { const i = next(), w = wide(i) ? 2 : 1.25; put(i, q / 5 * (COLS - w), w, 9 + q / 2, 9.45 + q / 2); }
    full(SLIT, CLOSE); full(CLOSE, WALL);
    const blocks = [[0, 0], [3, .5], null, [3, 0], [0, .5]];
    for (let at = WALL, q = 0; at < 22; q++) {
      const b = blocks[q % blocks.length];
      if (b) at = pair(b[0], at, 22, b[1], .5); else { put(upright(), 2, 1, at, 22); at += .5; }
    }
    line.push(...line.splice(0).sort((a, b) => a % 2 - b % 2 || a - b));   // every other photo, so that the same ones do not meet again
    cuts(22, 26.5);
    full(LAST, 32.5);
    const w = Math.min(COLS, shape(P[n - 1]) * SH / COL);
    put(n - 1, (COLS - w) / 2 - COLS - GAP, w, 28, BEATS);   // it waits left of the band until the band slides
    return cells;
  }
  const slide = b => (COLS + GAP) * (soft((b - 28) / 4) + soft((b - 32.75) / 2.9));
  const open = b => b < SLIT || b >= WALL ? 1 : soft((b - SLIT) / 1.4) * (1 - soft((b - CLOSE - .1) / 1.2));
  const total = () => BEATS * B;

  // What the made-for-it score plays, as [seconds, kind].
  function sounds(photos, o) {
    const at = [...new Set(plan(photos, o.cut).map(c => c.at))].filter(b => b !== SLIT && b !== CLOSE && b < 28);
    return [...at.map(b => [b * B, b % 1 ? 'tick' : 'land']), [SLIT * B, 'dive'], [CLOSE * B, 'land'], [28 * B, 'dive']].sort((a, b) => a[0] - b[0]);
  }

  // ---- photos: one copy of each, no bigger than the band needs
  function copy(p) {
    if (p.round && p.round.width) return;
    const iw = p.img.naturalWidth, ih = p.img.naturalHeight, a = shape(p), sw = Math.min(iw, ih * a), sh = sw / a;
    const c = document.createElement('canvas'); c.width = Math.round(Math.min(sw, a > 1 ? 1280 : 560)); c.height = Math.round(c.width / a);
    const x = c.getContext('2d'); x.imageSmoothingQuality = 'high';
    x.drawImage(p.img, (iw - sw) / 2, (ih - sh) * .35, sw, sh, 0, 0, c.width, c.height);
    p.round = c;
  }
  function free(p) { if (p.round) { p.round.width = p.round.height = 0; p.round = null; } }   // Safari frees a dropped canvas late
  let now = null;                                            // the photos of the last frame and their plan
  function planFor(photos, cut) {
    const P = photos.slice(0, MOST);
    if (!now || now.cut !== cut || now.P.length !== P.length || P.some((p, i) => p !== now.P[i])) {
      if (now) now.P.filter(p => !P.includes(p)).forEach(free);
      now = { P, cut, cells: plan(P, cut) };
    }
    P.forEach(copy);
    return now;
  }

  // ---- the flat band
  let flat = null;
  function band(b, { P, cells }, colour) {
    if (!flat) { flat = document.createElement('canvas'); flat.width = SW; flat.height = SH; }
    const g = flat.getContext('2d'), half = open(b) * SW / 2, off = slide(b);
    g.save(); g.fillStyle = '#000'; g.fillRect(0, 0, SW, SH);
    g.beginPath(); g.rect(SW / 2 - half, 0, half * 2, SH); g.clip();
    for (const c of cells) {
      if (b < c.at || b >= c.to) continue;
      // Whole pixels, so that no black line shows between two panels.
      const x = Math.round((c.x + off) * COL), y = Math.round(c.y * SH), w = Math.round((c.x + c.w + off) * COL) - x, h = Math.round((c.y + c.h) * SH) - y;
      if (x >= SW || x + w <= 0) continue;
      const im = P[c.i].round, zoom = 1 + .012 * (b - c.at), r = w / h, sw = Math.min(im.width, im.height * r) / zoom, sh = sw / r;
      g.drawImage(im, (im.width - sw) / 2, (im.height - sh) * .35, sw, sh, x, y, w, h);
    }
    if (colour && b >= SLIT && b < COLOUR) { g.globalCompositeOperation = 'saturation'; g.fillStyle = '#808080'; g.fillRect(0, 0, SW, SH); }
    g.restore();
  }

  // ---- bending it. The outline is that of a round wall seen from outside its middle, fitted to the reference: 380 px tall
  // in the middle and 1.48 times that at the edges. Photos widen towards the edges too, by half as much, so that faces keep their shape.
  const STEP = 2;
  let bent = null, bentFor = null;
  function bend(curve) {
    if (bentFor === curve) return bent;
    const cols = []; let u = 0;
    for (let x = 0; x < W; x += STEP) {
      const k = 1 + Math.pow((x + STEP / 2 - W / 2) / 1221, 2), z = (1.402 + Math.sqrt(1.402 * 1.402 - 4 * k * .402)) / (2 * k);
      const grow = 1 + curve * (1 / z - 1), w = 1 / Math.sqrt(grow);
      cols.push({ x, u, w, h: TALL * grow }); u += w;
    }
    cols.forEach(c => { c.u *= SW / u; c.w *= SW / u; });
    bentFor = curve; return (bent = cols);
  }

  function draw(t, photos, o) {
    const b = t / B + 1e-6;
    band(b, planFor(photos, o.cut), o.colour);
    ctx.save(); ctx.fillStyle = '#000'; ctx.fillRect(0, 0, W, H);
    for (const c of bend(o.curve)) ctx.drawImage(flat, c.u, 0, c.w, SH, c.x, MID - c.h / 2, STEP, c.h);
    ctx.restore();
  }

  return { beat: B, plan, total, sounds, draw, free };
};
