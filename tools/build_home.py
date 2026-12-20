#!/usr/bin/env python3
"""Build index.html (English) and vi/index.html (Vietnamese) from home/template.html,
home/strings.*.json and config.json.

Usage (from the repository root):
  python3 tools/build_home.py          # write both pages
  python3 tools/build_home.py --check  # verify config, strings, images and that pages are current
Only the standard library is used.
"""
import csv
import collections
import html
import json
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STAGES = ("follow", "testflight", "appstore")
# Real stock and camera-simulation names never appear on the site (owner's rule).
FORBIDDEN = ["kodak", "fuji", "portra", "ektar", "ektachrome", "gold 200", "ultramax", "superia",
             "provia", "velvia", "astia", "classic chrome", "classic neg", "nostalgic neg",
             "reala", "eterna", "acros", "cinestill", "ilford", "agfa", "lomography"]


class BuildError(Exception):
    pass


def validate_config(cfg, root=None):
    if cfg.get("stage") not in STAGES:
        raise BuildError(f"config stage must be one of {STAGES}, got {cfg.get('stage')!r}")
    n = cfg.get("filmCount")
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        raise BuildError("config filmCount must be a positive integer")
    for key in ("instagram", "threads", "testflight", "appstore"):
        value = cfg.get(key, "")
        if value and not value.startswith("https://"):
            raise BuildError(f"config {key} must be an https:// link")
    for key in ("instagram", "threads"):
        if not cfg.get(key):
            raise BuildError(f"config {key} is required")
    if cfg["stage"] in ("testflight", "appstore") and not cfg.get(cfg["stage"]):
        raise BuildError(f"config stage is {cfg['stage']} but its link ({cfg['stage']}) is empty")
    if "ga4" in cfg and not re.fullmatch(r"G-[A-Z0-9]{6,12}", str(cfg["ga4"])):
        raise BuildError(f"config ga4 must be a GA4 measurement id like G-XXXXXXXXXX, got {cfg['ga4']!r}")
    if cfg["stage"] == "appstore":
        badge = Path(root if root is not None else ROOT) / "img/home/app-store-badge.svg"
        if not badge.exists():
            raise BuildError("config stage is appstore but img/home/app-store-badge.svg does not exist — "
                              "add Apple's official badge art before switching to this stage")


def load_config(path):
    path = Path(path)
    cfg = json.loads(path.read_text(encoding="utf-8"))
    validate_config(cfg, root=path.parent)
    return cfg


def check_parity(en, vi):
    only_en = sorted(set(en) - set(vi))
    only_vi = sorted(set(vi) - set(en))
    if only_en or only_vi:
        raise BuildError(f"string keys differ — only in en: {', '.join(only_en) or '-'}; only in vi: {', '.join(only_vi) or '-'}")


def check_names(strings):
    for key, value in strings.items():
        low = value.lower()
        for name in FORBIDDEN:
            if name in low:
                raise BuildError(f"string {key} names a real film or simulation ({name!r})")


_PLACEHOLDER = re.compile(r"\{\{([a-z0-9_]+)\}\}")


def fill(text, values, _depth=0):
    """Replace {{key}}. Values are escaped unless the key ends in _html; values may hold placeholders."""
    if _depth > 3:
        raise BuildError("placeholders nest too deeply")

    def sub(m):
        key = m.group(1)
        if key not in values:
            raise BuildError(f"unknown placeholder {{{{{key}}}}}")
        value = fill(str(values[key]), values, _depth + 1)
        return value if key.endswith("_html") else html.escape(value, quote=True)

    return _PLACEHOLDER.sub(sub, text)


def _link(href, label, cls):
    return f'<a class="{cls}" href="{html.escape(href)}" rel="noopener" target="_blank">{html.escape(label)}</a>'


