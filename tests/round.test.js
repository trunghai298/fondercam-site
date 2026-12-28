// The round room effect: what is on the band and when, and that it draws. Run: node --test tests/round.test.js
const { test } = require('node:test'), assert = require('node:assert'), fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');

const P = (n, w, h) => Array.from({ length: n }, () => ({ img: { naturalWidth: w * 400, naturalHeight: h * 400 } }));
const mixed = n => P(n, 3, 4).map((p, i) => i % 3 ? p : P(1, 3, 2)[0]);
const sets = [1, 2, 5, 7, 17, 30].flatMap(n => [P(n, 3, 4), P(n, 3, 2), P(n, 1, 9), P(n, 9, 1), mixed(n)]);
const look = { curve: 1, cut: .5, colour: 1 };

function load() {
  const log = [], made = [];
  const recorder = () => new Proxy({}, { get: (o, key) => key in o ? o[key] : (...a) => { log.push([key, ...a]); }, set: (o, key, v) => { o[key] = v; log.push(['set', key, v]); return true; } });
  const canvas = () => { const c = { width: 0, height: 0 }, x = recorder(); c.getContext = () => x; made.push(c); return c; };
  const window = {};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../reel/round.js'), 'utf8'), { window, document: { createElement: canvas } });
  return { r: window.makeRound(recorder()), log, made };
}
const { r } = load();
const area = (cells, b) => {                                  // how much of the band is covered at beat b, sampled
  const on = cells.filter(c => c.at <= b && b < c.to); let hit = 0;
  for (let x = .05; x < 5; x += .1) for (const y of [.25, .75]) if (on.some(c => x > c.x && x < c.x + c.w && y > c.y && y < c.y + c.h)) hit++;
  return hit / 100;
};

test('36 beats of the featured track', () => assert(Math.abs(r.total() - 36 * 60 / 126.7) < 1e-9));
test('an upright photo never fills the band', () => {
  for (const cut of [.5, 1]) for (const p of sets) for (const c of r.plan(p, cut)) if (p[c.i].img.naturalWidth <= p[c.i].img.naturalHeight) assert(c.w <= 5 / 3 + 1e-9);
});
test('the band is full in the cuts, the slit and the wall, and black between the parts', () => {
  for (const cut of [.5, 1]) for (const p of sets) {
    const cells = r.plan(p, cut);
    for (const b of [4, 5.9, 6, 7.2, 8.4, 12, 14.6, 21, 22, 24.7, 26.4, 27.5]) assert.equal(area(cells, b), 1, `${p.length} photos at ${b}`);
    for (const b of [8.6, 11.97, 26.7]) assert.equal(area(cells, b), 0);
  }
});
test('every photo is seen, at most 24, and the last is kept for the end', () => {
  for (const p of [P(17, 3, 4), P(24, 3, 2), mixed(24), P(30, 3, 4)]) {
    const cells = r.plan(p, .5), n = Math.min(24, p.length);
    assert.equal(new Set(cells.map(c => c.i)).size, n); assert.equal(cells.filter(c => c.i === n - 1).length, 1); assert.equal(cells[cells.length - 1].i, n - 1);
  }
});
test('no photo is twice on the band at once when there are enough', () => {
  const cells = r.plan(P(17, 3, 4), .5);
  for (let b = 0; b < 28; b += .25) {
    const top = []; cells.filter(c => c.at <= b && b < c.to).reverse().forEach(c => { if (!top.some(q => q.x === c.x && q.y === c.y)) top.push(c); });
    assert.equal(new Set(top.map(c => c.i)).size, top.length, `beat ${b}`);
  }
});
test('the second run of cuts does not repeat the first', () => {
  const cells = r.plan(P(17, 3, 4), .5), trios = (from, to) => [...new Set(cells.map(c => c.at))].filter(b => b >= from && b < to).map(b => cells.filter(c => c.at === b).map(c => c.i).sort().join());
  const first = trios(6, 8.5); assert(!trios(22, 26.5).some(x => first.includes(x)));
});
test('sounds are inside the reel and in order', () => {
  for (const p of sets) { const s = r.sounds(p, look); assert(s.every((x, i) => x[0] >= 0 && x[0] < r.total() && (!i || x[0] >= s[i - 1][0]))); }
});
test('draws every quarter beat, for any photos and settings', () => {
  for (const p of sets) for (const o of [look, { curve: 0, cut: 1, colour: 0 }, { curve: 1.5, cut: .5, colour: 1 }]) {
    const { r, log } = load();
    for (let b = 0; b <= 36; b += .25) r.draw(b * r.beat, p, o);
    assert(!log.some(c => c.some(v => Number.isNaN(v))), 'no NaN');
    assert.equal(log.filter(c => c[0] === 'save').length, log.filter(c => c[0] === 'restore').length);
    p.forEach(q => { delete q.round; });
  }
});
test('the band has the measured outline', () => {
  const { r, log } = load(); r.draw(1, P(5, 3, 4), look);
  const h = log.filter(c => c[0] === 'drawImage' && c[8] === 2).map(c => c[9]);
  assert.equal(h.length, 540); assert(Math.abs(h[270] - 380) < 1); assert(Math.abs(h[0] - 562) < 6); assert(Math.abs(h[135] - 413) < 6);
});
test('free empties the copy, and a photo taken out gives its copy back', () => {
  const { r } = load(), p = P(6, 3, 2); r.draw(1, p, look);
  const a = p[0].round, z = p[5].round; r.free(p[0]); assert.equal(a.width, 0);
  r.draw(1, p.slice(0, 5), look); assert.equal(z.width, 0); assert(p[0].round.width > 0);
});
