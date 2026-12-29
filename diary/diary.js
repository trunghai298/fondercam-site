// The diary's moving parts. Every one works from a real button, a range input or a link, and with
// Reduce Motion they change at once. Without this script the page still reads from top to bottom.
(() => {
  const calm = matchMedia('(prefers-reduced-motion: reduce)');

  // Tap a name, or the photo, to switch the picture in place. The other pictures load only when
  // the first one is really on screen.
  for (const box of document.querySelectorAll('[data-switch]')) {
    const frames = [...box.querySelectorAll('.frame')];
    const pics = frames.map((f) => f.querySelector('img'));
    const picks = [...box.querySelectorAll('.picks button')];
    let at = 0;
    const load = () => {
      box.classList.add('near');
      pics.forEach((p) => { p.loading = 'eager'; });
    };
    const show = async (i) => {
      at = i;
      load();
      picks.forEach((b, n) => b.setAttribute('aria-pressed', String(n === i)));
      await pics[i].decode().catch(() => {});
      if (at === i) frames.forEach((f, n) => f.classList.toggle('on', n === i));
    };
    picks.forEach((b, i) => b.addEventListener('click', () => show(i)));
    box.querySelector('.frames').addEventListener('click', () => show((at + 1) % pics.length));
    const watch = new IntersectionObserver((seen) => {
      if (seen.some((s) => s.isIntersecting)) { watch.disconnect(); load(); }
    }, { rootMargin: '0px 0px -30% 0px' });
    watch.observe(box.querySelector('.frames'));
  }

  // Before and after: drag or tap anywhere on the photo, or use the arrow keys on the range input.
  // A finger that moves up or down is scrolling the page, so it leaves the divider alone.
  for (const pair of document.querySelectorAll('[data-slide]')) {
    const input = pair.querySelector('input');
    const draw = () => pair.style.setProperty('--split', `${input.value}%`);
    const to = (e) => {
      const r = pair.getBoundingClientRect();
      input.value = String(((e.clientX - r.left) / r.width) * 100);
      draw();
    };
    let from = null;
    let dragging = false;
    input.addEventListener('input', draw);
    pair.addEventListener('pointerdown', (e) => {
      if (e.button) return;
      from = e;
      dragging = e.pointerType === 'mouse';
      pair.setPointerCapture(e.pointerId);
      if (dragging) to(e);
    });
    pair.addEventListener('pointermove', (e) => {
      if (!from) return;
      dragging = dragging || Math.abs(e.clientX - from.clientX) > 6;
      if (dragging) to(e);
    });
    pair.addEventListener('pointerup', (e) => { if (from) to(e); from = null; });
    pair.addEventListener('pointercancel', () => { from = null; });
    draw();
  }

  // The roll: twelve negatives in the safelight, then the pictures.
  for (const roll of document.querySelectorAll('[data-roll]')) {
    const button = roll.querySelector('.go button');
    const said = roll.querySelector('[role=status]');
    const develop = button.textContent;
    const say = () => { said.textContent = roll.classList.contains('done') ? button.dataset.done : ''; };
    // Said once the last frame has come up. Without motion there is nothing to wait for.
    roll.querySelector('.strip li:last-child img').addEventListener('transitionend', say);
    button.addEventListener('click', () => {
      const done = roll.classList.toggle('done');
      button.textContent = done ? button.dataset.again : develop;
      if (!done || calm.matches) say();
    });
  }

  // The dial is a page of its own, loaded only when somebody asks for it.
  for (const button of document.querySelectorAll('[data-demo]')) {
    button.addEventListener('click', () => {
      const frame = document.createElement('iframe');
      frame.src = button.dataset.demo;
      frame.title = button.dataset.title;
      frame.height = button.dataset.height;
      button.closest('figure').querySelector('img').remove();
      button.parentElement.replaceWith(frame);
      frame.focus();
    });
  }

  // Every entry: filter by chapter, and keep every old address working. #<entry> opens that entry,
  // #<chapter> shows that chapter's entries.
  const list = document.querySelector('.list');
  const pick = list.querySelector('select');
  const filter = (chapter) => {
    pick.value = chapter;
    for (const li of list.querySelectorAll('li[data-chapter]')) li.hidden = Boolean(chapter) && li.dataset.chapter !== chapter;
    for (const month of list.querySelectorAll('.month')) month.hidden = !month.querySelector('li[data-chapter]:not([hidden])');
  };
  const follow = () => {
    const goal = document.getElementById(location.hash.slice(1));
    if (!goal) return;
    if (goal.matches('.mark')) {
      filter(goal.id);
      list.scrollIntoView();
    } else if (goal.matches('.list details')) {
      if (goal.closest('li').hidden) filter('');
      goal.open = true;
      goal.scrollIntoView();
    }
  };
  pick.addEventListener('change', () => filter(pick.value));
  addEventListener('hashchange', follow);
  follow();
  // An opened entry puts its own address in the bar, ready to copy.
  for (const entry of list.querySelectorAll('details[id]')) {
    entry.addEventListener('toggle', () => { if (entry.open) history.replaceState(null, '', `#${entry.id}`); });
  }
})();