def action_html(cfg, s):
    stage = cfg["stage"]
    if stage == "follow":
        return (f'<p class="action-title">{html.escape(s["action_follow_title"])}</p>'
                f'<p class="action-body">{html.escape(s["action_follow_body"])}</p>'
                f'<p class="action-buttons">{_link(cfg["instagram"], s["action_instagram"], "btn")}'
                f'{_link(cfg["threads"], s["action_threads"], "btn")}</p>')
    if stage == "testflight":
        return (f'<p class="action-buttons">{_link(cfg["testflight"], s["action_testflight"], "btn btn-primary")}</p>'
                f'<p class="action-body">{html.escape(s["action_testflight_note"])}</p>')
    return (f'<a class="badge" href="{html.escape(cfg["appstore"])}" rel="noopener" target="_blank">'
            f'<img src="/img/home/app-store-badge.svg" width="156" height="52" alt="{html.escape(s["action_appstore_alt"])}"></a>')


# The App Store banner, on every page. In Safari on iPhone and iPad, Apple's Smart App Banner (the
# apple-itunes-app meta) shows its own Get/Open bar; everywhere else the site shows its own bar above
# the header, linking the site-banner campaign. The diary and recipes builders take both parts from
# here, the hand-written pages carry copies, and --check holds every page to them (check_app_banner).
APP_ID = "6836679617"
APP_BANNER_HREF = f"https://apps.apple.com/app/apple-store/id{APP_ID}?pt=129830809&ct=site-banner&mt=8"

# The head's part: the meta, the bar's look (home/app-banner.css) and the script that decides, before
# first paint, whether this visitor sees the bar, so it never pops in and shifts the page afterwards.
APP_BANNER_HEAD = rf"""<meta name="apple-itunes-app" content="app-id={APP_ID}">
<script>
// The site's App Store bar shows unless this visitor closed it, or is in Safari on an iPhone or iPad
// (an iPad asking for the desktop site says Macintosh, but has touch), where Apple's own banner shows.
// Anything there that looks like Safari counts as Safari: both banners at once is worse than Apple's
// alone. Other browsers and in-app browsers (Instagram, Threads, Facebook) never show Apple's.
(() => {{
  const KEY = 'fonder-app-banner';
  const decide = (ua, touchPoints, storage) => {{
    const ios = /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && touchPoints > 1);
    const other = /CriOS|FxiOS|EdgiOS|OPiOS|OPT\/|GSA\/|DuckDuckGo|Ddg\/|FBAN|FBAV|Instagram|Barcelona|Line\//.test(ua);
    if (ios && /Safari\//.test(ua) && !other) return 'apple';
    let closed = null;
    try {{ closed = storage ? storage.getItem(KEY) : null; }} catch (e) {{ /* blocked: show it */ }}
    return closed ? 'closed' : 'show';
  }};
  window.FonderAppBanner = {{ key: KEY, decide }};
  let storage = null;
  try {{ storage = window.localStorage; }} catch (e) {{ /* blocked */ }}
  if (decide(navigator.userAgent, navigator.maxTouchPoints || 0, storage) !== 'show') return;
  const root = document.documentElement;
  root.classList.add('show-app-banner');
  addEventListener('click', (e) => {{
    const bar = e.target.closest && e.target.closest('.app-banner');
    if (!bar || !e.target.closest('.app-banner-close')) return;
    const hadFocus = bar.contains(document.activeElement);
    root.classList.remove('show-app-banner');
    try {{ storage.setItem(KEY, 'closed'); }} catch (err) {{ /* blocked: it shows again next visit */ }}
    // Keyboard focus moves on to the header, not back to the top of the page.
    const next = hadFocus && bar.nextElementSibling && bar.nextElementSibling.querySelector('a[href]');
    if (next) next.focus();
    if (window.ScrollTrigger) window.ScrollTrigger.refresh();   // the homepage's pins move up with the page
  }});
}})();
</script>
<link rel="stylesheet" href="/home/app-banner.css">"""

_CLOSE_ICON = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/></svg>')


def banner_strings(lang, root=None):
    """The bar's copy: the banner_* keys of the homepage's strings for that language."""
    s = json.loads((Path(root if root is not None else ROOT) / f"home/strings.{lang}.json").read_text(encoding="utf-8"))
    return {k: s[k] for k in ("banner_title", "banner_sub", "banner_get", "banner_close")}


