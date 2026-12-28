'use strict';
// The "photo drift" effect: photos flash up one by one in the dark, near and far, while the view drifts in between
// them. Then it dives into one, the rest cut past full screen, and it comes to rest on the last.
// draw(t) is the whole frame at t seconds and keeps nothing between frames, so the preview can be scrubbed.
// Everything is counted in beats of the featured track.
//
// makeDrift(ctx) gives { beat, total, sounds, draw, free }. The first photo is the place behind the others, the
// last one is where the reel ends, and the one in the middle of the set is the one it dives into.
window.makeDrift = ctx => {
  const W = 1080, H = 1920, B = 60 / 126.7, MOST = 24;
  const DIVE = 14.25, LAND = 16, LAST = 3;                    // in beats: the dive, its landing, and the hold at the end
  const F = 1100, SIZE = 430;                                 // the lens, and how big a card is out in the room
  const g = ctx;

  // ---- motion
  const cl = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), mix = (a, b, k) => a + (b - a) * k;
  const rnd = (a, b) => { const x = Math.sin(a * 127.1 + b * 311.7) * 43758.5453; return x - Math.floor(x); };

  // ---- photos
  // Each photo is kept as a small card, and as a full-screen copy no bigger than its moment needs: a phone caps
  // the memory all of a page's canvases can hold.
  function copy(from, sx, sy, sw, sh, w, h) {
    const c = document.createElement('canvas'); c.width = Math.round(w); c.height = Math.round(h);
    const x = c.getContext('2d'); x.imageSmoothingQuality = 'high'; x.drawImage(from, sx, sy, sw, sh, 0, 0, c.width, c.height);
    return c;
  }
  const kept = p => p.drift || (p.drift = {});
  const shape = p => cl(p.img.naturalWidth / p.img.naturalHeight, .5, 2);
  function cover(p, aspect, most) {                           // the middle of the photo in this shape, `most` wide or less
    const iw = p.img.naturalWidth, ih = p.img.naturalHeight, sw = Math.min(iw, ih * aspect), sh = sw / aspect, w = Math.min(most, sw);
    return copy(p.img, (iw - sw) / 2, (ih - sh) / 2, sw, sh, w, w / aspect);
  }
  function card(p) {
    const d = kept(p); if (d.card) return d.card;
    const a = shape(p), sizes = [cover(p, a, 620 * Math.sqrt(a))];
    while (sizes[sizes.length - 1].width > 200) { const c = sizes[sizes.length - 1]; sizes.push(copy(c, 0, 0, c.width, c.height, c.width / 2, c.height / 2)); }
    return (d.card = sizes);
  }
  const full = (p, w) => { const d = kept(p); return d.full || (d.full = cover(p, W / H, w)); };
  const whole = p => { const d = kept(p); return d.whole || (d.whole = cover(p, shape(p), 1440 * shape(p))); };
  function place(p) {                                         // the photo behind it all: less colour, and dark
    const d = kept(p); if (d.place) return d.place;
    const c = cover(p, W / H, 720), x = c.getContext('2d'), w = c.width, h = c.height;
    x.globalCompositeOperation = 'saturation'; x.fillStyle = 'rgba(128,128,128,.5)'; x.fillRect(0, 0, w, h);
    x.globalCompositeOperation = 'source-over'; x.fillStyle = 'rgba(9,9,11,.66)'; x.fillRect(0, 0, w, h);
    const v = x.createRadialGradient(w / 2, h * .46, h * .2, w / 2, h * .46, h * .62);
    v.addColorStop(0, 'rgba(0,0,0,0)'); v.addColorStop(1, 'rgba(0,0,0,.5)'); x.fillStyle = v; x.fillRect(0, 0, w, h);
    return (d.place = c);
  }
  const empty = c => { if (c) c.width = c.height = 0; };      // Safari frees a dropped canvas late
  function free(p) {
    if (!p.drift) return;
    const { card: sizes = [], full: f, whole: w, place: b } = p.drift;
    [...sizes, f, w, b].forEach(empty); p.drift = null;
  }

  // ---- the plan: who goes where, worked out once for a set of photos
  // The cuts come three to a beat, then two, then one, with as few photos seen twice as the set allows.
  function cuts(n) {
    const most = Math.max(6, n - 2); let best = [0, 2];
    for (let a = 0; a <= 4; a++) for (let b = 1; b <= 4; b++) if (3 * a + 2 * b + 2 <= most && 3 * a + 2 * b >= 3 * best[0] + 2 * best[1]) best = [a, b];
    const list = []; let at = LAND;
    const run = (count, len) => { for (let k = 0; k < count; k++) { list.push([at, len]); at += len; } };
    run(best[0] * 3, 1 / 3); run(best[1] * 2, 1 / 2); run(2, 1);
    return { list, end: at };
  }
  // The view: always moving in, and a little to the side.
  const PACE = 78, eye = b => [b * 9 + 26 * Math.sin(b * .32), 14 * Math.sin(b * .4 + 1), b * PACE];
  let plan = null;
  function planFor(photos) {
    const P = photos.slice(0, MOST), n = P.length;
    if (plan && plan.P.length === n && P.every((p, k) => p === plan.P[k])) { copies(plan); return plan; }
    if (plan) plan.P.forEach(free);                           // a photo's part in the reel changes with its place
    const hero = Math.floor(n / 2), count = cl(n * 2, 16, 28), HERO = Math.round(count * .55), cards = [];
    const [ex, ey, ez] = eye(DIVE), box = (c, b) => { const [x, y, z] = eye(b), k = F / (c.z - z); return [(c.x - x) * k, (c.y - y) * k, c.w * k / 2, c.h * k / 2]; };
    const over = (p, q) => Math.max(0, Math.min(p[0] + p[2], q[0] + q[2]) - Math.max(p[0] - p[2], q[0] - q[2])) * Math.max(0, Math.min(p[1] + p[3], q[1] + q[3]) - Math.max(p[1] - p[3], q[1] - q[3]));
    const landed = k => Math.round(k * 12.75 / (count - 1) * 4) / 4;
    const make = (k, i, x, y, z) => { const a = shape(P[i]); return { k, i, x, y, z, w: SIZE * Math.sqrt(a), h: SIZE / Math.sqrt(a), at: landed(k), rot: (rnd(k, 9) - .5) * .16, lean: (rnd(k, 8) - .5) * .16 }; };
    const main = make(HERO, hero, ex + 60, ey - 90, ez + 1450);
    for (let k = 0, i = 1; k < count; k++) {
      if (k === HERO) { cards.push(main); continue; }
      if (n > 1 && i % n === hero) i++;
      let best = null, least = Infinity;
      // Of many places, the one that hides the least when it lands and again just before the dive.
      for (let q = 0; q < 40; q++) {
        const at = landed(k), [x, y, z] = eye(at), far = mix(900, 3100, Math.pow((k * .618 + .3) % 1, .8));
        const c = make(k, i % n, x + (rnd(k, q) - .5) * 1040 * far / F, y + (rnd(k, q + 50) - .5) * 1760 * far / F, z + far);
        let cost = 0;
        for (const b of [at, DIVE]) {
          if (c.z - eye(b)[2] < 100) continue;                // gone past by then
          const me = box(c, b), area = me[2] * me[3] * 4;
          for (const o of [...cards, main]) {
            if (o.z - eye(b)[2] < 100) continue;
            const it = box(o, b), hid = over(me, it) / Math.min(area, it[2] * it[3] * 4);
            cost += hid * (o === main ? (c.z < main.z ? 40 : 6) : o.i === c.i ? 4 : 1.5);
            if (o.i === c.i) cost += 250 / (120 + Math.hypot(me[0] - it[0], me[1] - it[1]));   // the same photo, well apart
          }
          if (b !== at) continue;
          cost += Math.max(0, Math.abs(me[0]) + me[2] - 540) / 90 + Math.max(0, Math.abs(me[1]) + me[3] - 940) / 90;
          if (c.z - ez < 600) cost += 5 * cl(1 - Math.hypot(me[0], me[1] * .8) / 420);   // one that will pass close by keeps to the side
        }
        if (cost < least) { least = cost; best = c; }
      }
      cards.push(best); i++;
    }
    // The cuts go through the others in order; a small set goes round, so that no photo follows itself.
    const { list, end } = cuts(n), rest = P.map((_, i) => i).filter(i => i !== hero && i !== n - 1);
    const seq = list.map(([at, len], k) => ({ at, len, i: rest.length >= list.length ? rest[k] : (((n - 1 - list.length + k) % n) + n) % n }));
    plan = { P, hero: main, cards: cards.slice().sort((a, b) => b.z - a.z), seq, end };
    copies(plan);
    return plan;
  }
  // Every copy is made on the first frame, before the clock starts.
  function copies({ P, hero, seq }) {
    place(P[0]); P.forEach(card); whole(P[hero.i]); full(P[P.length - 1], W);
    for (const s of seq.slice().reverse()) full(P[s.i], s.len < 1 ? 720 : W);   // the longest looks first: they get the sharpest copy
  }

  // ---- drawing
  function room(b, pl) {
    const { P, hero, cards } = pl, u = cl((b - DIVE) / (LAND - DIVE)), e = Math.pow(u, 2.6);
    let [x, y, z] = eye(b);
    const back = place(P[0]), s = 1.1 + b * .006 + e * .5;
    g.drawImage(back, W / 2 - W * s / 2 - x * .12, H / 2 - H * s / 2 - y * .12, W * s, H * s);
    if (u > 0) {                                              // the distance shrinks by a steady share, faster and faster, until the photo covers the frame
      const near = Math.min(hero.w * F / W, hero.h * F / H) * .99, stay = Math.pow(near / (hero.z - eye(LAND)[2]), e);
      const aim = (1 - u * u * (3 - 2 * u)) * stay;
      x = hero.x - (hero.x - x) * aim; y = hero.y - (hero.y - y) * aim; z = hero.z - (hero.z - z) * stay;
    }
    for (const c of cards) {
      const age = (b - c.at) * B, d = c.z - z;
      if (age < 0 || d < 60) continue;
      const k = F / d, pop = mix(.72, 1, 1 - Math.pow(1 - cl(age / .22), 3)), w = c.w * k * pop, h = c.h * k * pop;
      const px = W / 2 + (c.x - x) * k, py = H / 2 + (c.y - y) * k, reach = (w + h) / 2;
      if (px + reach < 0 || px - reach > W || py + reach < 0 || py - reach > H) continue;
      const sizes = card(P[c.i]), flat = c === hero ? 1 - e : 1; let im = sizes[0]; for (const q of sizes) if (q.width >= w * .9) im = q;
      if (c === hero && w > sizes[0].width) im = whole(P[c.i]);
      g.save(); g.translate(px, py); g.rotate(c.rot * flat); g.transform(1, c.lean * flat, 0, 1, 0, 0);
      const all = c === hero ? 1 : cl((d - 60) / 260);        // one that comes too close clears the view
      g.globalAlpha = all; g.drawImage(im, -w / 2, -h / 2, w, h);
      const dim = cl((d - 900) / 2600) * .5, flash = age < .07 ? 1 : Math.pow(1 - cl((age - .07) / .3), 2);
      if (dim > .01) { g.globalAlpha = all * dim; g.fillStyle = '#08080a'; g.fillRect(-w / 2, -h / 2, w, h); }
      if (flash > .01) { g.globalAlpha = all * flash; g.fillStyle = '#fffdf6'; g.fillRect(-w / 2, -h / 2, w, h); }
      g.restore();
    }
  }
  const screen = (p, s) => g.drawImage(full(p, W), W / 2 - W * s / 2, H / 2 - H * s / 2, W * s, H * s);

  function draw(t, photos) {
    const pl = planFor(photos), b = t / B + 1e-6;
    g.save();
    if (b < LAND) room(b, pl);
    else if (b < pl.end) {
      const s = pl.seq.filter(q => q.at <= b).pop();
      screen(pl.P[s.i], 1.06 - .04 * cl((b - s.at) / s.len));
    } else screen(pl.P[pl.P.length - 1], 1 + .035 * (b - pl.end) / LAST);
    g.restore();
  }

  // What the made-for-it score plays, as [seconds, kind].
  function sounds(photos) {
    const { cards, seq, end } = planFor(photos), at = (b, kind) => [b * B, kind];
    return [...cards.map(c => at(c.at, c.k % 4 ? 'tick' : 'land')), at(DIVE + .75, 'dive'),
      ...seq.map(s => at(s.at, s.len < 1 && s.at > LAND ? 'tick' : 'land')), at(end, 'land')].sort((a, b) => a[0] - b[0]);
  }
  return { beat: B, total: photos => (cuts(Math.min(photos.length, MOST)).end + LAST) * B, sounds, draw, free };
};
