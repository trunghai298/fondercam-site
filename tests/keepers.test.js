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