def app_banner_html(s):
    """The site's bar, placed right before the page's header. The whole bar is one link to the
    App Store (a new tab); the close button sits beside it, since a button can't be inside a link."""
    e = lambda key: html.escape(s[key], quote=True)
    return (f'<aside class="app-banner" aria-label="App Store">'
            f'<a class="app-banner-link" href="{html.escape(APP_BANNER_HREF)}" target="_blank" rel="noopener">'
            f'<img src="/icon.png?v=2" width="36" height="36" alt="" aria-hidden="true">'
            f'<span class="app-banner-text"><b>{e("banner_title")}</b><span>{e("banner_sub")}</span></span>'
            f'<span class="app-banner-get">{e("banner_get")}</span></a>'
            f'<button class="app-banner-close" type="button" aria-label="{e("banner_close")}">{_CLOSE_ICON}</button>'
            f'</aside>')


# Chapter 3's prints, in fan order: (file in img/home/prints, the film it was shot on).
# tools/roll_images.py makes the files from the source renders.
FAN_PRINTS = [("01", "Dusk"), ("02", "Dusk"), ("03", "Dusk"),
              ("04", "Toffee Neg"), ("05", "Toffee Neg"), ("06", "Toffee Neg")]

# A 1x1 transparent GIF: the src for chapter images until home.js's IntersectionObserver
# swaps in data-src as their chapter approaches. The <noscript> twin covers the no-JS path.
LAZY_PLACEHOLDER = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"


def fan_html(s, root=ROOT):
    items = []
    for i, (fid, film) in enumerate(FAN_PRINTS):
        src = f"/img/home/prints/{fid}.jpg"
        w, h = jpeg_size(root / src.lstrip("/"))   # each print keeps its own ratio (3:2 or 4:3)
        alt = fill(s["alt_ch3_print"], {"film": film})
        items.append(f'<li class="print-card" style="--i:{i}"><img hidden src="{LAZY_PLACEHOLDER}" data-src="{src}" width="{w}" height="{h}" '
                     f'alt="{alt}"><noscript><img src="{src}" width="{w}" height="{h}" alt="{alt}"></noscript><span class="pencil">{html.escape(film)}</span></li>')
    return "".join(items)


def strips_html(root=ROOT):
    """Chapter 3's two rolls as negative strips hung to dry, one strip per film, frames in
    FAN_PRINTS order (home.js develops them one by one and lifts each off as its print). Each
    frame is its print's picture turned on its side along the strip, with a negative of it over
    it (the same file, inverted and masked orange in CSS), so the strips cost no extra bytes."""
    rolls = {}
    for i, (fid, film) in enumerate(FAN_PRINTS):
        rolls.setdefault(film, []).append((i, fid))
    out = []
    for film, frames in rolls.items():
        cells = []
        for i, fid in frames:
            src = f"/img/home/prints/{fid}.jpg"
            w, h = jpeg_size(root / src.lstrip("/"))
            img = lazy_img(src, w, h)
            cells.append(f'<span class="sframe" data-i="{i}">{img}<span class="sneg">{img}</span></span>')
        edge = html.escape(f"FONDER {film.upper()}")
        out.append(f'<div class="strip"><span class="clip"></span><span class="edge">{edge}</span>{"".join(cells)}<span class="safe"></span></div>')
    return "".join(out)


def ticket_lines_html(s):
    """The closing ticket's receipt: chapter 3's prints counted by film, then the total."""
    counts = collections.Counter(film for _, film in FAN_PRINTS)
    row = lambda name, n, cls="": (f'<li{cls}><span>{html.escape(name)}</span>'
                                   f'<span>{html.escape(fill(s["ch4_prints"], {"n": str(n)}))}</span></li>')
    films = [row(film, n) for film, n in dict.fromkeys((f, counts[f]) for _, f in FAN_PRINTS)]
    return "".join(films) + row(s["ch4_total"], len(FAN_PRINTS), ' class="ticket-total"')


