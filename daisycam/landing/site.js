// Progressive enhancement. Both pages include their own copy, links and FAQ.
(() => {
  'use strict';
  const $ = (selector) => document.querySelector(selector);
  const vi = document.documentElement.lang === 'vi';
  const nav = $('#nav');
  const toggle = $('#toggle');
  const lang = $('#lang');
  const demo = $('#demo');
  const invite = $('#invite');
  const share = $('#share');
  const copy = $('#copy');
  const copyText = copy.textContent;
  const tiles = Array.from(document.querySelectorAll('.tile'));
  const choices = Array.from(document.querySelectorAll('.switch button'));
  let current = 0;

  function updateLanguageLink() {
    const to = new URL(lang.getAttribute('href'), document.baseURI);
    to.hash = location.hash;
    lang.href = to.href;
  }
  updateLanguageLink();
  window.addEventListener('hashchange', updateLanguageLink);

  function menu(open) {
    nav.classList.toggle('open', open);
    toggle.setAttribute('aria-expanded', String(open));
  }
  toggle.hidden = false;
  toggle.addEventListener('click', () => menu(!nav.classList.contains('open')));
  document.addEventListener('click', event => {
    if (!event.target.closest('#toggle')) menu(false);
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && nav.classList.contains('open')) {
      menu(false);
      toggle.focus();
    }
  });

  if (typeof demo.showModal !== 'function') return;
  function show(index) {
    current = (index + tiles.length) % tiles.length;
    const tile = tiles[current];
    const photo = $('#preview img');
    photo.alt = tile.dataset.photoAlt;
    photo.src = tile.href;
    $('#cameraTitle').textContent = tile.querySelector('b').textContent;
    $('#preview p').textContent = tile.dataset.description;
    $('#preview small').textContent = tile.dataset.details;
    choices.forEach((button, i) => button.setAttribute('aria-pressed', String(i === current)));
    if (!demo.open) demo.showModal();
  }
  document.querySelectorAll('[data-index]').forEach(target => {
    target.setAttribute('aria-haspopup', target.closest('.switch') ? 'false' : 'dialog');
    target.addEventListener('click', event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      show(Number(target.dataset.index));
    });
  });
  demo.addEventListener('keydown', event => {
    if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
      event.preventDefault();
      show(current + (event.key === 'ArrowRight' ? 1 : -1));
    }
  });
  [demo, share].forEach(dialog => {
    dialog.querySelector('.x').addEventListener('click', () => dialog.close());
    dialog.addEventListener('click', event => {
      if (event.target === dialog) dialog.close();
    });
  });
  invite.hidden = false;
  invite.addEventListener('click', () => {
    copy.textContent = copyText;
    share.showModal();
  });
  copy.addEventListener('click', async () => {
    const msg = $('#msg');
    try {
      await navigator.clipboard.writeText(msg.value);
      copy.textContent = vi ? 'Đã sao chép!' : 'Copied!';
    } catch {
      msg.focus();
      msg.select();
      copy.textContent = vi ? 'Chọn Sao chép trên máy' : 'Select Copy on your device';
    }
  });
})();
