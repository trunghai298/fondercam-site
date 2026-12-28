'use strict';
// The "card fan" effect: your photos stand as printed cards in a fan. It spins back to the first one, then each
// card lifts out, faces you and drops to the other side while a counter walks down the edge. It ends on the card
// it opened on, so the reel loops. draw(t) is the whole frame at t seconds and keeps nothing between frames.
// Everything is counted in beats of the featured track.
//
// makeFan(ctx) gives { beat, most, total, sounds, fonts, draw, free }. "o" below is what the visitor typed:
//   { title, labels: [12] }
window.makeFan = ctx => {
  const W = 1080, H = 1920, B = 60 / 126.7, MOST = 12;
  const SPIN = 4, EACH = 2, LAST = 2;                        // beats: the spin back, each card, the extra hold on the last
  const CW = 580, CH = 846, SIDE = 34, TOP = 38;             // a card, and the paper around its photo
  const PW = CW - SIDE * 2, PH = PW * 4 / 3, R = 14;
  const EYE = 2300, CX = 505, CY = 1290, SIDES = 11;         // how far the eye is, the middle of the fan, cards on each side
  const INK = '#15181c';

  const cl = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), mix = (a, b, k) => a + (b - a) * k;
  const io = x => { x = cl(x); return x * x * (3 - 2 * x); };
  // A spring let go at 0 and settling on 1, in closed form. f: speed, z: damping.
  function sp(t, f, z) {
    if (t <= 0) return 0;
    const w = 2 * Math.PI * f, d = w * Math.sqrt(1 - z * z);
    return 1 - Math.exp(-z * w * t) * (Math.cos(d * t) + z * w / d * Math.sin(d * t));
  }
  const count = n => Math.min(MOST, n);
  const turnAt = k => (SPIN + k * EACH - .55) * B;           // when card k starts to come up, so it lands on the beat
  // Which card is up at t; between two cards, how far the turn is.
  function place(t, n) {
    let p = (n - 1) * Math.pow(1 - cl(t / ((SPIN - .4) * B)), 2);
    for (let k = 1; k < n; k++) p += sp(t - turnAt(k), 1.75, .8);
    return p;
  }

  // ---- the cards: photo, paper and label drawn once each, then kept as textures
  const FONT = '"Patrick Hand", cursive';
  let cards = [], cardsFor = [];                             // cardsFor: the photo and label each one was made from
  const paint = document.createElement('canvas'); paint.width = CW; paint.height = CH;
  let grain = null;
  function paperGrain() {
    const c = document.createElement('canvas'); c.width = c.height = 128;
    const x = c.getContext('2d'), d = x.createImageData(128, 128);
    for (let i = 0, s = 7; i < d.data.length; i += 4) { s = (s * 16807) % 2147483647; d.data[i + 3] = s % 15; }
    x.putImageData(d, 0, 0); return c;
  }
  function paintCard(p, label) {
    const x = paint.getContext('2d'), iw = p.img.naturalWidth, ih = p.img.naturalHeight;
    x.imageSmoothingQuality = 'high';
    x.fillStyle = '#f6f4ee'; x.fillRect(0, 0, CW, CH);
    x.fillStyle = x.createPattern(grain || (grain = paperGrain()), 'repeat'); x.fillRect(0, 0, CW, CH);
    const s = Math.max(PW / iw, PH / ih), sw = PW / s, sh = PH / s;
    x.save(); x.beginPath(); if (x.roundRect) x.roundRect(SIDE, TOP, PW, PH, 6); else x.rect(SIDE, TOP, PW, PH); x.clip();
    x.drawImage(p.img, (iw - sw) / 2, (ih - sh) * .4, sw, sh, SIDE, TOP, PW, PH); x.restore();
    x.strokeStyle = 'rgba(0,0,0,.14)'; x.lineWidth = 2; x.strokeRect(SIDE, TOP, PW, PH);
    x.fillStyle = INK; x.textAlign = 'center'; x.textBaseline = 'middle'; x.font = `40px ${FONT}`;
    x.fillText(label, CW / 2, (TOP + PH + CH) / 2, PW);
  }

  // ---- WebGL, on a canvas of its own that is then drawn onto the page's: turned cards need real perspective
  let gl = null, glCv = null, prog, at = {}, sea = null, seaImg = null;
  const VS = `#version 300 es
    in vec2 q; uniform vec2 size; uniform vec3 pos; uniform mat3 turn; uniform vec2 mid; uniform float eye, grow;
    out vec2 p;
    void main() {
      p = q * (size * .5 + grow);
      vec3 v = turn * vec3(p, 0.) + pos;
      float w = (eye - v.z) / eye;
      vec2 s = (mid + v.xy / w) / vec2(${W / 2}., ${H / 2}.) - 1.;
      gl_Position = vec4(s.x * w, -s.y * w, 0., w);
    }`;
  const FS = `#version 300 es
    precision highp float; in vec2 p; out vec4 c;
    uniform vec2 size; uniform float r, light, soft, gloss; uniform int kind; uniform sampler2D tex; uniform vec3 color;
    void main() {
      vec2 d = abs(p) - size * .5 + r; float e = length(max(d, 0.)) + min(max(d.x, d.y), 0.) - r;
      if (kind == 2) { float a = light * (1. - smoothstep(-soft, soft, e)); c = vec4(0., 0., 0., a); return; }
      float a = clamp(.5 - e / max(fwidth(e), .001), 0., 1.);
      vec3 k = kind == 1 ? color : texture(tex, p / size + .5).rgb;
      k = k * light + gloss * smoothstep(.35, 0., abs(p.x / size.x + p.y / size.y * .4 - .1));
      c = vec4(k * a, a);
    }`;
  function start() {
    if (glCv) return !!gl;
    glCv = document.createElement('canvas'); glCv.width = W; glCv.height = H;
    gl = glCv.getContext('webgl2', { alpha: false, antialias: false, preserveDrawingBuffer: true });
    glCv.addEventListener('webglcontextlost', () => { glCv = gl = sea = null; cards = []; cardsFor = []; });   // made again on the next frame
    if (!gl) return false;
    prog = gl.createProgram();
    for (const [type, src] of [[gl.VERTEX_SHADER, VS], [gl.FRAGMENT_SHADER, FS]]) {
      const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); gl.attachShader(prog, s);
    }
    gl.linkProgram(prog); gl.useProgram(prog);
    at = Object.fromEntries(['size', 'pos', 'turn', 'mid', 'eye', 'grow', 'r', 'light', 'soft', 'gloss', 'kind', 'color'].map(n => [n, gl.getUniformLocation(prog, n)]));
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    const q = gl.getAttribLocation(prog, 'q'); gl.enableVertexAttribArray(q); gl.vertexAttribPointer(q, 2, gl.FLOAT, false, 0, 0);
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.viewport(0, 0, W, H);
    gl.uniform1f(at.eye, EYE); gl.uniform2f(at.mid, CX, CY);
    return true;
  }
  function texture(from) {
    const x = gl.createTexture(), sharp = gl.getExtension('EXT_texture_filter_anisotropic');
    gl.bindTexture(gl.TEXTURE_2D, x);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, from); gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    if (sharp) gl.texParameterf(gl.TEXTURE_2D, sharp.TEXTURE_MAX_ANISOTROPY_EXT, 8);   // cards seen almost edge on stay clear
    return x;
  }
  function drop(k) { if (cards[k] && gl) gl.deleteTexture(cards[k]); cards[k] = null; cardsFor[k] = null; }
  function ready(P, o) {
    for (let k = 0; k < Math.max(P.length, cards.length); k++) {
      const was = cardsFor[k], label = o.labels[k] || '';
      if (was && was[0] === P[k] && was[1] === label) continue;
      drop(k);
      if (P[k]) { paintCard(P[k], label); cards[k] = texture(paint); cardsFor[k] = [P[k], label]; }
    }
    cards.length = cardsFor.length = P.length;
    if (!sea && seaImg) sea = texture(seaImg);
  }
  const free = p => cardsFor.forEach((c, k) => { if (c && c[0] === p) drop(k); });

  // ---- where a card is: d is how many places it stands from the middle (right is still to come, left is done)
  function pose(d, t) {
    const s = Math.sign(d), a = Math.abs(d), e = io(a), out = Math.max(0, a - 1), up = 1 - e;
    const yaw = -s * mix(0, 1.3, e) - s * Math.min(.1, out * .015) + up * .05 * Math.sin(t * 1.1);
    const roll = s * (e * .075 + out * .052) + up * (.028 * Math.sin(t * .8 + 1));
    return { x: s * (e * 118 + out * 68), y: -430 * Math.pow(up, .8) + out * out * 2.6 + 10 * up * Math.sin(t * 1.3),
      z: 150 * up - out * 16, yaw, roll, light: d < 0 ? mix(1, .5, e) : mix(1, .93, e), up };
  }
  function quad(m, kind, light, { grow = 0, soft = 0, back = 0, dx = 0, dy = 0, gloss = 0, k = 1 } = {}) {
    const cy = Math.cos(m.yaw), sy = Math.sin(m.yaw), cr = Math.cos(m.roll), sr = Math.sin(m.roll);
    // the card turns about its own upright, then leans; by columns
    gl.uniformMatrix3fv(at.turn, false, [cr * cy, sr * cy, -sy, -sr, cr, 0, cr * sy, sr * sy, cy]);
    gl.uniform3f(at.pos, m.x + dx - back * cr * sy, m.y + dy - back * sr * sy, m.z - back * cy);
    gl.uniform2f(at.size, CW * k, CH * k); gl.uniform1f(at.r, R); gl.uniform1f(at.grow, grow + 2);
    gl.uniform1i(at.kind, kind); gl.uniform1f(at.light, light); gl.uniform1f(at.soft, soft); gl.uniform1f(at.gloss, gloss);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
  }
  function scene(t, n) {
    const p = place(t, n), list = [];
    gl.clearColor(.45, .56, .66, 1); gl.clear(gl.COLOR_BUFFER_BIT);
    if (sea) {                                               // the sea, a little larger than the frame, drifting closer
      const z = 1.04 + .03 * Math.sin(t * .35);
      gl.bindTexture(gl.TEXTURE_2D, sea);
      gl.uniformMatrix3fv(at.turn, false, [1, 0, 0, 0, 1, 0, 0, 0, 1]); gl.uniform3f(at.pos, W / 2 - CX, H / 2 - CY, 0);
      gl.uniform2f(at.size, W * z, H * z); gl.uniform1f(at.r, 0); gl.uniform1f(at.grow, 0);
      gl.uniform1i(at.kind, 0); gl.uniform1f(at.light, 1); gl.uniform1f(at.gloss, 0); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    }
    for (let k = Math.floor(p) - SIDES; k <= Math.ceil(p) + SIDES; k++) {
      const d = k - place(Math.max(0, t - Math.min(8, Math.abs(k - p)) * .012), n);   // the turn runs outwards, card by card
      if (Math.abs(d) < SIDES) list.push([k, d]);
    }
    list.sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));
    gl.uniform3f(at.color, .80, .79, .76);
    for (const [k, d] of list) {
      const m = pose(d, t), far = cl(SIDES - Math.abs(d));
      if (far <= 0) continue;
      quad(m, 2, mix(.34, .42, m.up), { grow: 60, soft: mix(16, 46, m.up), back: 14, dx: mix(-6, 0, m.up), dy: mix(6, 30, m.up) });
      for (const b of [9, 6, 3]) quad(m, 1, m.light * (b === 9 ? .55 : .95), { back: b });   // the card's thickness
      gl.bindTexture(gl.TEXTURE_2D, cards[((k % n) + n) % n]);
      quad(m, 0, m.light, { gloss: .16 * io(1 - Math.abs(Math.abs(d) - .3) / .3) });     // light runs over it as it turns
    }
    return p;
  }

  // ---- the title and the counter, drawn flat
  function words(p, n, o) {
    ctx.save(); ctx.fillStyle = INK; ctx.textBaseline = 'alphabetic'; ctx.textAlign = 'center';
    ctx.font = `84px ${FONT}`; ctx.fillText(o.title, W / 2, 300, 900);
    ctx.textAlign = 'right'; ctx.font = `500 30px "JetBrains Mono", monospace`;
    const step = 31, y0 = 450, now = cl(p, 0, n - 1);
    for (let k = 0; k < n; k++) {
      const near = cl(1 - Math.abs(k - now));
      ctx.globalAlpha = mix(.6, 1, near); ctx.fillRect(1016 - mix(26, 62, near), y0 + k * step - mix(1.5, 4, near), mix(26, 62, near), mix(3, 8, near));
    }
    ctx.globalAlpha = 1; ctx.fillText(String(Math.round(now) + 1).padStart(2, '0'), 938, y0 + now * step + 10);
    ctx.restore();
  }

  function draw(t, photos, o) {
    const P = photos.slice(0, MOST), n = P.length;
    if (!start()) {
      ctx.fillStyle = INK; ctx.font = '40px sans-serif'; ctx.textAlign = 'center'; ctx.fillText('this browser cannot draw the card fan', W / 2, H / 2); return;
    }
    ready(P, o);
    // A fast turn is drawn a few times within the frame and averaged, as a shutter would.
    const open = 1 / 80, speed = Math.abs(place(t, n) - place(Math.max(0, t - open), n)), many = speed > .012 ? Math.min(10, 3 + Math.ceil(speed * 60)) : 1;
    let p = 0;
    for (let i = 0; i < many; i++) {
      p = scene(Math.max(0, t - open * (1 - (i + 1) / many)), n);
      ctx.globalAlpha = 1 / (i + 1); ctx.drawImage(glCv, 0, 0);
    }
    ctx.globalAlpha = 1;
    words(p, n, o);
  }

  const total = n => (SPIN + count(n) * EACH + LAST) * B;
  // What the made-for-it score plays, as [seconds, kind].
  function sounds(n) {
    const list = [[0, 'dive']]; n = count(n);
    for (let k = 1; k < 8; k++) list.push([k * .42 * B, 'tick']);
    for (let k = 0; k < n; k++) list.push([(SPIN + k * EACH) * B, 'land']);
    return list;
  }
  // The font and the sea have to be here before the first card is drawn.
  let loaded = null;
  const fonts = o => {
    loaded = loaded || new Promise(done => { const i = new Image(); i.onload = () => { seaImg = i; done(); }; i.onerror = done; i.src = '/img/reel/sea.jpg'; });
    const all = [o.title, ...o.labels].join(' ');
    return Promise.all([loaded, document.fonts.load(`40px ${FONT}`, all || 'a')]).catch(() => { /* the fallback font still draws */ })
      .then(() => { cardsFor = cardsFor.map(() => null); });   // labels drawn before the font came are drawn again
  };
  return { beat: B, most: MOST, spin: SPIN, each: EACH, total, sounds, fonts, draw, free };
};