def why_cycle_html(text):
    """Why Fonder's loop, one span per word ("Shoot.", "Xem lại.") for home.js to light in turn, with a
    hidden arrow after each and a loop-back arrow after the last."""
    words = [w for w in re.split(r"(?<=\.)\s+", text.strip()) if w]
    arrow = lambda last: f'<span class="wa{" wl" if last else ""}" aria-hidden="true">{"↺" if last else "→"}</span>'
    return "".join(f'<span class="wc">{html.escape(w)}</span>{arrow(i == len(words) - 1)}' for i, w in enumerate(words))


def lazy_img(src, w, h, cls=""):
    """A decorative chapter image that loads as its chapter approaches, with its no-JS twin."""
    c = f' class="{cls}"' if cls else ""
    return (f'<img{c} hidden src="{LAZY_PLACEHOLDER}" data-src="{src}" width="{w}" height="{h}" alt="" aria-hidden="true">'
            f'<noscript><img{c} src="{src}" width="{w}" height="{h}" alt="" aria-hidden="true"></noscript>')


# Chapter 1's viewfinder, in the order the scroll shows them (tools/roll_images.py --still makes them).
# The last is the finished state, and the one shown without motion.
STILL_FRAMES = ["01-summer", "02-hanoi", "03-amber", "04-stillair", "05-k3200", "06-k7000", "07-grain"]
# The recipe strip: (look id, name, the fitted simulation's letters the app puts on its tile, or "").
STILL_STRIP = [("summer", "Summer Chrome", ""), ("hanoi", "Ha Noi Chrome", ""), ("amber", "Amber 400", ""),
               ("chrome50", "Chrome 50", ""), ("stillair", "Still Air 100", "CC"), ("ordinaryday", "Ordinary Day 200", "RA")]
STILL_ACTIVE = "stillair"


def cam_vf_html():
    return "".join(lazy_img(f"/img/home/still/{n}.jpg", 600, 900, f"vf vf-{i + 1}") for i, n in enumerate(STILL_FRAMES))


def cam_strip_html():
    tiles = []
    for i, (lid, name, badge) in enumerate(STILL_STRIP):
        on = " is-on" if lid == STILL_ACTIVE else ""
        chip = f'<span class="sw-chip">{badge}</span>' if badge else ""
        tiles.append(f'<div class="sw sw-{i}{on}"><div class="sw-img">{lazy_img(f"/img/home/still/sw-{lid}.jpg", 128, 128)}{chip}'
                     f'<i class="sw-ring"></i></div><p class="sw-name"><span class="sw-dim">{html.escape(name)}</span>'
                     f'<span class="sw-on">{html.escape(name)}</span></p></div>')
    return "".join(tiles)


def cam_recent_html():
    # The last shot before the scroll's, then the one the scroll takes (the finished frame).
    return (lazy_img("/img/home/develop/f05.jpg", 240, 160, "rc-old")
            + lazy_img(f"/img/home/still/{STILL_FRAMES[-1]}.jpg", 600, 900, "rc-new"))


DEVELOP_FRAMES = 12


def sheet_html():
    """The #ch2 phone's contact sheet: strips of four frames, each a numbered dark slot with
    its developed photo on top (hidden until home.js develops it, or shown when motion is off)."""
    strips = []
    for start in range(1, DEVELOP_FRAMES + 1, 4):
        frames = []
        for n in range(start, start + 4):
            src = f"/img/home/develop/f{n:02d}.jpg"
            frames.append(f'<div class="app-frame"><span class="app-slot">{n:02d}</span>'
                          f'<img hidden src="{LAZY_PLACEHOLDER}" data-src="{src}" width="240" height="160" alt="" aria-hidden="true">'
                          f'<noscript><img src="{src}" width="240" height="160" alt="" aria-hidden="true"></noscript>'
                          f'<span class="app-fn"><span class="fn-dim">{n:02d} ▸</span><span class="fn-on">{n:02d} ▸</span></span></div>')
        strips.append(f'<div class="app-strip">{"".join(frames)}</div>')
    return "".join(strips)


