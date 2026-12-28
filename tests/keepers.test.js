// The keepers effect: which photos make which roll, when things happen, and that it draws. Run: node --test tests/keepers.test.js
const { test } = require('node:test'), assert = require('node:assert'), fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');

const eq = (a, b) => assert.deepStrictEqual(JSON.parse(JSON.stringify(a)), b);
const P = (n, w, h) => Array.from({ length: n }, (_, i) => ({ id: i, img: { id: i, naturalWidth: w * 400, naturalHeight: h * 400 } }));

// A canvas context that writes down what it is asked to draw.
function recorder(log) {
  const box = {};
  return new Proxy(box, {
    get: (o, key) => key in o ? o[key]
      : key === 'measureText' ? s => ({ width: s.length * parseFloat(o.font || '10') * .5 })
      : /Gradient$|createPattern/.test(key) ? () => ({ addColorStop() {} })
      : (...a) => { log.push([key, ...a.map(v => v && v.id !== undefined ? 'photo ' + v.id : typeof v === 'object' ? '{}' : v)]); },
    set: (o, key, v) => { o[key] = v; log.push(['set', key, typeof v === 'object' ? '{}' : v]); return true; },
  });
}
function load() {
  const log = [], made = [];
  const canvas = () => { const c = { width: 0, height: 0, getContext: () => recorder([]) }; made.push(c); return c; };
  const window = {};
  class Image { constructor() { this.naturalWidth = this.naturalHeight = 800; } set src(v) { this.url = v; } decode() { return Promise.resolve(); } }
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../reel/keepers.js'), 'utf8'),
    { window, Image, Path2D: class {}, document: { createElement: canvas, fonts: { load: () => Promise.resolve([]) } } });
  return { k: window.makeKeepers(recorder(log)), log, made };
}
const { k } = load(), sizes = p => p.rolls.map(r => r.length);

test('24 photos: six rolls of four', () => {
  const p = k.plan(P(24, 3, 2));
  eq(sizes(p), [4, 4, 4, 4, 4, 4]); eq(p.starts, [3, 6, 9, 12, 15, 18]); eq([p.end, p.beats], [21, 26]);
});
test('the 15 samples', () => {
  const p = k.plan(P(15, 3, 2));
  eq(sizes(p), [3, 3, 3, 2, 2, 2]); eq(p.starts, [3, 6, 9, 12, 14, 16]); eq([p.end, p.beats], [18, 23]);
});
test('small and odd sets', () => {
  eq(sizes(k.plan(P(1, 3, 2))), [1]); eq(sizes(k.plan(P(2, 3, 2))), [2]); eq(sizes(k.plan(P(5, 3, 2))), [3, 2]);
  eq(sizes(k.plan(P(9, 3, 2))), [3, 2, 2, 2]); eq(k.plan(P(1, 3, 2)).beats, 10);
});
test('every photo once, at most 24', () => {
  for (let n = 1; n <= 30; n++) eq(k.plan(P(n, 3, 2)).rolls.flat(), [...Array(Math.min(n, 24)).keys()]);
});
test('upright only when more than half are', () => {
  eq(k.plan(P(6, 3, 4)).shape, 'tall'); eq(k.plan(P(6, 1, 1)).shape, 'wide');
  eq(k.plan([...P(3, 3, 4), ...P(3, 4, 3)]).shape, 'wide');
});
test('a roll in use shows inside the reel', () => {
  const p = P(9, 3, 2);
  for (let r = 0; r < 4; r++) assert(k.rollAt(r, p) > k.plan(p).starts[r] * k.beat && k.rollAt(r, p) < k.total(p));
  eq(k.rollAt(5, p), k.total(p));
});
test('sounds: one tick or land per photo, one ring per roll, in order', () => {
  const s = k.sounds(P(24, 3, 2)), of = kind => s.filter(x => x[1] === kind).length;
  eq([of('ring'), of('land'), of('tick')], [6, 6, 18 + 5]); assert(s.every((x, i) => !i || x[0] >= s[i - 1][0]));
});

