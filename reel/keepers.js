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
  const OPEN = 3, HOLD = 5;                                   // beats: before the first roll, and after the last one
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
    return (rolls[k] ? starts[k] + down(rolls[k]) + .45 : beats) * B;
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

  return { beat: B, most: MOST, rolls: ROLLS, plan, total, rollAt, sounds };
};