# The recipes teaser samples these occasion lines (the owner's own, EN and VI) from
# recipes/data/occasions.csv at build time — never hard-coded copy.
TEASER_OCCASIONS = ["ordinaryday", "summer", "neon"]


def load_occasions(root=None):
    """recipes/data/occasions.csv keyed by recipe id (owner-written, owner-translated)."""
    path = Path(root if root is not None else ROOT) / "recipes/data/occasions.csv"
    if not path.exists():
        raise BuildError(f"{path.relative_to(ROOT)} is missing")
    with path.open(encoding="utf-8-sig", newline="") as f:
        return {row["id"]: row for row in csv.DictReader(f)}


def rteaser_lines_html(occasions, lang):
    key = "occasion_vi" if lang == "vi" else "occasion_en"
    items = []
    for oid in TEASER_OCCASIONS:
        if oid not in occasions:
            raise BuildError(f"teaser occasion {oid!r} is not in recipes/data/occasions.csv")
        row = occasions[oid]
        check_names({f"occasions.csv {oid}": row[key] + " " + row["name"]})
        items.append(f'<li><span class="rt-occ">{html.escape(row[key])}</span>'
                     f'<span class="rt-name">{html.escape(row["name"])}</span></li>')
    return "".join(items)


# The recipes teaser's before/after: one recipe's render of the Recipes page's same-frame scene
# (img/recipes/scene, made by tools/build_recipes.py) against the plain capture.
TEASER_COMPARE = "shoebox"


def rteaser_compare_html(s, occasions, lang, root=ROOT):
    base = Path(root)
    cat = json.loads((base / "recipes/data/catalogue.json").read_text(encoding="utf-8"))
    recipe = next((r for r in cat["recipes"] if r["id"] == TEASER_COMPARE), None)
    if recipe is None:
        raise BuildError(f"teaser compare recipe {TEASER_COMPARE!r} is not in the catalogue")
    before, after = "/img/recipes/scene/no-look-1080.jpg", f"/img/recipes/scene/{TEASER_COMPARE}-1080.jpg"
    for src in (before, after):
        if not (base / src.lstrip("/")).exists():
            raise BuildError(f"teaser compare image {src} does not exist (tools/build_recipes.py makes it)")
    w, h = jpeg_size(base / after.lstrip("/"))
    name = recipe["name"]
    label = fill(s["rteaser_slider_label"], {"recipe": name})
    occ = occasions.get(TEASER_COMPARE, {}).get("occasion_vi" if lang == "vi" else "occasion_en", "")
    href = f'{"/vi" if lang == "vi" else ""}/recipes/{TEASER_COMPARE}/'
    def img(src, cls, alt):
        a = f'alt="{html.escape(alt)}"' + ("" if alt else ' aria-hidden="true"')
        return (f'<img class="{cls}" hidden src="{LAZY_PLACEHOLDER}" data-src="{src}" width="{w}" height="{h}" {a}>'
                f'<noscript><img class="{cls}" src="{src}" width="{w}" height="{h}" {a}></noscript>')
    return (f'<figure class="rteaser-compare"><div class="compare" style="aspect-ratio:{w}/{h}">'
            f'{img(before, "compare-before", "")}{img(after, "compare-after", label)}'
            f'<label class="compare-label"><span class="sr-only">{html.escape(label)}</span>'
            f'<input type="range" min="0" max="100" value="50" aria-label="{html.escape(label)}"></label>'
            f'<span class="compare-tag before">{html.escape(s["rteaser_none"])}</span>'
            f'<span class="compare-tag after">{html.escape(name)}</span></div>'
            f'<figcaption><a href="{href}">{html.escape(name)}</a>'
            f'{f" <span>{html.escape(occ)}</span>" if occ else ""}</figcaption></figure>')


def diary_excerpt(text, limit=130):
    """A diary card's teaser: the entry's opening sentence as plain text (links, bold, italic and code
    marks dropped), and the sentences after it while the teaser stays within `limit` characters."""
    plain = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    plain = re.sub(r"[*`]", "", plain).strip()
    sentences = re.split(r"(?<=[.!?])\s+", plain)
    out = sentences[0]
    for nxt in sentences[1:]:
        if len(out) + 1 + len(nxt) > limit:
            break
        out += " " + nxt
    return out


