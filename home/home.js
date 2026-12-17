(() => {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const Home = { motion: false, chapters: {} };
  window.FonderHome = Home;

  const noop = () => {};
  Home.chapters = { load: noop, why: noop, shoot: noop, develop: noop, roll: noop, prints: noop, diary: noop, ticket: noop };
  // Replaced with real players once the sound toggle wires up (only when motion is on); until
  // then, and always when sound is off, these are safe no-ops.
  Home.playAdvance = noop;
  Home.playShutter = noop;

  function start() {
    const { gsap, ScrollTrigger } = window;
    const root = document.documentElement;
    // The head's script set `motion` and `pins` before first paint (see home.css). With no motion
    // they come off: end states stay, and the page reads as a static page.
    if (reduce || !gsap || !ScrollTrigger) { root.classList.remove('motion', 'pins'); return; }
    gsap.registerPlugin(ScrollTrigger);
    // The `motion` class goes on *before* the builders run, not after: several chapters use
    // gsap.to()/gsap.from() tweens whose start or end value is the element's live CSS at
    // ScrollTrigger-creation time (e.g. the #ch2 phone's frame and state-layer opacities, which
    // only differ between the motion and no-motion CSS). Adding the class after building would make
    // those tweens capture the no-motion values and animate nowhere. Each builder still runs in
    // its own try/catch, and if any of them throws, everything is rolled back — the class comes
    // off and every ScrollTrigger already created is killed — so a broken chapter never leaves
    // the page half-wired; it falls back to its plain no-motion end state instead.
    root.classList.add('motion');
    root.classList.remove('pins');   // the pins' own spacers take over the reserved lengths now
    let ok = true;
    for (const build of Object.values(Home.chapters)) {
      try {
        build(gsap);
      } catch (e) {
        ok = false;
      }
    }
    if (!ok) {
      document.documentElement.classList.remove('motion');
      ScrollTrigger.getAll().forEach((st) => st.kill());
      return;
    }
    Home.motion = true;
    let t = 0;
    addEventListener('resize', () => { clearTimeout(t); t = setTimeout(() => ScrollTrigger.refresh(), 200); });
  }

  // Chapter builders are assigned below this line by later tasks, before start() runs.
  // (Tasks 6–8 replace the no-ops.)

  Home.langBar = ({ path, navigatorLanguages, storage }) => {
    if (path.startsWith('/vi')) return 'hide';
    if (!(navigatorLanguages || []).some((l) => l.toLowerCase().startsWith('vi'))) return 'hide';
    let dismissed = null;
    try { dismissed = storage.getItem('fonder-lang-bar'); } catch (e) { /* storage blocked: still offer, never break */ }
    return dismissed ? 'hide' : 'show';
  };

  document.addEventListener('DOMContentLoaded', () => {
    const bar = document.querySelector('.lang-bar');
    if (!bar) return;
    let storage = null;
    try { storage = window.localStorage; } catch (e) { storage = { getItem: () => null, setItem() {} }; }
    if (Home.langBar({ path: location.pathname, navigatorLanguages: navigator.languages, storage }) !== 'show') return;
    bar.hidden = false;
    const remember = () => { try { storage.setItem('fonder-lang-bar', 'dismissed'); } catch (e) {} };
    bar.querySelector('.lang-bar-no').addEventListener('click', () => { remember(); bar.hidden = true; });
    bar.querySelector('.lang-bar-yes').addEventListener('click', remember);
  });

  // With the 3D hero (html.hero3d, set in the head; home/hero3d.js), the pin is longer and drives
  // the scene through Home.hero3d.scroll(); the canister and leader tweens are its job. If the 3D
  // cannot run, heroFallback() puts the poster and the leader in their end states and the pin stays.
  Home.heroT = 0;
  Home.heroFallback = () => {
    const root = document.documentElement;
    root.classList.remove('hero3d', 'hero3d-on');
    if (window.gsap) window.gsap.set('#ch0 .canister', { x: 0, rotation: 0 });
    if (window.gsap) window.gsap.set('#ch0 .leader', { scaleX: 1 });
    const board = document.querySelector('#ch0 .board');
    if (board) board.style.opacity = '';
    // The pin's reserved space shrinks with the class; let the triggers below re-measure.
    if (window.ScrollTrigger) window.ScrollTrigger.refresh();
  };

  // The hero pins just under the sticky nav (and the notch), not under it at the very top, so the kicker stays in view.
  const navBottom = () => {
    const nav = document.querySelector('.site-nav');
    return nav ? (parseFloat(getComputedStyle(nav).top) || 0) + nav.offsetHeight : 0;
  };
  const underNav = () => `top ${navBottom()}px`;

  Home.chapters.load = (gsap) => {
    if (document.documentElement.classList.contains('hero3d')) {
      // The scene follows the timeline's own progress, read again after every refresh: a refresh (the
      // App Store bar, late layout) re-renders the timeline, and a tweened value can be left at 0.
      const push = (t) => { Home.heroT = t; if (Home.hero3d) Home.hero3d.scroll(t); };
      // The first 22% pulls the canister out of the board; then strip, print and develop as before.
      const tl = gsap.timeline({
        onUpdate: () => push(tl.progress()),
        scrollTrigger: { trigger: '#ch0', start: underNav, invalidateOnRefresh: true, end: '+=180%', scrub: 0.6, pin: '#ch0 .pin',
          onRefresh: () => requestAnimationFrame(() => push(tl.progress())) },
      });
      tl.to({}, { duration: 1 }, 0)                      // the timeline is 1 long: its progress is the scene's
        .to('#ch0 .hint', { opacity: 0, duration: 0.15 }, 0)
        .to('#ch0 h1, #ch0 .lead', { y: -40, opacity: 0.2, duration: 0.23 }, 0.53);
      return;
    }
    // Without the 3D the board is a still picture: nothing to pin or play.
  };

  Home.chapters.why = (gsap) => {
    // Why Fonder, pinned. Units 0–7: the phone loop goes round three times, each word lighting in
    // turn and each lap faster, while the camera roll's file counter races up. 7–8: the loop stops
    // on its first word (shoot), the rest dim, and the counter turns into a film counter, frame 1
    // of 36. 7.6–9: Fonder's line comes up. The words' colours are read from the page's CSS.
    const words = gsap.utils.toArray('#ch0b .wc');
    const arrows = gsap.utils.toArray('#ch0b .wa');
    const count = document.querySelector('#ch0b .why-count');
    if (!words.length || !count) return;
    const css = getComputedStyle(words[0]);
    const dim = css.color;
    const lit = getComputedStyle(document.querySelector('#ch0b')).getPropertyValue('--accent').trim() || '#e1ad66';
    const tl = gsap.timeline({
      defaults: { ease: 'none' },
      scrollTrigger: { trigger: '#ch0b', start: 'top top', end: '+=140%', scrub: 0.5, pin: '#ch0b .pin' },
    });
    const laps = 3, steps = laps * words.length;
    let t = 0;
    for (let k = 0; k < steps; k++) {
      const d = 0.62 - (0.46 * k) / (steps - 1);   // each step shorter: the loop speeds up
      const w = words[k % words.length];
      tl.to(w, { color: lit, duration: d * 0.35 }, t).to(w, { color: dim, duration: d * 0.65 }, t + d * 0.35);
      t += d;
    }
    const shots = { n: 1 };
    const pad = (n) => String(Math.round(n)).padStart(4, '0');
    tl.fromTo(shots, { n: 1 }, { n: 248, duration: t, ease: 'power2.in',
      onUpdate: () => { count.textContent = 'IMG_' + pad(shots.n); count.classList.remove('film'); } }, 0)
      .set(count, { textContent: '01 / 36', className: 'why-count film' }, t + 0.2)
      .to(words[0], { color: lit, duration: 0.4 }, t + 0.1)
      .to(words.slice(1).concat(arrows), { opacity: 0.22, duration: 0.6 }, t + 0.1)
      .fromTo('#ch0b .why-line', { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 1, ease: 'power2.out' }, t + 0.6)
      .to({}, { duration: 0.6 }, t + 1.6);
  };

  Home.chapters.shoot = (gsap) => {
    // Fonder's camera in Still mode. Timeline units: the recipe strip comes up (1) and steps
    // through three recipes (2, 3, 4) to Still Air 100; the controls panel opens (5.3) on White
    // balance, which goes from the recipe's Daylight to 3200K (7) and 7000K (8); the Grain page
    // takes grain from 30 to 75 (9.2); the panel closes and the shutter fires (11), the frame
    // dropping into the recents tile. Only opacity and transforms are tweened; the readouts are
    // text, written from onUpdate. The recipes and their white balance are the app's catalogue.
    const q = (sel) => document.querySelector(`#ch1 ${sel}`);
    const all = (sel) => gsap.utils.toArray(`#ch1 ${sel}`);
    const cam = q('.cam');
    const L = { daylight: cam.dataset.daylight, preset: cam.dataset.preset, fixed: cam.dataset.fixed };
    const RECIPES = [
      { name: 'Summer Chrome', film: 'Daylight Cine', wb: 'AWB −200K', at: 0 },
      { name: 'Ha Noi Chrome', film: 'Harbour Cool', wb: 'AWB −100K', at: 2 },
      { name: 'Amber 400', film: 'Amber Neg', wb: 'AWB −300K', at: 3 },
      { name: 'Still Air 100', film: 'Memoir Chrome', wb: L.daylight, at: 4 },
    ];
    const WB = [   // Still Air's own Daylight preset, then the K choice at two kelvins
      { at: 0, hud: null, big: L.daylight, cap: L.preset, kel: '' },
      { at: 7, hud: '3200K', big: '3200K', cap: L.fixed, kel: '3200K' },
      { at: 8, hud: '7000K', big: '7000K', cap: L.fixed, kel: '7000K' },
    ];
    const GRAIN_AT = 9.2, GRAIN_LEN = 0.6;
    const TRACK_STEP = 100 / 6;                 // the strip is six 82-pt columns
    const trackX = (i) => 32.52 - i * TRACK_STEP;   // tile i centred in the sheet
    const STRIP_INDEX = [0, 1, 2, 4];           // where each recipe sits on the strip
    const els = {
      name: q('.cam-name'), film: q('.cam-film'), wb: q('.cam-wb'), sheetName: q('.sheet-name'),
      big: q('.wb-big'), cap: q('.wb-cap'), kel: q('.kel-v'), grain: q('.gr-v'),
    };
    const setText = (el, s) => { if (el.textContent !== s) el.textContent = s; };
    const last = (list, t) => list.reduce((cur, s) => (t >= s.at ? s : cur), list[0]);
    let tl = null;
    const update = () => {
      if (!tl) return;
      const t = tl.time();
      const r = last(RECIPES, t), w = last(WB, t);
      setText(els.name, r.name); setText(els.sheetName, r.name); setText(els.film, r.film);
      setText(els.wb, w.hud || r.wb);
      setText(els.big, w.big); setText(els.cap, w.cap); setText(els.kel, w.kel);
      const g = Math.min(Math.max((t - GRAIN_AT) / GRAIN_LEN, 0), 1);
      setText(els.grain, String(Math.round(30 + 45 * g)));
    };
    // Where the scrub crosses a step, the tick of a control changing (and the shutter at 11).
    const ticks = [2, 3, 4, 7, 8];
    let lastTime = 0;
    const sounds = () => {
      const now = tl.time();
      const crossed = (at) => (lastTime < at && now >= at) || (lastTime > at && now <= at);
      ticks.forEach((at) => { if (crossed(at)) Home.playAdvance(); });
      if (crossed(11)) Home.playShutter();
      lastTime = now;
    };
    gsap.set(q('.cam-sheet'), { yPercent: 105 });
    gsap.set(q('.cam-panel'), { yPercent: 110 });
    gsap.set(q('.sheet-track'), { xPercent: trackX(0) });
    gsap.set(q('.kel-pos'), { xPercent: 40 });   // Daylight's 5500 K on the 2500–10000 K bar
    gsap.set(q('.gr-pos'), { xPercent: 30 });
    tl = gsap.timeline({
      scrollTrigger: { trigger: '#ch1 .phone', start: 'center center', end: '+=260%', scrub: 0.6, pin: '#ch1 .pin' },
      onUpdate: () => { update(); sounds(); },
    });
    const vf = all('.cam-vf img.vf');
    const vfIn = (n, at, d = 0.35) => tl.to(vf.filter((img) => img.classList.contains(`vf-${n}`)), { opacity: 1, duration: d }, at);
    // The recipe strip.
    tl.to(q('.cam-controls'), { opacity: 0, duration: 0.3 }, 1)
      .to(q('.cam-sheet'), { yPercent: 0, duration: 0.4, ease: 'power2.out' }, 1);
    const tiles = all('.sw');
    RECIPES.slice(1).forEach((r, k) => {
      const i = k + 1, at = r.at;
      const from = tiles[STRIP_INDEX[i - 1]], to = tiles[STRIP_INDEX[i]];
      vfIn(i + 1, at);
      tl.to(q('.sheet-track'), { xPercent: trackX(STRIP_INDEX[i]), duration: 0.35, ease: 'power2.inOut' }, at)
        .to(from.querySelectorAll('.sw-ring, .sw-on'), { opacity: 0, duration: 0.2 }, at)
        .to(from.querySelector('.sw-dim'), { opacity: 1, duration: 0.2 }, at)
        .to(to.querySelectorAll('.sw-ring, .sw-on'), { opacity: 1, duration: 0.2 }, at + 0.15)
        .to(to.querySelector('.sw-dim'), { opacity: 0, duration: 0.2 }, at + 0.15)
        .to(q(`.can-${i}`), { opacity: 0, duration: 0.3 }, at)
        .to(q(`.can-${i + 1}`), { opacity: 1, duration: 0.3 }, at);
    });
    tl.to(q('.cam-sheet'), { yPercent: 105, duration: 0.4, ease: 'power2.in' }, 4.8);
    // The controls panel: the grid, then White balance.
    // The panel is sized for White balance; the shorter pages sit lower, their empty foot off
    // the bottom of the screen (the app's panel is sized to its page).
    tl.to(q('.cam-panel'), { yPercent: 24.7, duration: 0.4, ease: 'power2.out' }, 5.3)
      .to(q('.cam-panel'), { yPercent: 0, duration: 0.3, ease: 'power2.inOut' }, 6)
      .to(q('.pg-grid'), { opacity: 0, duration: 0.25 }, 6)
      .to(q('.pg-wb'), { opacity: 1, duration: 0.25 }, 6.1);
    vfIn(5, 7);
    tl.to(q('.wb-sun').querySelectorAll('.on, .dot-on'), { opacity: 0, duration: 0.2 }, 7)
      .to(q('.wb-k').querySelectorAll('.on, .dot-on'), { opacity: 1, duration: 0.2 }, 7)
      .to(q('.kel-pos'), { xPercent: (3200 - 2500) / 75, duration: 0.35, ease: 'power2.inOut' }, 7)
      .to(q('.kel-pos'), { xPercent: (7000 - 2500) / 75, duration: 0.45, ease: 'power2.inOut' }, 8);
    vfIn(6, 8, 0.45);
    // Grain.
    tl.to(q('.pg-wb'), { opacity: 0, duration: 0.25 }, 8.8)
      .to(q('.pg-grain'), { opacity: 1, duration: 0.25 }, 8.9)
      .to(q('.cam-panel'), { yPercent: 46, duration: 0.3, ease: 'power2.inOut' }, 8.8)
      .to(q('.gr-fill'), { scaleX: 0.75, duration: GRAIN_LEN, ease: 'none' }, GRAIN_AT)
      .to(q('.gr-pos'), { xPercent: 75, duration: GRAIN_LEN, ease: 'none' }, GRAIN_AT);
    vfIn(7, GRAIN_AT, GRAIN_LEN);
    // Close, and take the picture.
    tl.to(q('.cam-panel'), { yPercent: 110, duration: 0.4, ease: 'power2.in' }, 10.2)
      .to(q('.cam-controls'), { opacity: 1, duration: 0.3 }, 10.45)
      .to(q('.vf-flash'), { opacity: 0.85, duration: 0.05 }, 11)
      .to(q('.vf-flash'), { opacity: 0, duration: 0.3 }, 11.05)
      .to(q('.vf-snap'), { opacity: 1, duration: 0.05 }, 11)
      .to(q('.vf-snap'), { opacity: 0, duration: 0.4 }, 11.4)
      .to(q('.cam-shutter'), { scale: 0.92, duration: 0.08 }, 11)
      .to(q('.cam-shutter'), { scale: 1, duration: 0.15 }, 11.1)
      .to(q('.cam-shot'), { opacity: 1, duration: 0.02 }, 11.1)
      .to(q('.cam-shot'), { xPercent: -38.9, yPercent: 73, scale: 0.127, duration: 0.6, ease: 'power2.in' }, 11.15)
      .to(q('.cam-recent .rc-new'), { opacity: 1, duration: 0.15 }, 11.7)
      .to(q('.cam-shot'), { opacity: 0, duration: 0.15 }, 11.75)
      .to({}, { duration: 1.2 }, 11.9);
    update();
  };

  Home.chapters.develop = (gsap) => {
    const wide = matchMedia('(min-width:900px)').matches;
    // Fonder's Developing screen on the phone. Timeline units: 0–10 develops the roll (the
    // percentage, the stage bar and the frames, one by one), 10–10.6 swaps to the Developed
    // screen, and the rest holds it. Only opacity and transforms are tweened; the counters are
    // text, written from onUpdate.
    const q = (sel) => document.querySelector(`#ch2 ${sel}`);
    const app = q('.app');
    const total = Number(app.dataset.total);
    const pct = q('.app-pct');
    const frameLine = q('.app-frameline');
    const footLine = q('.f-dev');
    const pad = (n) => String(n).padStart(2, '0');
    const fillTpl = (el, n) => { el.textContent = el.dataset.tpl.replace('{n}', pad(n)).replace('{total}', total); };
    const DEV = 10;
    let shown = -1;
    let tl = null;
    const update = () => {
      if (!tl) return;   // ScrollTrigger can render the timeline while it is still being created.
      const p = Math.min(Math.max(tl.time() / DEV, 0), 1);
      const pc = Math.round(p * 100);
      if (pc === shown) return;
      shown = pc;
      pct.textContent = pc;
      const n = Math.min(total, Math.floor(p * total) + 1);
      fillTpl(frameLine, n);
      fillTpl(footLine, n);
    };
    tl = gsap.timeline({
      // Wide screens pin the whole section just under the nav (home.css sizes it to fit there); narrow
      // ones pin with the phone's top under the nav, the comparison below it (sized to fit on most phones).
      scrollTrigger: { trigger: wide ? '#ch2 .pin' : '#ch2 .phone', start: wide ? underNav : () => `top ${navBottom() + 12}px`,
        invalidateOnRefresh: true, end: '+=120%', scrub: 0.6, pin: '#ch2 .pin' },
      onUpdate: update,
    });
    tl.to('#ch2 .app-bar-fill', { scaleX: 1, duration: DEV, ease: 'none' }, 0);
    // Stage tabs: the amber layer crossfades from DEVELOP to FIX to SCAN.
    tl.to('#ch2 .t-develop', { opacity: 0, duration: 0.2 }, DEV * 0.5)
      .to('#ch2 .t-fix', { opacity: 1, duration: 0.2 }, DEV * 0.5)
      .to('#ch2 .t-fix', { opacity: 0, duration: 0.2 }, DEV * 0.8)
      .to('#ch2 .t-scan', { opacity: 1, duration: 0.2 }, DEV * 0.8);
    // Each frame: dark numbered slot -> faint latent image -> full, then its number turns amber.
    const step = DEV / total;
    gsap.utils.toArray('#ch2 .app-frame').forEach((frame, i) => {
      const at = i * step;
      const img = frame.querySelector('img');
      tl.to(img, { opacity: 0.3, duration: step * 0.3, ease: 'none' }, at)
        .to(img, { opacity: 1, duration: step * 0.55, ease: 'power1.in' }, at + step * 0.35)
        .to(frame.querySelector('.fn-on'), { opacity: 1, duration: step * 0.1 }, at + step * 0.9)
        .to(frame.querySelector('.fn-dim'), { opacity: 0, duration: step * 0.1 }, at + step * 0.9);
    });
    // Developed: status, count, meta, note and footer swap; the stage tabs go.
    tl.to('#ch2 :is(.st-dev,.c-dev,.m-dev,.n-dev,.f-dev,.app-tabs)', { opacity: 0, duration: 0.3 }, DEV + 0.1)
      .to('#ch2 :is(.st-done,.c-done,.m-done,.n-done,.f-done)', { opacity: 1, duration: 0.3 }, DEV + 0.3)
      .to({}, { duration: 1.4 }, DEV + 0.6);
    update();
  };

  Home.chapters.roll = (gsap) => {
    // Film Roll, pinned: the app's loading and developing (Roll/RollLoading, Roll/DarkroomScene).
    // Timeline units: 0–1.5 the canister drops into the camera back's chamber, turning to face out;
    // 1.5–2.4 its leader is drawn across the gate; 2.4–3.2 the door swings shut; 3.2–6.2 the counter
    // runs to 36 as the app's does beside the canister (amber for the last three frames, a small
    // swell on each, LAST FRAME on 35); 6.2–6.9 the safelight comes on and the camera gives way to
    // the steel tank; 6.5–8.1 the canister stands beside it, is carried over the opening and lowered
    // in behind the front wall; 8.0–8.4 the lid goes on; 8.5–9.5 two inversions, lifted, turned over
    // about the tank's middle and back (DarkroomTimeline.tank(inversion:)); 9.6 Develop lights.
    // The flat canister is what moves; roll3d.js lays the 3D one over it and turns it by Home.roll.spin.
    // Without motion the section shows the roll loaded, 36 of 36, Develop lit.
    const stage = document.querySelector('#ch2b .roll-stage');
    const count = document.querySelector('#ch2b .roll-count');
    const num = count.querySelector('.roll-num');
    const develop = document.querySelector('#ch2b .roll-develop');
    const can = stage.querySelector('.roll-canister');
    const leader = stage.querySelector('.roll-leader');
    const door = stage.querySelector('.roll-door');
    const camera = stage.querySelectorAll('.roll-back, .roll-door, .roll-leader');
    const tanks = stage.querySelectorAll('.roll-tank');
    const front = stage.querySelector('.roll-tank-front');
    const lid = stage.querySelector('.roll-tank-lid');
    const glow = stage.querySelector('.roll-glow');
    const roll = Home.roll = { spin: -Math.PI * 2 };
    const EXPOSURES = 36;
    const STEPS = [1, 12, 24, 33, 34, 35, 36];
    const COUNT_AT = 3.2, COUNT_FOR = 3, DEVELOP_AT = 9.6;
    let tl = null;
    let shown = '';
    const update = () => {
      if (!tl) return;
      const t = tl.time();
      const v = t < COUNT_AT ? 0
        : STEPS[Math.min(STEPS.length - 1, Math.floor((t - COUNT_AT) / (COUNT_FOR / STEPS.length)))];
      const remaining = EXPOSURES - v;
      const amber = v > 0 && remaining <= 3;
      const s = String(v).padStart(2, '0');
      if (s !== shown) {
        const first = shown === '';
        shown = s;
        num.textContent = s;
        if (amber && !first && num.animate) num.animate([{ scale: 1 }, { scale: 1.14 }, { scale: 1 }], { duration: 440, easing: 'ease-out' });
      }
      num.classList.toggle('is-amber', amber);
      count.classList.toggle('is-last', remaining === 1);
      develop.classList.toggle('is-on', t >= DEVELOP_AT);
    };
    tl = gsap.timeline({
      defaults: { ease: 'none' },
      scrollTrigger: { trigger: '#ch2b', start: 'top top', end: '+=240%', scrub: 0.6, pin: '#ch2b .pin' },
      onUpdate: update,
    });
    // Positions in % of the stage (725 x 600): the chamber, beside the tank, over its opening, inside.
    const AT = {
      above: { left: '.83%', top: '-24%', width: '29.17%' },
      chamber: { left: '.83%', top: '38.04%', width: '29.17%' },
      beside: { left: '7%', top: '35.86%', width: '31.8%' },
      over: { left: '37.8%', top: '13.5%', width: '24.4%' },
      inside: { left: '37.8%', top: '47%', width: '24.4%' },
    };
    tl.set(can, { ...AT.above, opacity: 0 }, 0)
      .set(leader, { width: '0%' }, 0)
      .set(door, { opacity: 1, rotationY: -112, transformPerspective: 1400 }, 0)
      .set(tanks, { opacity: 0, y: 30, rotation: 0 }, 0)
      .set(roll, { spin: -Math.PI * 2 }, 0)
      // Load: the canister drops into the chamber, turning to face out.
      .to(can, { opacity: 1, duration: 0.4 }, 0)
      .to(can, { ...AT.chamber, duration: 1.5, ease: 'power2.out' }, 0)
      .to(roll, { spin: 0, duration: 1.5, ease: 'power2.out' }, 0)
      .to(leader, { width: '57.5%', duration: 0.9, ease: 'power1.inOut' }, 1.5)
      .to(door, { rotationY: 0, duration: 0.8, ease: 'power2.in' }, 2.4)
      .set(can, { opacity: 0 }, 3.2)
      // The darkroom: the camera goes, the tank comes up under the safelight.
      .to(camera, { opacity: 0, xPercent: -6, duration: 0.7, ease: 'power1.in' }, 6.2)
      .to(glow, { opacity: 1, duration: 0.7 }, 6.2)
      .to([tanks[0], lid], { opacity: (i) => (i ? 0 : 1), y: 0, duration: 0.6, ease: 'power2.out' }, 6.3)
      .set(front, { opacity: 0, y: 0 }, 6.3)
      .set(roll, { spin: -Math.PI }, 6.5)
      .set(can, { ...AT.beside }, 6.5)
      .to(can, { opacity: 1, duration: 0.3 }, 6.5)
      .to(can, { ...AT.over, duration: 0.8, ease: 'power1.inOut' }, 6.8)
      .to(roll, { spin: 0, duration: 0.8, ease: 'power1.inOut' }, 6.8)
      .set(front, { opacity: 1 }, 7.6)
      .to(can, { ...AT.inside, duration: 0.5, ease: 'power1.in' }, 7.6)
      .set(can, { opacity: 0 }, 8.1)
      .fromTo(lid, { opacity: 0, yPercent: -25 }, { opacity: 1, yPercent: 0, duration: 0.4, ease: 'power2.in', immediateRender: false }, 8.0);
    // Two inversions: lifted, turned over about the tank's middle and back, set down.
    for (const at of [8.5, 9.0]) {
      tl.to(tanks, { y: -10, duration: 0.05 }, at)
        .to(tanks, { rotation: 180, duration: 0.2, ease: 'sine.inOut' }, at + 0.05)
        .to(tanks, { rotation: 0, duration: 0.2, ease: 'sine.inOut' }, at + 0.25)
        .to(tanks, { y: 0, duration: 0.05 }, at + 0.45);
    }
    tl.to({}, { duration: 0.4 }, DEVELOP_AT);
    update();
  };

  Home.chapters.prints = (gsap) => {
    // Prints, pinned. Timeline units: 0–1 the two strips are hung up under the safelight; 1.2–4.8
    // their frames come up one by one, negative to positive; 5.2–6.2 the lights come on (the dark
    // room fades, the copy turns back to paper ink, the red goes off the strips); 6.4–8.9 each frame
    // lifts off its strip, turning upright, and lands as its print in the fan; 7.4–8.9 each strip is
    // taken down once its frames are off. A print flies from where its frame hangs: both are measured by layout
    // offsets inside the stage (transforms ignored), again on every refresh.
    const sec = document.querySelector('#ch3');
    const stage = sec.querySelector('.prints-stage');
    const strips = gsap.utils.toArray('#ch3 .strip');
    const frames = gsap.utils.toArray('#ch3 .sframe');
    const cards = gsap.utils.toArray('#ch3 .print-card');
    const negs = frames.map((f) => f.querySelector('.sneg'));
    const byIndex = (i) => frames.find((f) => Number(f.dataset.i) === i);
    const pos = (el) => {
      let x = 0, y = 0;
      for (let e = el; e && e !== stage; e = e.offsetParent) { x += e.offsetLeft; y += e.offsetTop; }
      return { x, y, w: el.offsetWidth, h: el.offsetHeight };
    };
    // Where card i starts: centred on its frame, scaled so its picture's long side matches the frame's,
    // and turned a quarter as the frame lies along the strip.
    const from = (i) => {
      const f = pos(byIndex(i)), c = pos(cards[i]);
      const s = f.h / Math.max(1, c.w - 16);
      return { x: f.x + f.w / 2 - (c.x + c.w / 2), y: f.y + f.h / 2 - (c.y + c.h / 2), scale: s };
    };
    const tilt = (i) => (i - 2.5) * 1.6;
    const tl = gsap.timeline({
      defaults: { ease: 'none' },
      scrollTrigger: { trigger: '#ch3', start: 'top top', end: '+=200%', scrub: 0.6, pin: '#ch3 .pin', invalidateOnRefresh: true },
    });
    tl.fromTo(sec, { '--ink': '#f3efe8', '--muted': '#cdbfb0' }, { '--ink': '#f3efe8', '--muted': '#cdbfb0', duration: 0.01 }, 0)
      .fromTo(strips, { yPercent: -18, opacity: 0 }, { yPercent: 0, opacity: 1, duration: 1, stagger: 0.15, ease: 'power2.out' }, 0)
      .set(cards, { opacity: 0 }, 0)
      .set(negs, { opacity: 1 }, 0);
    // The frames come up, Dusk's roll first, then Toffee Neg's.
    frames.forEach((f, k) => tl.to(f.querySelector('.sneg'), { opacity: 0, duration: 0.55, ease: 'power1.inOut' }, 1.2 + k * 0.6));
    // Lights on.
    tl.to('#ch3 .prints-dark', { opacity: 0, duration: 1 }, 5.2)
      .to(sec, { '--ink': '#1f1a14', '--muted': '#5d5246', duration: 1 }, 5.2)
      .to('#ch3 .strip .safe', { opacity: 0, duration: 1 }, 5.2);
    // Each frame lifts off as its print.
    cards.forEach((card, i) => {
      const at = 6.4 + i * 0.3;
      tl.fromTo(card, { x: () => from(i).x, y: () => from(i).y, scale: () => from(i).scale, rotation: 90, opacity: 0 },
        { x: 0, y: 0, scale: 1, rotation: tilt(i), opacity: 1, duration: 1, ease: 'power2.inOut', immediateRender: false }, at)
        .to(byIndex(i), { opacity: 0, duration: 0.25 }, at);
    });
    tl.to(strips, { yPercent: -12, opacity: 0, duration: 0.8, stagger: 0.7, ease: 'power1.in' }, 7.4)
      .to({}, { duration: 0.8 }, 9.2);
  };

  Home.chapters.diary = (gsap) => {
    // The diary's pages are taped up one by one as the section comes in: each drops a little,
    // turned further, and settles at its own tilt (the CSS --tilt). Not pinned; scrubbed.
    const cards = gsap.utils.toArray('#ch3c .diary-cards li');   // the li, so the a's own tilt and hover stay CSS's
    if (!cards.length) return;
    gsap.from(cards, {
      y: -36, opacity: 0, rotation: (i) => [-7, 6, -4][i % 3], stagger: 0.25, ease: 'power2.out',
      scrollTrigger: { trigger: '#ch3c .diary-cards', start: 'top 92%', end: 'top 45%', scrub: 0.5 },
    });
  };

  Home.chapters.ticket = (gsap) => {
    // The ticket feeds out from under the printer in short steps, like a lab's receipt printer,
    // with the scroll; the printer's light is on while it moves.
    const printer = document.querySelector('#ch4 .printer');
    let idle = 0;
    gsap.timeline({ scrollTrigger: { trigger: '#ch4', start: 'top 85%', end: 'bottom bottom', scrub: 0.4 },
      onUpdate: () => { printer.classList.add('feeding'); clearTimeout(idle); idle = setTimeout(() => printer.classList.remove('feeding'), 220); } })
      .to('#ch4 .ticket', { yPercent: 0, y: 0, duration: 1, ease: 'steps(16)' });
  };

  // Chapter images load as their chapter approaches — independent of motion/Reduce Motion,
  // since it's about network weight, not animation. Each image starts `hidden` (with a
  // placeholder src) so no-JS visitors only ever see the <noscript> twin's real image.
  // Once this script runs, though, it un-hides them straight away — a `hidden` (display:none)
  // element has no geometry, so IntersectionObserver could never detect it coming into view.
  // What stays deferred until the swap is the real network fetch (the data-src -> src swap).
  // Registered *before* `start()` below: start() builds the ScrollTriggers that pin each
  // chapter, and those measure real layout — if the lazy images were still `hidden` (zero box)
  // at that point, the pins would measure the wrong heights.
  document.addEventListener('DOMContentLoaded', () => {
    const lazyImages = [...document.querySelectorAll('img[data-src]')];
    if (!lazyImages.length) return;
    lazyImages.forEach((img) => { img.hidden = false; });
    let refreshTimer = null;
    const requestRefresh = () => {
      if (!Home.motion || !window.ScrollTrigger) return;
      clearTimeout(refreshTimer);
      refreshTimer = setTimeout(() => window.ScrollTrigger.refresh(), 150);
    };
    const swap = (img) => {
      img.addEventListener('load', requestRefresh, { once: true });
      img.src = img.dataset.src;
      img.removeAttribute('data-src');
    };
    if (!('IntersectionObserver' in window)) {
      lazyImages.forEach(swap);
      return;
    }
    const io = new IntersectionObserver((entries, obs) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        swap(entry.target);
        obs.unobserve(entry.target);
      });
    }, { rootMargin: '100% 0px' });
    lazyImages.forEach((img) => io.observe(img));
  });

  document.addEventListener('DOMContentLoaded', start);

  // The closing ticket is this visitor's own roll: a number kept from their first visit, and the
  // time they reached it. Without script it reads No. 0001 and no time.
  document.addEventListener('DOMContentLoaded', () => {
    const no = document.querySelector('#ch4 .roll-no'), when = document.querySelector('#ch4 .roll-when');
    if (!no) return;
    let n = '';
    try { n = localStorage.getItem('fonder-roll-no') || ''; } catch (e) { /* storage blocked: a new number each visit */ }
    if (!/^\d{4}$/.test(n)) {
      n = String(1000 + Math.floor(Math.random() * 9000));
      try { localStorage.setItem('fonder-roll-no', n); } catch (e) {}
    }
    no.textContent = n;
    // Printed the way a lab's machine stamps it, the same in every language: 2026-12-18 21:47.
    const d = new Date(), z = (v) => String(v).padStart(2, '0');
    when.dateTime = d.toISOString();
    when.textContent = `${d.getFullYear()}-${z(d.getMonth() + 1)}-${z(d.getDate())} ${z(d.getHours())}:${z(d.getMinutes())}`;
  });

  // Sound toggle: only offered once motion (and start()) has run, so it must be registered after start().
  document.addEventListener('DOMContentLoaded', () => {
    const btn = document.querySelector('.sound-toggle');
    if (!btn || !Home.motion) return;              // No motion, no sound cues.
    btn.hidden = false;
    const shutter = new Audio('/img/home/sfx/shutter.mp3');
    const advance = new Audio('/img/home/sfx/advance.mp3');
    let on = false;
    btn.addEventListener('click', () => {
      on = !on;
      btn.setAttribute('aria-pressed', String(on));
      if (on) shutter.play().catch(() => {});      // The click itself unlocks audio.
    });
    // The ch1 timeline calls these as the scrub crosses a control change and the shutter (see Home.chapters.shoot)
    // instead of restarting the clip on every scroll tick, which used to make it stutter.
    Home.playAdvance = () => { if (on) { advance.currentTime = 0; advance.play().catch(() => {}); } };
    Home.playShutter = () => { if (on) { shutter.currentTime = 0; shutter.play().catch(() => {}); } };
  });

  // The slider works with or without motion: it only sets a CSS variable.
  document.addEventListener('DOMContentLoaded', () => {
    for (const box of document.querySelectorAll('.compare')) {
      const input = box.querySelector('input');
      if (!input) continue;
      const set = () => box.style.setProperty('--split', `${input.value}%`);
      input.addEventListener('input', set);
      set();
    }
  });

  if (location.search.includes('probe=overflow')) {
    addEventListener('load', () => setTimeout(() => {
      const bad = [...document.querySelectorAll('body *')].filter((e) => e.scrollWidth > e.clientWidth + 1
        && getComputedStyle(e).overflowX === 'visible' && e.clientWidth > 0).map((e) => `${e.tagName}.${e.className}`);
      document.body.setAttribute('data-overflow', bad.length ? bad.join(',') : 'none');
    }, 500));
  }
})();