// ---- drawing
const said = { names: ['winter', 'spring', 'summer', 'away', 'nights', 'december'], line: 'the keepers, 2026' };
const texts = log => log.filter(c => c[0] === 'fillText').map(c => c[1]);

test('draws every half beat, for any number of photos and both shapes', () => {
  for (const n of [1, 2, 5, 15, 24, 30]) for (const [w, h] of [[3, 2], [3, 4], [1, 9], [9, 1]]) {
    const { k, log } = load(), p = P(n, w, h);
    for (let b = 0; b <= k.plan(p).beats; b += .5) { log.length = 0; k.draw(b * k.beat, p, said); assert(log.length > 20); }
    assert(texts(log).includes('the keepers, 2026'));
    eq(said.names.filter(x => texts(log).includes(x)).length, k.plan(p).rolls.length);
    assert(!log.some(c => c.some(v => Number.isNaN(v))), 'no NaN');
    eq(log.filter(c => c[0] === 'save').length, log.filter(c => c[0] === 'restore').length);
  }
});
test('an empty name or line writes nothing', () => {
  const { k, log } = load(), p = P(24, 3, 2);
  k.draw(k.total(p), p, { names: ['', 'spring', '', '', '', ''], line: '' });
  assert(!texts(log).includes('')); assert(texts(log).includes('spring')); assert(!texts(log).includes('winter'));
});
test('a long name is made small enough for its frame', () => {
  for (const [w, h, wide] of [[3, 2, 478], [3, 4, 320]]) {
    const { k, log } = load(), p = P(24, w, h), long = 'WWWWWWWWWWWWWW';
    k.draw(k.total(p), p, { names: Array(6).fill(long), line: '' });
    let font = 0, seen = 0;
    for (const c of log) { if (c[1] === 'font') font = parseFloat(c[2]); if (c[0] === 'fillText' && c[1] === long) { seen++; assert(long.length * font * .5 <= wide); } }
    eq(seen, 6);
  }
});
test('a frame depends only on its time', () => {
  const p = P(24, 3, 2), a = load(), b = load();
  a.k.draw(8, p, said); a.log.length = 0; a.k.draw(2, p, said);
  p.forEach(q => { delete q.keeper; });
  b.k.draw(2, p, said); eq(a.log, JSON.parse(JSON.stringify(b.log)));
});
test('free empties the copy, and the next frame makes it again', () => {
  const { k, made } = load(), p = P(24, 3, 2);
  k.draw(1, p, said); const before = made.length, sizes = made.filter(c => c.width > 0).length;
  p.forEach(k.free);
  eq(sizes - made.filter(c => c.width > 0).length, 24);
  k.draw(1, p, said); eq(made.length - before, 24);
});
test('a photo that is taken out gives its copy back', () => {
  const { k } = load(), p = P(6, 3, 2);
  k.draw(1, p, said); const gone = p[5].keeper; k.draw(1, p.slice(0, 5), said); eq(gone.width, 0);
});
test('fonts never rejects', async () => { await load().k.fonts(said); });
test('the letters have left the view before they stop being drawn', () => {
  for (const [n, w, h] of [[1, 3, 2], [5, 3, 2], [15, 3, 2], [5, 3, 4], [24, 3, 4]]) {
    const { k, log } = load(), p = P(n, w, h), { end } = k.plan(p);
    for (const b of [2.99, end - .09]) {                      // just before and just after the view is in close
      log.length = 0; k.draw(b * k.beat, p, said);
      const at = log.filter((c, i) => c[0] === 'translate' && log[i + 1][0] === 'scale' && log[i + 2][0] === 'rotate').map(c => c[2]);
      eq(at.length, 15); assert(Math.max(...at) < -190, `${n} photos ${w}:${h} at beat ${b}: ${Math.max(...at)}`);
    }
  }
});
test('a name is written out in full at the moment its field shows', () => {
  for (const n of [1, 2, 3, 24]) { const p = P(n, 3, 2); assert(k.rollAt(0, p) >= (k.plan(p).starts[0] + .7) * k.beat); }
});