def diary_cards_html(lang="en", root=None, count=3):
    """The homepage diary block's cards: the latest entries' real dates and titles, read
    from the diary's own source files at build time (so a retitle shows up here too).
    The Vietnamese page links its own diary and shows the owner's translated titles."""
    import build_diary
    base = Path(root if root is not None else ROOT)
    entries = []
    for f in sorted((base / "diary/entries").glob("*.json")):
        e = json.loads(f.read_text(encoding="utf-8"))
        entries.append((e["date"], f.stem, e["title"], e["body"][0] if e.get("body") else ""))
    if not entries:
        raise BuildError("diary/entries is empty; the diary block needs entries")
    vi = build_diary.load_vi_strings(base) if lang == "vi" else {}
    href, dfmt = ("/vi/diary/", build_diary.nice_date_vi) if lang == "vi" else ("/diary/", build_diary.nice_date)
    items = []
    for date, slug, title, first in sorted(entries, reverse=True)[:count]:
        if lang == "vi":
            for key in (f"{slug}.title", f"{slug}.p1"):
                if key not in vi:
                    raise BuildError(f"diary/strings.vi.csv is missing {key}")
            title, first = vi[f"{slug}.title"], vi[f"{slug}.p1"]
        items.append(f'<li><a href="{href}#{html.escape(slug)}"><span class="dc-date">{html.escape(dfmt(date))}</span>'
                     f'<span class="dc-title">{html.escape(title)}</span>'
                     f'<span class="dc-excerpt">{html.escape(diary_excerpt(first))}</span></a></li>')
    return "".join(items)


def font_preload_html(lang):
    """Preload what the first screen draws: the headline's face and the body text (the Vietnamese
    page's accents are a separate subset). The rest load on use (unicode-range in home.css)."""
    files = ["bricolage-grotesque-700-opsz72-latin", "be-vietnam-pro-400-latin"]
    if lang == "vi":
        files.append("be-vietnam-pro-400-vietnamese")
    return "\n".join(f'<link rel="preload" href="/fonts/{f}.woff2" as="font" type="font/woff2" crossorigin>' for f in files)


def app_ld_html(strings, cfg, lang, home):
    """The app's structured data (schema.org MobileApplication) for search engines: what Fonder is, where to get it,
    and that the download is free. No rating is claimed: the page shows none."""
    data = {
        "@context": "https://schema.org",
        "@type": "MobileApplication",
        "name": "Fonder",
        "operatingSystem": "iOS",
        "applicationCategory": "PhotographyApplication",
        "description": fill(strings["meta_description"], {"film_count": f"{cfg['filmCount']}"}),
        "inLanguage": lang,
        "url": home,
        "image": "https://fondercam.online/icon.png",
        "downloadUrl": cfg["appstore"],
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
    }
    # json.dumps escapes nothing that could close the script, but "</" is cut anyway so no value can end it.
    body = json.dumps(data, ensure_ascii=False, indent=2).replace("</", "<\\/")
    return f'<script type="application/ld+json">\n{body}\n</script>'


def hero3d_values(cfg, root=ROOT):
    """The 3D hero's film, strip frames and developing frame (config.json "hero3d"), with names from
    the recipes catalogue. The files themselves come from tools/build_canister3d.py."""
    h = cfg.get("hero3d") or {}
    cat = json.loads((root / "recipes/data/catalogue.json").read_text(encoding="utf-8"))
    names = {r["id"]: r["name"] for r in cat["recipes"]}
    films = {r["film"]["id"]: r["film"]["name"] for r in cat["recipes"]}
    film, frames, develop = h["film"], h["frames"], h["develop"]
    for rid in frames:
        if rid not in names:
            raise BuildError(f"config hero3d frame {rid!r} is not a recipe in the catalogue")
    if develop not in frames:
        raise BuildError("config hero3d develop must be one of its frames")
    if frames.index(develop) != 2:
        raise BuildError("config hero3d develop must be the third frame (hero3d.js lifts frame 3)")
    if film not in films:
        raise BuildError(f"config hero3d film {film!r} is not a film in the catalogue")
    attrs = (f'data-film="{html.escape(film)}" data-film-name="{html.escape(films[film])}" '
             f'data-frames="{html.escape(",".join(frames))}" data-develop="{html.escape(develop)}"')
    return {"hero3d_attrs_html": attrs, "hero3d_caption": f"{names[develop]} · {films[film]}"}


