'use strict';
// The "keepers" effect: a film contact sheet fills up. Film is pulled out of its canister while cut-out letters spell
// "Recap", then roll after roll flicks past, each photo smaller than the last, and the last one of a roll stays in
// its frame with a red pencil ring round it. The view pulls back to the whole sheet at the end.
// draw(t) is the whole frame at t seconds and keeps nothing between frames. Everything is counted in beats of the
// featured track.
//
// makeKeepers(ctx) gives { beat, most, rolls, plan, total, rollAt, sounds, fonts, draw, free }. "o" below is what the
// visitor typed: { names: [6], line }
window.makeKeepers = ctx => {
  const W = 1080, H = 1920, B = 60 / 126.7, MOST = 24, ROLLS = 6;
  const OPEN = 3, HOLD = 5, NAMED = .7;                       // beats: before the first roll, after the last one, and to write a name
  const g = ctx;

  // ---- the plan: which photos make which roll, and when, in beats
  const upright = p => p.img.naturalHeight > p.img.naturalWidth;
  function plan(photos) {
    const P = photos.slice(0, MOST), n = P.length, count = Math.min(ROLLS, Math.max(1, Math.floor(n / 2)));
    const rolls = [], starts = []; let i = 0, at = OPEN;
    for (let r = 0; r < count; r++) {
      const size = Math.floor(n / count) + (r < n % count ? 1 : 0);
      rolls.push(Array.from({ length: size }, (_, q) => i + q)); starts.push(at);
      i += size; at += size > 2 ? 3 : 2;
    }
    return { shape: P.filter(upright).length * 2 > n ? 'tall' : 'wide', rolls, starts, end: at, beats: at + HOLD };
  }
  const down = roll => (roll.length - 1) / 2;                 // a photo every half beat: when the keeper lands, from the roll's start
  const total = photos => plan(photos).beats * B;
  function rollAt(k, photos) {
    const { rolls, starts, beats } = plan(photos);
    return (rolls[k] ? starts[k] + Math.max(NAMED, down(rolls[k]) + .45) : beats) * B;
  }

  // What the made-for-it score plays, as [seconds, kind].
  function sounds(photos) {
    const { rolls, starts } = plan(photos), list = [0, .5, 1, 1.5, 2].map(b => [b * B, 'tick']);
    rolls.forEach((roll, r) => {
      roll.forEach((_, q) => list.push([(starts[r] + q / 2) * B, q === roll.length - 1 ? 'land' : 'tick']));
      list.push([(starts[r] + down(roll) + .5) * B, 'ring']);
    });
    return list.sort((a, b) => a[0] - b[0]);
  }

  // ---- motion
  const cl = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), mix = (a, b, k) => a + (b - a) * k;
  const out = k => 1 - Math.pow(1 - cl(k), 3), soft = k => { k = cl(k); return k * k * (3 - 2 * k); };
  const rnd = (a, b) => { const x = Math.sin(a * 127.1 + b * 311.7) * 43758.5453; return x - Math.floor(x); };

  // ---- the sheet: strips of film on a light table, with frames that lie or stand like most of the photos
  const EDGE = 52, GAP = 80, TILT = [-.008, .006, -.005], RED = '#d8301f', FILM = '#17120f', DARK = '#2b221c';
  const SHAPES = {
    wide: { fw: 478, fh: 319, pitch: 500, first: 290, cols: 2, from: -2, to: 2 },   // from, to: the frames on a strip
    tall: { fw: 320, fh: 427, pitch: 340, first: 200, cols: 3, from: -3, to: 3 },
  };
  function sheetFor({ shape, rolls }) {
    const s = SHAPES[shape], rows = Math.ceil(rolls.length / s.cols), sh = s.fh + 2 * EDGE, block = rows * sh + (rows - 1) * GAP;
    const top = 1005 - block / 2, can = sh / 423, canX = -14 - 148 * can, left = canX - 148 * can - 64;
    return { ...s, rows, sh, top, can, canX, midX: (left + W) / 2, far: Math.min(.74, W / (W - left)), block,
      rowY: r => top + r * (sh + GAP) + sh / 2 };
  }
  // Where frame `col` of strip `row` is; -1 is the one left of the first.
  function slot(s, row, col) {
    const dx = s.first + col * s.pitch - W / 2, a = TILT[row];
    return { x: W / 2 + dx * Math.cos(a), y: s.rowY(row) + dx * Math.sin(a), a };
  }

  // ---- photos: one copy of each, no bigger than its moment needs, all made on the first frame
  const FIRST = 1240 * 827, NEXT = 740 * 493, LANDS = 600 * 400;   // how big a photo is when it flicks past, and as it lands
  const flick = (q, m) => mix(FIRST, NEXT, m > 2 ? q / (m - 2) : 0);
  const shapeOf = p => cl(p.img.naturalWidth / p.img.naturalHeight, .5, 2);
  function copy(p, area, s) {
    if (p.keeper && p.keeper.width) return;
    const a = shapeOf(p), iw = p.img.naturalWidth, ih = p.img.naturalHeight, sw = Math.min(iw, ih * a), sh = sw / a;
    const w = Math.min(sw, Math.max(Math.sqrt(area * a), s.fw * 1.1, s.fh * 1.1 * a)), c = document.createElement('canvas');
    c.width = Math.round(w); c.height = Math.round(w / a);
    const x = c.getContext('2d'); x.imageSmoothingQuality = 'high';
    x.drawImage(p.img, (iw - sw) / 2, (ih - sh) * .4, sw, sh, 0, 0, c.width, c.height);
    p.keeper = c;
  }
  function free(p) { if (p.keeper) { p.keeper.width = p.keeper.height = 0; p.keeper = null; } }   // Safari frees a dropped canvas late
  let now = null;                                             // the photos of the last frame, their plan and their sheet
  function planFor(photos) {
    const P = photos.slice(0, MOST);
    if (!now || now.P.length !== P.length || P.some((p, i) => p !== now.P[i])) {
      if (now) now.P.forEach(free);                           // a photo's size in the reel changes with its place
      const pl = plan(P); now = { ...pl, P, sheet: sheetFor(pl) };
    }
    for (const roll of now.rolls) roll.forEach((i, q) => copy(P[i], q === roll.length - 1 ? LANDS : flick(q, roll.length), now.sheet));
    return now;
  }
  function photo(p, x, y, w, h, a) {                          // the middle of the photo, filling this rectangle
    const c = p.keeper, r = w / h, sw = Math.min(c.width, c.height * r), sh = sw / r;
    g.save(); g.translate(x, y); g.rotate(a);
    g.drawImage(c, (c.width - sw) / 2, (c.height - sh) * .4, sw, sh, -w / 2, -h / 2, w, h); g.restore();
  }

  // ---- the film. A strip is drawn once and used for every row; only its numbers differ.
  let strip = null, stripFor = null;
  function stripOf(s) {
    if (stripFor === s.pitch) return strip;
    if (strip) strip.width = strip.height = 0;
    const c = document.createElement('canvas'), wide = (s.to - s.from + 1) * s.pitch, hole = s.pitch / Math.round(s.pitch / 62.5);
    c.width = wide + 60; c.height = s.sh + 60;
    const x = c.getContext('2d'); x.translate(30, 30);
    x.shadowColor = 'rgba(60,45,25,.35)'; x.shadowBlur = 16; x.shadowOffsetY = 5; x.fillStyle = FILM; x.fillRect(0, 0, wide, s.sh);
    x.shadowColor = 'transparent'; x.fillStyle = DARK;
    for (let k = 0; k * s.pitch < wide; k++) x.fillRect((k + .5) * s.pitch - s.fw / 2, EDGE, s.fw, s.fh);
    x.fillStyle = '#fbf7ec'; x.beginPath();
    for (let at = hole / 2; at < wide; at += hole) for (const y of [8, s.sh - 30]) if (x.roundRect) x.roundRect(at - 16, y, 32, 22, 5); else x.rect(at - 16, y, 32, 22);
    x.fill();
    strip = c; stripFor = s.pitch; return c;
  }
  function film(s, row, slide) {
    const c = stripOf(s), x0 = s.first - W / 2;
    g.save(); g.translate(W / 2, s.rowY(row)); g.rotate(TILT[row]);
    if (!row) { g.beginPath(); g.rect(s.canX - W / 2, -s.sh, 3 * W, 2 * s.sh); g.clip(); }   // the first one comes out of the canister
    g.translate(slide, 0); g.drawImage(c, x0 + (s.from - .5) * s.pitch - 30, -s.sh / 2 - 30);
    g.fillStyle = '#e9a23b'; g.font = '500 13px "JetBrains Mono", monospace'; g.textAlign = 'left'; g.textBaseline = 'middle';
    for (let k = -1; k <= s.cols; k++) {
      const x = x0 + k * s.pitch - s.fw / 2, no = row * s.cols + k + 1 + (k < 0 ? 24 : 0);
      g.fillText('FONDER 400', x + 6, -s.fh / 2 - 8); g.fillText('▸ ' + no, x + s.fw * .69, -s.fh / 2 - 8); g.fillText(no + 'A', x + 6, s.fh / 2 + 9);
    }
    g.restore();
  }
  let can = null;
  function canister(s, b) {
    if (!can || !can.naturalWidth) return;
    const w = 640 * s.can;
    g.save(); g.translate(s.canX, s.rowY(0) + 2); g.rotate(TILT[0] + Math.sin(b * 9) * .012 * (1 - cl(b / 2.4)));
    g.shadowColor = 'rgba(50,35,20,.45)'; g.shadowBlur = 30; g.shadowOffsetY = 14; g.drawImage(can, -w / 2, -w / 2, w, w); g.restore();
  }

  // ---- "Recap", cut out of magazines. The outlines are from tools/recap_letters.swift; fonts/OFL-recap-letters.txt has the
  // fonts' licences. Each letter: [ink, its side, paper, size, x and y from the middle of the word, tilt, the paper's corners]
  const RECAP = [
    { w: 196.4, h: 200, d: 'M0 157.8L12.9 157.8L12.9 42.2L0 42.2L0 0L118 0Q151.2 0 168.6 13.6Q186.1 27.2 186.1 57.8Q186.1 75.1 179.2 87.7Q172.2 100.3 159.4 105.1L159.6 107.7Q184.3 111.6 184.3 138L184.3 157.8L196.4 157.8L196.4 200L114.9 200L114.9 139.6Q114.9 129.6 112 124.4Q109 119.3 102.7 117.5Q96.4 115.7 84.8 115.7L84.8 157.8L101.8 157.8L101.8 200L0 200ZM98.7 84.3Q106.2 84.3 109.9 80.3Q113.6 76.3 113.6 67.9L113.6 58.6Q113.6 50.1 109.9 46.1Q106.2 42.2 98.7 42.2L84.8 42.2L84.8 84.3Z' },
    { w: 173, h: 160.5, d: 'M86.3 0Q128.5 0 150.7 19.8Q173 39.5 173 80.2L173 90.1L57.8 90.1Q57.8 106.7 65.3 115.1Q72.7 123.5 88.7 123.5Q103.2 123.5 110 117.4Q116.9 111.3 116.9 101.2L173 101.2Q173 129.1 151.7 144.8Q130.5 160.5 89.8 160.5Q47.1 160.5 23.5 140.6Q0 120.6 0 80.2Q0 40.7 23 20.3Q45.9 0 86.3 0ZM88.7 36.9Q61.3 36.9 58.1 62.8L114.5 62.8Q114.5 50.9 107.7 43.9Q100.9 36.9 88.7 36.9Z' },
    { w: 126.4, h: 154.8, d: 'M50.9 154.8Q28.5 154.8 14.2 139.7Q0 124.5 0 97.3Q0 77.9 6.7 60.5Q13.3 43 25.3 29.4Q37.3 15.8 52.9 7.9Q68.5 0 86.4 0Q97 0 106.2 3.3Q115.5 6.7 121.1 12.7Q126.7 18.8 126.4 27Q126.1 35.2 121.2 39.8Q116.4 44.5 108.5 44.5Q100 44.5 94.8 39.4Q89.7 34.2 86.7 27.6L84.8 22.4Q80.6 12.4 77.4 10.5Q74.2 8.5 66.7 14.8Q58.5 21.8 51.4 33.6Q44.2 45.5 40 59.7Q35.8 73.9 35.8 88.8Q35.8 111.5 45.6 122.3Q55.5 133 72.1 133Q83 133 93.6 126.1Q104.2 119.1 113.3 106.7L117.6 109.7Q111.2 121.5 101.2 131.8Q91.2 142.1 78.3 148.5Q65.5 154.8 50.9 154.8Z' },
    { w: 151.1, h: 141.7, d: 'M65.7 71.7L74 71.7L74 49.7Q74 22.6 71 13.3Q68 4 59.4 4Q54.3 4 50.1 6.7Q46 9.4 46 14.1Q46 18.9 47.7 23.7L54.9 23.7Q57.1 29.7 57.1 38.1Q57.1 46.6 50 52.7Q42.9 58.9 32 58.9Q7.4 58.9 7.4 35.1Q7.4 0 67.1 0Q101.1 0 114.1 11.6Q127.1 23.1 127.1 54L127.1 112Q127.1 126.9 135.4 126.9Q145.1 126.9 146.9 97.4L151.1 97.7Q150 122.9 141.7 132.3Q133.4 141.7 114.6 141.7Q80.3 141.7 75.1 120.6Q71.4 131.4 64 136.6Q56.6 141.7 42.3 141.7Q0 141.7 0 107.1Q0 86.9 16.1 79.3Q32.3 71.7 65.7 71.7ZM54.3 106.9Q54.3 121.7 55.9 126Q57.4 130.3 61.9 130.3Q66.3 130.3 70.1 123Q74 115.7 74 102.9L74 76.3L72 76.3Q54.3 76.3 54.3 102.3L54.3 106.9Z' },
    { w: 184.3, h: 224.8, d: 'M111.7 0Q133.8 0 150.3 10.8Q166.8 21.6 175.6 40.1Q184.3 58.6 184.3 81.6Q184.3 104.5 175.6 123Q166.8 141.5 150.3 152.3Q133.8 163.1 111.7 163.1Q98.6 163.1 87.3 158Q76 152.8 67.4 143.2L67.4 190.2L95.5 190.2Q99.6 190.2 101.8 191.6Q104 192.9 105.1 196.6Q106.1 200.3 106.1 207.4Q106.1 214.5 105.1 218.2Q104 221.9 101.8 223.3Q99.6 224.8 95.5 224.8L10.6 224.8Q6.6 224.8 4.4 223.4Q2.2 222.1 1.1 218.4Q0 214.7 0 207.6Q0 200.5 1.1 196.8Q2.2 193.1 4.4 191.7Q6.6 190.2 10.6 190.2L25.3 190.2L25.3 38.2L10.6 38.2Q6.6 38.2 4.4 36.9Q2.2 35.6 1.1 31.8Q0 28.1 0 21.1Q0 14 1.1 10.3Q2.2 6.6 4.4 5.1Q6.6 3.7 10.6 3.7L50 3.7Q55.8 3.7 58.2 6.1Q60.7 8.6 60.7 14.3L60.7 28.5Q69.4 15 82.6 7.5Q95.7 0 111.7 0ZM105 38.2Q94.2 38.2 85.4 43.3Q76.7 48.4 71.4 58.2Q66.2 68.1 66.2 81.6Q66.2 95 71.4 104.9Q76.7 114.7 85.4 119.8Q94.2 124.9 105 124.9Q115.4 124.9 123.2 119.5Q130.9 114.2 135 104.5Q139.2 94.7 139.2 81.6Q139.2 68.4 135 58.6Q130.9 48.9 123.2 43.6Q115.4 38.2 105 38.2Z' },
  ];
  const CUT = [
    ['#ef7f9f', '#a93a60', '#f5ead2', .95, -443, 0, -.09, [[-118, -150], [112, -138], [120, 146], [-108, 152]]],
    ['#fffaf0', null, '#df4320', 1.06, -211, 17, .05, [[-104, -150], [110, -156], [102, 150], [-112, 140]]],
    ['#f6b3c6', null, '#1d5238', 1.24, 4, -14, -.06, [[-108, -142], [100, -152], [112, 146], [-98, 152]]],
    ['#b9dccd', '#1f4a45', '#4a8a80', 1.28, 224, 14, .07, [[-116, -140], [114, -150], [106, 148], [-110, 142]]],
    ['#1a1512', null, '#f3b81f', .9, 444, -4, -.05, [[-106, -152], [110, -144], [116, 150], [-112, 144]]],
  ];
  let paths = null;
  function letters(s, b, near) {
    paths = paths || RECAP.map(l => new Path2D(l.d));
    const cut = CUT.map((c, i) => ({ c, i, k: (b - i * .5) / .32 + 1 })).filter(l => l.k > 0);   // each lands on its half beat
    const y = s.top - 522 - near * Math.max(0, s.top - 300);   // with few strips they would still be in view in close, so they move up and out
    const each = f => { for (const { c, i, k } of cut) {
      const e = out(k), size = mix(1.45, 1, e);
      g.save(); g.translate(s.midX + c[4], y + c[5]); g.scale(size, size); g.rotate(c[6] + mix(.16, 0, e));
      g.beginPath(); c[7].forEach(([x, y]) => g.lineTo(x, y)); g.closePath(); f(c, i); g.restore();
    } };
    const border = () => { g.lineJoin = 'round'; g.strokeStyle = '#fff'; g.lineWidth = 36; g.stroke(); };
    each(() => { g.shadowColor = 'rgba(50,35,20,.38)'; g.shadowBlur = 18; g.shadowOffsetY = 8; border(); });
    each(border);                                             // again, so that no shadow falls on a neighbour's edge
    each(([ink, side, paper, size], i) => {
      const { w, h } = RECAP[i];
      g.fillStyle = paper; g.fill(); g.clip();
      g.save(); g.scale(size, size); g.translate(-w / 2, -h / 2);
      if (side) { g.fillStyle = side; g.save(); for (let d = 0; d < 13; d++) { g.translate(1, 1); g.fill(paths[i]); } g.restore(); }
      g.fillStyle = ink; g.fill(paths[i]); g.restore();
      g.fillStyle = 'rgba(255,255,255,.1)'; g.beginPath(); g.moveTo(-160, -170); g.lineTo(20, -170); g.lineTo(-90, 170); g.lineTo(-160, 170); g.fill();
    });
  }

  // ---- the red pencil
  const HAND = '"Patrick Hand", cursive';
  function write(text, x, y, size, most, k) {                 // written in from the left, no wider than `most`
    if (k <= 0 || !text) return;
    g.save(); g.translate(x, y); g.rotate(-.02); g.textAlign = 'left'; g.textBaseline = 'alphabetic'; g.font = `${size}px ${HAND}`;
    let w = g.measureText(text).width;
    if (w > most) { size *= most / w; w = most; g.font = `${size}px ${HAND}`; }
    g.beginPath(); g.rect(-6, -size * 1.4, (w + 14) * cl(k), size * 2); g.clip(); g.fillStyle = RED; g.fillText(text, 0, 0); g.restore();
  }
  function ring(s, at, i, k) {
    if (k <= 0) return;
    const n = 90, end = Math.floor(n * 1.07 * cl(k)), from = -2.9 + rnd(i, 3) * 1.7, p = .5 + rnd(i, 6) * .14;
    g.save(); g.translate(at.x, at.y); g.rotate(at.a + (rnd(i, 4) - .5) * .1); g.strokeStyle = RED; g.lineCap = g.lineJoin = 'round';
    for (const [width, alpha, o] of [[9, .88, 0], [4, .5, 2.5]]) {
      g.globalAlpha = alpha; g.lineWidth = width; g.beginPath();
      for (let q = 0; q <= end; q++) {
        const a = from + q / n * Math.PI * 2, c = Math.cos(a), d = Math.sin(a), grow = .985 + .07 * q / n + .018 * Math.sin(a * 2 + i * 1.9) + .008 * Math.sin(a * 5 + i);
        g.lineTo(Math.sign(c) * Math.pow(Math.abs(c), p) * (s.fw / 2 + 2) * grow + o, Math.sign(d) * Math.pow(Math.abs(d), p) * (s.fh / 2 + 6) * grow + o);
      }
      g.stroke();
    }
    g.restore();
  }

  // ---- a photo on its way to the sheet
  function passing({ P, rolls, sheet: s }, r, u, at) {
    const roll = rolls[r], m = roll.length, q = Math.min(m - 1, Math.floor(u * 2)), f = u * 2 - q, p = P[roll[q]], a = shapeOf(p);
    let w, h, far, tilt, blur = 46;
    if (q < m - 1) {
      w = Math.sqrt(flick(q, m) * a) * (1 - .05 * out(f)); h = w / a; far = m > 2 ? .7 * q / (m - 2) : 0; tilt = (rnd(roll[q], 1) - .5) * .05;
    } else {
      const e = out(f / .75), w0 = Math.sqrt(LANDS * a);
      if (e >= 1) return;                                     // it is in its frame by now
      w = mix(w0, s.fw, e); h = mix(w0 / a, s.fh, e); far = mix(.88, 1, e); tilt = mix(.02, at.a, e); blur = 26 * (1 - e);
    }
    const x = mix(W / 2, at.x, far), y = mix(H * .47, at.y, far);
    g.save(); g.shadowColor = 'rgba(40,28,15,.4)'; g.shadowBlur = blur; g.shadowOffsetY = blur * .4; g.fillStyle = FILM;
    g.translate(x, y); g.rotate(tilt); g.fillRect(-w / 2, -h / 2, w, h); g.restore();
    photo(p, x, y, w, h, tilt);
  }

  function draw(t, photos, o) {
    const pl = planFor(photos), { P, rolls, starts, end, sheet: s } = pl, b = t / B + 1e-6;
    const near = soft((b - 1.7) / 1.3) * (1 - soft((b - end + .1) / 1.7));   // 0: all of the sheet in view, 1: in close
    const zoom = Math.exp(mix(Math.log(s.far), 0, near)) * (1 + .012 * cl((b - end - 1.6) / 3.4));
    const midY = (s.top - 692 + s.top + s.block) / 2 + 40 / s.far;
    const table = g.createRadialGradient(W / 2, H * .45, 200, W / 2, H * .45, 1250);
    table.addColorStop(0, '#fffdf7'); table.addColorStop(1, '#e2dccf');
    g.save(); g.fillStyle = table; g.fillRect(0, 0, W, H);
    g.translate(W / 2, H / 2); g.scale(zoom, zoom); g.translate(-mix(s.midX, W / 2, near), -mix(midY, H / 2, near));

    for (let r = 1; r < s.rows; r++) film(s, r, 1950 * (1 - out((b + .1 - (r - 1) * .35) / 1.5)));
    film(s, 0, -1560 * (1 - out((b + .75) / 2.4)));
    canister(s, b);
    if (near < 1) letters(s, b, near);                        // out of view in close
    rolls.forEach((roll, r) => {
      const u = b - starts[r], m = roll.length, row = Math.floor(r / s.cols), col = r % s.cols, at = slot(s, row, col), landed = (m - 1) / 2 + .375;
      if (u < 0) return;
      write(o.names[r], at.x - s.fw / 2 + 8, at.y - s.sh / 2 - 16, 58, s.fw - 16, u / NAMED);
      if (u < landed) return;
      photo(P[roll[m - 1]], at.x, at.y, s.fw, s.fh, at.a);
      if (row && !col && m > 1) { const l = slot(s, row, -1); photo(P[roll[m - 2]], l.x, l.y, s.fw, s.fh, l.a); }   // one that was not kept
    });
    rolls.forEach((roll, r) => ring(s, slot(s, Math.floor(r / s.cols), r % s.cols), r, (b - starts[r] - down(roll) - .5) / .75));
    const r = starts.filter(x => x <= b).length - 1;
    if (r >= 0 && b - starts[r] < down(rolls[r]) + .5) passing(pl, r, b - starts[r], slot(s, Math.floor(r / s.cols), r % s.cols));
    write(o.line, 56, s.top - 122, 112, 960, (b - end - .5) / 1.4);
    g.restore();
  }

  // Loads the canister and the letters these words need, both kept once they are in.
  let picture = null;
  function fonts(o) {
    if (!picture) { can = new Image(); can.src = '/img/reel/kiosk-neg.webp'; picture = can.decode().catch(() => { /* the film is there without it */ }); }
    return Promise.all([picture, document.fonts.load(`58px ${HAND}`, [...o.names, o.line].join('') || 'a'), document.fonts.load('500 13px "JetBrains Mono"')])
      .catch(() => { /* the fallback font still draws */ });
  }

  return { beat: B, most: MOST, rolls: ROLLS, plan, total, rollAt, sounds, fonts, draw, free };
};