# The film loaded in the Film Roll chapter: its canister drops into the camera back, then into the
# tank (home/roll3d.js draws it in 3D from the same files the film pages use).
ROLL_FILM = "amber-neg"


def roll_film(root=ROOT):
    for f in (f"img/films/{ROLL_FILM}.webp", f"img/films3d/{ROLL_FILM}.json", f"img/films3d/{ROLL_FILM}.webp"):
        if not (root / f).exists():
            raise BuildError(f"the Film Roll chapter's canister needs {f}")
    return ROLL_FILM


def render_page(template, strings, cfg, lang):
    en_home, vi_home = "https://fondercam.online/", "https://fondercam.online/vi/"
    values = dict(strings)
    values.update({
        "lang": lang,
        "stage": cfg["stage"],
        "film_count": str(cfg["filmCount"]),
        "canonical": en_home if lang == "en" else vi_home,
        "home_href": "/" if lang == "en" else "/vi/",
        "alt_href": "/vi/" if lang == "en" else "/",
        "alt_lang": "vi" if lang == "en" else "en",
        "recipes_href": "/recipes/" if lang == "en" else "/vi/recipes/",
        "diary_href": "/diary/" if lang == "en" else "/vi/diary/",
        "films_href": "/films/" if lang == "en" else "/vi/films/",
        "alt_lang_code": "VI" if lang == "en" else "EN",
        "privacy_href": "/privacy/" if lang == "en" else "/vi/privacy/",
        "support_href": "/support/" if lang == "en" else "/vi/support/",
        "action_html": action_html(cfg, strings),
        "fan_html": fan_html(strings),
        "why_cycle_html": why_cycle_html(strings["why_cycle"]),
        "strips_html": strips_html(),
        "ticket_lines_html": ticket_lines_html(strings),
        "sheet_html": sheet_html(),
        "font_preload_html": font_preload_html(lang),
        "app_banner_head_html": APP_BANNER_HEAD,
        "app_banner_html": app_banner_html(strings),
        "cam_vf_html": cam_vf_html(),
        "cam_strip_html": cam_strip_html(),
        "cam_recent_html": cam_recent_html(),
        "cam_shot_html": lazy_img(f"/img/home/still/{STILL_FRAMES[-1]}.jpg", 600, 900),
        "develop_total": str(DEVELOP_FRAMES),
        "rteaser_lines_html": rteaser_lines_html(load_occasions(), lang),
        "rteaser_compare_html": rteaser_compare_html(strings, load_occasions(), lang),
        "diary_cards_html": diary_cards_html(lang),
        "app_ld_html": app_ld_html(strings, cfg, lang, en_home if lang == "en" else vi_home),
        "roll_film": roll_film(),
        **hero3d_values(cfg),
    })
    return fill(template, values)


def build(root):
    cfg = load_config(root / "config.json")
    template = (root / "home/template.html").read_text(encoding="utf-8")
    strings = {lang: json.loads((root / f"home/strings.{lang}.json").read_text(encoding="utf-8")) for lang in ("en", "vi")}
    check_parity(strings["en"], strings["vi"])
    for s in strings.values():
        check_names(s)
    return {"index.html": render_page(template, strings["en"], cfg, "en"),
            "vi/index.html": render_page(template, strings["vi"], cfg, "vi")}


def jpeg_size(path):
    data = path.read_bytes()
    if data[:2] != b"\xff\xd8":
        raise BuildError(f"{path} is not a JPEG")
    i = 2
    while i < len(data) - 3:
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        length = struct.unpack(">H", data[i + 2:i + 4])[0]
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            h, w = struct.unpack(">HH", data[i + 5:i + 9])
            return w, h
        i += 2 + length
    raise BuildError(f"no size found in {path}")


def check_images(root, budget=3_200_000, long_edge=1600):
    total = 0
    for path in sorted((root / "img/home").rglob("*")):
        if not path.is_file():
            continue
        total += path.stat().st_size
        if path.suffix.lower() == ".jpg":
            data = path.read_bytes()
            if b"Exif\x00" in data[:65536] or b"http://ns.adobe.com/xap" in data[:65536]:
                raise BuildError(f"{path.relative_to(root)} still carries metadata (EXIF/XMP)")
            w, h = jpeg_size(path)
            if max(w, h) > long_edge:
                raise BuildError(f"{path.relative_to(root)} is {w}x{h}; long edge must be ≤ {long_edge}")
    if total > budget:
        raise BuildError(f"img/home totals {total} bytes; budget is {budget}")


CONSENT_PAGES = ["index.html", "vi/index.html", "diary/index.html", "vi/diary/index.html",
                 "recipes/index.html", "vi/recipes/index.html", "privacy/index.html", "vi/privacy/index.html",
                 "terms/index.html", "support/index.html", "vi/support/index.html", "reel/index.html"]


def check_consent(root, cfg):
    """Analytics is one id in two places — config.json and home/consent.js — and every page that
    counts must load consent.js and carry the banner it asks with. Nothing loads Google otherwise."""
    gid = cfg.get("ga4")
    if not gid:
        return
    js = (Path(root) / "home/consent.js").read_text(encoding="utf-8")
    if f"const ID = '{gid}';" not in js:
        raise BuildError(f"home/consent.js does not carry config ga4 {gid}")
    for rel in CONSENT_PAGES:
        page = (Path(root) / rel).read_text(encoding="utf-8")
        if '<script defer src="/home/consent.js"></script>' not in page:
            raise BuildError(f"{rel} does not load /home/consent.js")
        if not re.search(r'<div class="consent-bar" hidden>.*?<button class="consent-yes" type="button">[^<]+</button>'
                         r'\s*<button class="consent-no" type="button">[^<]+</button>', page, re.S):
            raise BuildError(f"{rel} has no consent banner with named OK and No buttons")


def check_app_banner(root):
    """Every page (the same list as the consent check) offers the app the same way: the head's meta,
    script and stylesheet exactly as APP_BANNER_HEAD, and the bar in the page's own language."""
    for rel in CONSENT_PAGES:
        page = (Path(root) / rel).read_text(encoding="utf-8")
        head = page.split("</head>", 1)[0]
        if head.count('<meta name="apple-itunes-app"') != 1 or APP_BANNER_HEAD not in head:
            raise BuildError(f"{rel} does not carry the App Store banner's head (tools/build_home.py APP_BANNER_HEAD)")
        m = re.search(r'<html lang="([a-z]+)"', page)
        lang = m.group(1) if m else "en"
        if page.count('<aside class="app-banner"') != 1 or app_banner_html(banner_strings(lang, root)) not in page:
            raise BuildError(f"{rel} does not carry the App Store bar in {lang} (tools/build_home.py app_banner_html)")


def main(argv):
    check = "--check" in argv
    try:
        if check:
            check_images(ROOT)
            check_consent(ROOT, load_config(ROOT / "config.json"))
        pages = build(ROOT)
    except BuildError as e:
        sys.exit(f"build_home: {e}")
    for rel, content in pages.items():
        path = ROOT / rel
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                sys.exit(f"build_home: {rel} is stale; run python3 tools/build_home.py")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
    if check:
        # After the staleness check, so a page that only needs rebuilding says so first.
        try:
            check_app_banner(ROOT)
        except BuildError as e:
            sys.exit(f"build_home: {e}")
    print("build_home: " + ("pages are current" if check else f"wrote {', '.join(pages)}"))


if __name__ == "__main__":
    main(sys.argv[1:])
