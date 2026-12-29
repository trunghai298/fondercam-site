#!/usr/bin/env python3
"""Build diary/index.html (English) and vi/diary/index.html (Vietnamese) from
diary/chapters.json, diary/entries/*.json and diary/strings.vi.csv.

Usage (from the repository root):  python3 tools/build_diary.py
The page is a visual journal: the stories in TOLD with their pictures, the release notes, then
every entry in one list, newest first. A story's words are its entry's own, or a short text in
PAGE_EN with the whole entry folded under it.
The Vietnamese page mirrors the English structure string for string: every keyed string
(titles, paragraphs, list items, prose table cells, notes, alts, captions) must have its
row in diary/strings.vi.csv, keyed <slug>.pN[.liM|.stepM|.hM|.rRcC|.note], or the build fails.
A row the owner hasn't translated yet shows its draft, and the build says how many still wait.
Table cells with no prose (numbers, units) stay as the source writes them.
Only the standard library is used. See diary/README.md for the entry format.
"""
import csv
import html
import json
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_home import FORBIDDEN, APP_BANNER_HEAD, app_banner_html, banner_strings

ROOT = Path(__file__).resolve().parent.parent
DIARY = ROOT / "diary"
ENTRIES = DIARY / "entries"
MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]
# A table cell carries prose (and so needs a translation) if it has a lowercase word.
PROSE = re.compile(r"[a-z]{3,}")
# A camera, or a file name straight from one. Captions say what a picture shows instead.
CAMERA = re.compile(r"\b(?:DSC[A-Z_]?\d{3,}|X-?[TEH]\d)\b", re.I)

# The entries told on the front of the page. The list of every entry links up to these.
TOLD = PALE, ROLL, SKY, WHITE, GLOW, EYES, DIAL, NINE, OUT = (
    "2026-11-20-twelve-richer-recipes", "2026-09-27-film-roll-mode", "2026-09-26-dr-auto",
    "2026-09-26-white-balance", "2026-09-14-halation", "2026-09-23-fitting-method",
    "2026-11-19-mode-dial", "2026-12-18-three-weeks-nine-updates", "2026-11-26-fonder-is-out")
REWIND = "2026-09-28-rewind-and-memory"
# The canister story shows the films of the photographs above it.
CANISTERS = [("cream-neg", "Cream Neg"), ("lantern-neg", "Lantern Neg"), ("ink-neg", "Ink Neg"),
             ("scarlet-mono", "Scarlet Mono"), ("toffee-neg", "Toffee Neg"), ("dusk", "Dusk")]


def fail(msg):
    sys.exit(f"build_diary: {msg}")


def jpeg_size(path):
    """(width, height) from a JPEG's SOF marker, without any imaging library."""
    data = path.read_bytes()
    if data[:2] != b"\xff\xd8":
        fail(f"{path} is not a JPEG")
    i = 2
    while i < len(data):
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
    fail(f"no size found in {path}")


def inline(text):
    """Escape, then allow **bold**, *italic*, `code` and [text](url)."""
    t = html.escape(text, quote=False)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<![\w*])\*([^*]+)\*(?![\w*])", r"<em>\1</em>", t)
    # The text is escaped above, so the address is unescaped before escaping it for the
    # attribute: escaping it twice would turn a campaign link's & into &amp;amp;.
    t = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)",
               lambda m: f'<a href="{html.escape(html.unescape(m.group(2)))}">{m.group(1)}</a>', t)
    return t


def nice_date(iso):
    y, m, d = (int(x) for x in iso.split("-"))
    return f"{d} {MONTHS[m - 1]} {y}"


def nice_date_vi(iso):
    y, m, d = (int(x) for x in iso.split("-"))
    return f"{d}/{m}/{y}"


def month_name(year, month, lang):
    return f"{MONTHS[month - 1]} {year}" if lang == "en" else f"Tháng {month}/{year}"


def short_day(iso, lang):
    _, m, d = (int(x) for x in iso.split("-"))
    return f"{d} {MONTHS[m - 1][:3]}" if lang == "en" else f"{d}/{m}"


def vi_rows(root=None):
    path = Path(root if root is not None else ROOT) / "diary/strings.vi.csv"
    if not path.exists():
        fail(f"{path} is missing")
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def load_vi_strings(root=None):
    """diary/strings.vi.csv by key: the owner's translation, or the draft while there is none."""
    strings = {r["key"]: r["your_vietnamese"] or r["draft_vietnamese"] for r in vi_rows(root)}
    for key, text in strings.items():
        if not text:
            fail(f"diary/strings.vi.csv has no Vietnamese for {key!r}")
    return strings


def waiting(root=None):
    """The keys whose Vietnamese is still a draft."""
    return [r["key"] for r in vi_rows(root) if not r["your_vietnamese"]]


def make_tr(lang, vi):
    """tr(key, source): the source string on the English page; that key's Vietnamese
    on the Vietnamese page, failing loudly when a row is missing."""
    if lang == "en":
        return lambda key, source: source

    def tr(key, source):
        if key not in vi:
            fail(f"diary/strings.vi.csv is missing key {key!r} (en: {source[:60]!r})")
        return vi[key]
    return tr


def block(b, keybase, tr):
    """One item of an entry's body: a paragraph string, or {"list"|"steps"|"table"|"note"|"embed": ...}.
    An embed is a live page of this site (an interactive prototype) shown in a lazy iframe, with
    its caption and a link to open it on its own; its src must be a file in this repository."""
    if isinstance(b, str):
        return f"<p>{inline(tr(keybase, b))}</p>"
    if "list" in b:
        return "<ul>" + "".join(f"<li>{inline(tr(f'{keybase}.li{j}', x))}</li>"
                                for j, x in enumerate(b["list"], 1)) + "</ul>"
    if "steps" in b:
        return '<ol class="steps">' + "".join(f"<li>{inline(tr(f'{keybase}.step{j}', x))}</li>"
                                              for j, x in enumerate(b["steps"], 1)) + "</ol>"
    if "table" in b:
        t = b["table"]
        cell = lambda key, c: tr(key, c) if PROSE.search(c) else c
        head = "".join(f"<th scope=\"col\">{inline(cell(f'{keybase}.h{j}', c))}</th>"
                       for j, c in enumerate(t["head"], 1))
        rows = "".join("<tr>" + "".join(f"<td>{inline(cell(f'{keybase}.r{r}c{j}', c))}</td>"
                                        for j, c in enumerate(rr, 1)) + "</tr>"
                       for r, rr in enumerate(t["rows"], 1))
        return f'<div class="tablewrap"><table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>'
    if "note" in b:
        return f'<p class="note">{inline(tr(f"{keybase}.note", b["note"]))}</p>'
    if "embed" in b:
        e = b["embed"]
        for key in ("src", "title", "caption"):
            if not e.get(key):
                fail(f"embed {e!r} needs '{key}'")
        src = e["src"]
        if not src.startswith("/") or not (ROOT / src.lstrip("/")).is_file():
            fail(f"embed {src!r} is not a page in this repository")
        # The page is published with the diary, so it is held to the same rule: no real film.
        check_names((ROOT / src.lstrip("/")).read_text(encoding="utf-8"), f"embed {src}")
        title = tr(f"{keybase}.title", e["title"])
        cap = tr(f"{keybase}.cap", e["caption"])
        open_it = tr("page.embed_open", PAGE_EN["page.embed_open"])
        s = html.escape(src)
        return (f'<figure class="embed"><iframe src="{s}" title="{html.escape(title)}" height="{int(e.get("height", 640))}" '
                f'loading="lazy"></iframe><figcaption>{inline(cap)} <a href="{s}">{html.escape(open_it)}</a></figcaption></figure>')
    fail(f"unknown body block {b!r}")


def figure(img, entry_file, slug, j, tr):
    path = DIARY / img["file"]
    if not path.exists():
        fail(f"{entry_file}: missing image {img['file']}")
    for key in ("alt", "caption"):
        if not img.get(key):
            fail(f"{entry_file}: image {img['file']} needs '{key}'")
    w, h = jpeg_size(path)
    cls = ' class="portrait"' if h > 1.3 * w else ''
    return (f'<figure{cls}><img src="/diary/{html.escape(img["file"])}" alt="{html.escape(tr(f"{slug}.alt{j}", img["alt"]))}" '
            f'width="{w}" height="{h}" loading="lazy" decoding="async">'
            f'<figcaption>{inline(tr(f"{slug}.cap{j}", img["caption"]))}</figcaption></figure>')


def load():
    chapters = json.loads((DIARY / "chapters.json").read_text())
    ids = [c["id"] for c in chapters]
    entries = []
    for f in sorted(ENTRIES.glob("*.json")):
        e = json.loads(f.read_text())
        for key in ("date", "chapter", "title", "body"):
            if key not in e:
                fail(f"{f.name}: missing '{key}'")
        if e["chapter"] not in ids:
            fail(f"{f.name}: unknown chapter '{e['chapter']}' (add it to chapters.json)")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", e["date"]):
            fail(f"{f.name}: date must be YYYY-MM-DD")
        e["slug"] = f.stem
        e["_file"] = f.name
        entries.append(e)
    return chapters, entries


# The page's own strings (everything outside chapters.json and the entries). English is the
# source; the Vietnamese page takes each one from diary/strings.vi.csv by the same key.
PAGE_EN = {
    "page.meta_title": "Development Diary · Fonder",
    "page.meta_description": "How Fonder, a film camera for iPhone, is being built: photos, recipes, experiments and release notes.",
    "page.title": "Building a film camera, frame by frame",
    "page.line": "I'm building Fonder because phone cameras became incredibly good while taking photos somehow became less fun.",
    "page.whole": "The whole entry",
    "page.recipe": "Recipe",
    "page.footer": "Made in Hà Nội by Trung Hai.",
    "page.embed_open": "Open it full screen",

    "front.cafe.alt1": "Lamps and pottery on a wooden ledge at night, in front of an arched glass door with a lit Christmas tree behind it.",
    "front.cafe.cap1": "A café on Christmas night. My phone, 90s Christmas.",
    "front.cafe.title": "Christmas night",
    "front.cafe.p": "This is [90s Christmas](/recipes/xmas90s/), the free recipe for the holidays that came with 1.9. The photo at the top of the page is from the same café.",
    "front.cafe.alt2": "The café from further back: round lanterns and small chandeliers glowing in a dark wooden room.",
    "front.cafe.cap2": "The same café, from further back.",

    "front.pale.p": "I made twelve new ones with more weight. Here are three of them on the same view.",
    "front.pale.cap": "Three photos of the same view, one through each recipe.",
    "front.pale.tap": "Tap a name, or the photo.",
    "front.pale.more": "What I changed",

    "front.roll.p1": "Pick a film and a roll of 12, 24 or 36. You shoot without seeing the pictures. When the roll is finished, you develop it.",
    "front.roll.p2": "This is a real one: twelve frames of Toffee Neg, shot on my phone at a lake.",
    "front.roll.go": "Develop the roll",
    "front.roll.again": "Start again",
    "front.roll.done": "Twelve frames, developed.",
    "front.roll.next": "What went wrong with a roll of 36:",
    "front.roll.alt1": "A lake and limestone hills under the edge of a thatched roof.",
    "front.roll.alt2": "A long passenger boat moored at a jetty.",
    "front.roll.alt3": "The same boat from the side, a mountain behind it.",
    "front.roll.alt4": "The bow of an orange wooden skiff on the water.",
    "front.roll.alt5": "A small boat far out on the lake, clouds over the hills.",
    "front.roll.alt6": "A white boat with red railings pulling alongside.",
    "front.roll.alt7": "A green hill across the lake, framed by thatch.",
    "front.roll.alt8": "Ripples on green water with hills at the top of the frame.",
    "front.roll.alt9": "Nothing but green water.",
    "front.roll.alt10": "Someone in a cap, from behind, taking a photo over a wooden railing.",
    "front.roll.alt11": "A wide, empty road with shops and trees in low sun.",
    "front.roll.alt12": "Yellow and blue floating tiles on the jetty.",

    "front.behind.title": "Behind the camera",
    "front.sky.alt": "A lake at the foot of a dark mountain, with bright white clouds in a deep blue sky and an amber date stamp in the corner.",
    "front.sky.cap": "A frame from my roll of Dusk. Every roll develops with Auto on.",
    "front.white.pick": "White balance",
    "front.white.name1": "Incandescent",
    "front.white.name2": "Daylight",
    "front.white.name3": "Shade",
    "front.white.alt1": "A hand-held colour chart outdoors, everything turned blue.",
    "front.white.alt2": "The same chart with neutral greys and natural colours.",
    "front.white.alt3": "The same chart, a little warmer.",
    "front.white.cap": "One photo of the chart, in three of the presets.",
    "front.glow.p": "Halation is the warm glow film gets around bright things. My first version only switched on above a level real photos almost never reached, so it did nothing. Now ordinary highlights reach it.",
    "front.glow.off": "Off",
    "front.glow.on": "On",
    "front.glow.range": "How much of the picture without halation shows",
    "front.glow.alt1": "A lit cloth banner and a bare bulb at a night food stall, without halation.",
    "front.glow.alt2": "The same banner and bulb with a soft, warm glow around the edges of the light.",
    "front.glow.cap": "Night Market 800, with halation off and on. A generated picture, not a photograph.",
    "front.eyes.pick": "Film",
    "front.eyes.none": "No film",
    "front.eyes.alt1": "My colour chart with no film on it.",
    "front.eyes.alt2": "The same chart in Memoir Chrome: quieter colours, the pink and the blue pulled back.",
    "front.eyes.alt3": "The same chart in Lost Summer Neg: the pink patch goes dusty rose and the reds lean to brick.",
    "front.eyes.cap": "My photo of the chart. Look at the pink patch.",
    "front.dial.p": "Double exposure and bracketing used to sit two taps deep in a menu. Now every way of shooting is on one dial. In a browser it felt right. On the phone it was hard to turn, so now it follows a sideways slide of your thumb.",
    "front.dial.go": "Try the dial",
    "front.dial.alt": "The mode dial open round the shutter, in the web mock: Double, BKT, Still and Roll.",
    "front.canister.title": "Every film got a canister",
    "front.canister.p": "Since 1.6 every film has a bold canister that turns in 3D on its film page, and a new film arrives in a box you open on Home.",
    "front.canister.link": "See them all on the film shelf",

    "front.notes.title": "Release notes",
    "front.two.p": "2.0 is on the App Store, with Deep match.",
    "front.nine.p": "1.1 to 1.9: Home, Half-Frame, four new films, and a roll that goes through a darkroom tank.",
    "front.nine.more": "What each update brought",
    "front.out.p": "1.0: 66 recipes on 41 films, four ways to shoot, no account and no tracking.",
    "front.out.more": "What was in the first version",

    "list.title": "Every entry",
    "list.pick": "Chapter",
    "list.all": "All {n} entries",
    "list.above": "told above",
    "about.title": "About the photographs",
    "about.p1": "The photographs are mine: taken in Fonder on my phone, or developed in Fonder from my own camera files.",
    "about.p2": "Some pictures are generated instead. Their captions say so.",
}
# Chrome that never came from the diary export: nav labels, the language toggle and the
# consent banner, following the homepage's own strings for each language.
CHROME = {
    "en": {"nav_diary": "Diary", "nav_films": "Films", "films_href": "/films/", "nav_recipes": "Recipes", "recipes_href": "/recipes/", "nav_reel": "Reel", "nav_privacy": "Privacy", "nav_terms": "Terms",
           "toggle_label": "Tiếng Việt", "toggle_href": "/vi/diary/", "toggle_lang": "vi",
           "home_href": "/", "privacy_href": "/privacy/",
           "consent_text": "This site uses Google Analytics to count visits. OK?",
           "consent_ok": "OK", "consent_no": "No thanks"},
    "vi": {"nav_diary": "Nhật ký", "nav_films": "Film", "films_href": "/vi/films/", "nav_recipes": "Công thức", "recipes_href": "/vi/recipes/", "nav_reel": "Reel", "nav_privacy": "Quyền riêng tư", "nav_terms": "Điều khoản",
           "toggle_label": "English", "toggle_href": "/diary/", "toggle_lang": "en",
           "home_href": "/vi/", "privacy_href": "/vi/privacy/",
           "consent_text": "Trang này dùng Google Analytics để đếm lượt truy cập. Đồng ý?",
           "consent_ok": "Đồng ý", "consent_no": "Không"},
}


# The date the way the app prints it on a photo: seven-segment digits, day month 'year.
SEGMENTS = {"a": "M2.4 1.1H7.6", "b": "M8.9 2.4V7.6", "c": "M8.9 10.4V15.6", "d": "M2.4 16.9H7.6",
            "e": "M1.1 10.4V15.6", "f": "M1.1 2.4V7.6", "g": "M2.4 9H7.6"}
DIGITS = dict(zip("0123456789", ("abcdef", "bc", "abged", "abgcd", "fgbc", "afgcd", "afgedc", "abc", "abcdefg", "abcdfg")))


def stamp(iso):
    y, m, d = (int(x) for x in iso.split("-"))
    x, parts = 0, []
    for char in f"{d} {m} '{y % 100}":
        if char.isdigit():
            parts.append(f'<path transform="translate({x})" d="{"".join(SEGMENTS[s] for s in DIGITS[char])}"/>')
        elif char == "'":
            parts.append(f'<path transform="translate({x})" d="M3 1V5"/>')
        x += {"'": 6, " ": 9}.get(char, 13)
    return (f'<svg class="stamp" viewBox="-1 -1 {x + 4} 20" aria-hidden="true"><g transform="skewX(-8) translate(3)">'
            f'{"".join(parts)}</g></svg>')


# How wide a photograph of the front is shown. Phones say 70vw, not 100vw, so a 3x screen takes the
# smaller file: half the data, and no difference to see on photographs with this much grain.
HERO, WIDE = "(min-width:900px) 100vw, 70vw", "(min-width:900px) 760px, 70vw"


def sources(file):
    """A picture's address, and its srcset if a small one (name-1100.jpg) lies beside it."""
    path = DIARY / file
    if not path.exists():
        fail(f"missing image {file}")
    small = path.with_name(f"{path.stem}-1100.jpg")
    src = f"/diary/{file}"
    return src, f"{src[:-4]}-1100.jpg 1100w, {src} {jpeg_size(path)[0]}w" if small.exists() else ""


def pic(file, alt, sizes=WIDE, first=False, cls=""):
    src, srcset = sources(file)
    w, h = jpeg_size(DIARY / file)
    parts = [cls and f'class="{cls}"', f'src="{src}"', srcset and f'srcset="{srcset}" sizes="{sizes}"',
             f'alt="{html.escape(alt)}" width="{w}" height="{h}"',
             'fetchpriority="high"' if first else 'loading="lazy" decoding="async"']
    return f'<img {" ".join(part for part in parts if part)}>'


def switch(pictures, group, caption, on_photo=""):
    """Photographs stacked in one frame, with a button for each: (file, alt, name, note). Without
    the script they stand one under the other, each with its name."""
    frames = "".join(f'<div class="frame{" on" if i == 0 else ""}" data-name="{html.escape(name)}">{pic(file, alt)}</div>'
                     for i, (file, alt, name, _) in enumerate(pictures))
    picks = "".join(f'<button type="button" aria-pressed="{"true" if i == 0 else "false"}">{inline(name)}'
                    f'{f" <span>{inline(note)}</span>" if note else ""}</button>' for i, (_, _, name, note) in enumerate(pictures))
    return (f'<figure class="switch" data-switch><div class="frames">{frames}{on_photo}</div>'
            f'<div class="picks" role="group" aria-label="{html.escape(group)}">{picks}</div>'
            f'<figcaption>{caption}</figcaption></figure>')


def slider(before, after, label, caption):
    """Two pictures of the same thing, each (file, alt, name), with a divider to drag between them."""
    return (f'<figure><div class="pair" data-slide>{pic(*before[:2])}{pic(*after[:2], cls="after")}'
            f'<span class="tag">{inline(before[2])}</span><span class="tag right">{inline(after[2])}</span>'
            f'<input type="range" min="0" max="100" value="50" aria-label="{html.escape(label)}"></div>'
            f'<figcaption>{caption}</figcaption></figure>')


def more(label, inside):
    return f'<details class="more"><summary>{label}</summary><div class="whole">{inside}</div></details>'


def render(chapters, entries, lang, vi):
    tr = make_tr(lang, vi)
    ch = CHROME[lang]
    home = "" if lang == "en" else "/vi"
    self_href = f"{home}/diary/"
    by_slug = {e["slug"]: e for e in entries}
    plain = lambda key: tr(key, PAGE_EN[key])
    t = lambda key: inline(plain(key))
    attr = lambda key: html.escape(plain(key))

    def date(iso):
        return f'<p class="date"><time datetime="{iso}">{(nice_date if lang == "en" else nice_date_vi)(iso)}</time></p>'

    def title(slug):
        return inline(tr(f"{slug}.title", by_slug[slug]["title"]))

    def heading(slug, level):
        return f'{date(by_slug[slug]["date"])}<h{level}><a href="#{slug}">{title(slug)}</a></h{level}>'

    def words(slug, start=1, embeds=True):
        return "".join(block(b, f"{slug}.p{j}", tr) for j, b in enumerate(by_slug[slug]["body"], 1)
                       if j >= start and (embeds or not (isinstance(b, dict) and "embed" in b)))

    def figures(slug, count=None):
        e = by_slug[slug]
        return "".join(figure(img, e["_file"], slug, j, tr) for j, img in enumerate(e.get("images", [])[:count], 1))

    def story(slug, media, text):
        return f'<article class="story" id="{slug}">{media}<div class="words">{heading(slug, 3)}{text}</div></article>'

    def version(slug, key):
        return (f'<article id="{slug}">{heading(slug, 3)}<p>{t(f"front.{key}.p")}</p>'
                f'{more(t(f"front.{key}.more"), words(slug) + figures(slug))}</article>')

    # The three night views are the entry's own pictures; their captions read "Name: what it does".
    nights = []
    for j, img in enumerate(by_slug[PALE]["images"][1:4], 2):
        name, note = tr(f"{PALE}.cap{j}", img["caption"]).split(": ", 1)
        nights.append((img["file"], tr(f"{PALE}.alt{j}", img["alt"]), name, note[0].upper() + note[1:]))
    frames = "".join(f'<li style="--i:{i}">{pic(f"img/front/roll-{i:02d}.jpg", plain(f"front.roll.alt{i}"))}'
                     f'<span aria-hidden="true">{i}</span></li>' for i in range(1, 13))
    white = [(f"img/front/wb-{name}.jpg", plain(f"front.white.alt{i}"), plain(f"front.white.name{i}"), "")
             for i, name in enumerate(("incandescent", "daylight", "shade"), 1)]
    eyes = [("img/front/chart-no-film.jpg", plain("front.eyes.alt1"), plain("front.eyes.none"), ""),
            ("img/front/chart-memoir-chrome.jpg", plain("front.eyes.alt2"), "Memoir Chrome", ""),
            ("img/front/chart-lost-summer.jpg", plain("front.eyes.alt3"), "Lost Summer Neg", "")]
    glow = [(f"img/front/glow-{key}.jpg", plain(f"front.glow.alt{i}"), plain(f"front.glow.{key}"))
            for i, key in enumerate(("off", "on"), 1)]
    j, dial = next((j, b["embed"]) for j, b in enumerate(by_slug[DIAL]["body"], 1) if isinstance(b, dict) and "embed" in b)
    check_names((ROOT / dial["src"].lstrip("/")).read_text(encoding="utf-8"), f"embed {dial['src']}")
    dial_figure = (f'<figure class="dial">{pic("img/front/dial.jpg", plain("front.dial.alt"))}'
                   f'<p><button type="button" class="solid" data-demo="{dial["src"]}" data-height="{int(dial["height"])}" '
                   f'data-title="{html.escape(tr(f"{DIAL}.p{j}.title", dial["title"]))}">{t("front.dial.go")}</button></p>'
                   f'<figcaption>{inline(tr(f"{DIAL}.p{j}.cap", dial["caption"]))} <a href="{dial["src"]}">{t("page.embed_open")}</a></figcaption></figure>')
    canisters = "".join(f'<li><a href="{home}/films/{film}/"><img src="/img/films/{film}.webp" alt="{name}" width="320" height="320" '
                        f'loading="lazy" decoding="async"></a></li>' for film, name in CANISTERS)

    # Every entry, newest month first. One told above is a link up to its story; the others open in place.
    months = {}
    for e in sorted(entries, key=lambda e: (e["date"], e["_file"]), reverse=True):
        slug = e["slug"]
        thumb = DIARY / f"img/thumb/{slug}.jpg"
        small = (f'<img src="/diary/img/thumb/{slug}.jpg" alt="" width="264" height="176" loading="lazy" decoding="async">'
                 if thumb.exists() else "")
        day = f'<time datetime="{e["date"]}">{short_day(e["date"], lang)}</time>'
        row = (f'<a class="row" href="#{slug}">{day}<span class="name">{title(slug)} <small>{t("list.above")}</small></span>{small}</a>'
               if slug in TOLD else
               f'<details id="{slug}"><summary class="row">{day}<span class="name">{title(slug)}</span>{small}</summary>'
               f'<div class="whole">{words(slug)}{figures(slug)}</div></details>')
        months.setdefault(tuple(int(x) for x in e["date"].split("-")[:2]), []).append(f'<li data-chapter="{e["chapter"]}">{row}</li>')
    listed = "".join(f'<section class="month"><h3>{month_name(y, m, lang)}</h3><ul>{"".join(rows)}</ul></section>'
                     for (y, m), rows in months.items())
    options = "".join(f'<option value="{c["id"]}">{html.escape(tr("chapter.%s.title" % c["id"], c["title"]))} '
                      f'({sum(e["chapter"] == c["id"] for e in entries)})</option>' for c in chapters)
    marks = "".join(f'<span class="mark" id="{c["id"]}"></span>' for c in chapters)

    hero, hero_set = sources("img/front/cafe-lamps.jpg")
    share = "/diary/img/front/share.jpg"
    share_w, share_h = jpeg_size(ROOT / share.lstrip("/"))
    vn_preload = ('\n<link rel="preload" href="/fonts/be-vietnam-pro-400-vietnamese.woff2" as="font" type="font/woff2" crossorigin>'
                  if lang == "vi" else "")
    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{attr("page.meta_title")}</title>
<meta name="description" content="{attr("page.meta_description")}">
<link rel="canonical" href="https://fondercam.online{self_href}">
<link rel="alternate" hreflang="en" href="https://fondercam.online/diary/">
<link rel="alternate" hreflang="vi" href="https://fondercam.online/vi/diary/">
<link rel="alternate" hreflang="x-default" href="https://fondercam.online/diary/">
<meta property="og:title" content="{attr("page.meta_title")}">
<meta property="og:description" content="{attr("page.meta_description")}">
<meta property="og:image" content="https://fondercam.online{share}">
<meta property="og:image:width" content="{share_w}">
<meta property="og:image:height" content="{share_h}">
<meta property="og:url" content="https://fondercam.online{self_href}">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="/icon.png?v=2">
<link rel="apple-touch-icon" href="/apple-touch-icon.png?v=2">
{APP_BANNER_HEAD}
<script>document.documentElement.classList.add('js')</script>
<link rel="preload" as="image" href="{hero}" imagesrcset="{hero_set}" imagesizes="{HERO}">
<link rel="preload" href="/fonts/bricolage-grotesque-700-opsz72-latin.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/fonts/be-vietnam-pro-400-latin.woff2" as="font" type="font/woff2" crossorigin>{vn_preload}
<link rel="stylesheet" href="/diary/diary.css?v=4">
<script defer src="/home/consent.js"></script>
<script defer src="/diary/diary.js?v=1"></script>
</head>
<body>
{app_banner_html(banner_strings(lang))}
<header class="site-nav">
  <a class="brand" href="{ch["home_href"]}"><img src="/icon.png" width="28" height="28" alt="" aria-hidden="true"><span class="brand-word">Fonder</span></a>
  <nav><a href="{ch["recipes_href"]}">{html.escape(ch["nav_recipes"])}</a><a href="{ch["films_href"]}">{html.escape(ch["nav_films"])}</a><a href="{self_href}" aria-current="page">{html.escape(ch["nav_diary"])}</a><a class="nav-reel" href="/reel/">{html.escape(ch["nav_reel"])}</a><a href="{ch["toggle_href"]}" hreflang="{ch["toggle_lang"]}" lang="{ch["toggle_lang"]}"><span class="lang-long">{html.escape(ch["toggle_label"])}</span><span class="lang-short" aria-hidden="true">{ch["toggle_lang"].upper()}</span></a></nav>
</header>
<main>

<section class="hero">
  <figure>{pic("img/front/cafe-lamps.jpg", plain("front.cafe.alt1"), HERO, first=True)}{stamp("2026-12-25")}</figure>
  <div class="wrap">
    <p class="under">{t("front.cafe.cap1")}</p>
    <h1>{t("page.title")}</h1>
    <p class="line">{t("page.line")}</p>
  </div>
</section>

<section class="wrap spread" id="christmas-night">
  <div class="words">{date("2026-12-25")}<h2>{t("front.cafe.title")}</h2><p>{t("front.cafe.p")}</p></div>
  <figure><div class="frames">{pic("img/front/cafe-lanterns.jpg", plain("front.cafe.alt2"))}{stamp("2026-12-25")}</div><figcaption>{t("front.cafe.cap2")}</figcaption></figure>
</section>

<section class="wrap spread" id="{PALE}">
  <div class="words">{heading(PALE, 2)}{block(by_slug[PALE]["body"][0], f"{PALE}.p1", tr)}<p>{t("front.pale.p")}</p></div>
  {switch(nights, plain("page.recipe"), f'{t("front.pale.cap")} <span class="tap">{t("front.pale.tap")}</span>')}
  {more(t("front.pale.more"), words(PALE, start=2) + figures(PALE, count=1))}
</section>

<section class="roll" id="{ROLL}" data-roll>
  <div class="wrap">
    <div class="words">{heading(ROLL, 2)}<p>{t("front.roll.p1")}</p><p>{t("front.roll.p2")}</p></div>
    <ol class="strip">{frames}</ol>
    <div class="go"><button type="button" class="solid" data-again="{attr("front.roll.again")}" data-done="{attr("front.roll.done")}">{t("front.roll.go")}</button><p role="status"></p></div>
    <div class="onward"><p>{t("front.roll.next")} <a href="#{REWIND}">{title(REWIND)}</a></p>{more(t("page.whole"), words(ROLL) + figures(ROLL))}</div>
  </div>
</section>

<section class="wrap behind" id="behind-the-camera">
  <h2>{t("front.behind.title")}</h2>
  <div class="stories">
  {story(SKY, f'<figure>{pic("img/front/sky.jpg", plain("front.sky.alt"))}<figcaption>{t("front.sky.cap")}</figcaption></figure>', words(SKY))}
  {story(WHITE, switch(white, plain("front.white.pick"), t("front.white.cap")), words(WHITE))}
  {story(GLOW, slider(*glow, plain("front.glow.range"), t("front.glow.cap")), f'<p>{t("front.glow.p")}</p>{more(t("page.whole"), words(GLOW) + figures(GLOW))}')}
  {story(EYES, switch(eyes, plain("front.eyes.pick"), t("front.eyes.cap")), words(EYES))}
  {story(DIAL, dial_figure, f'<p>{t("front.dial.p")}</p>{more(t("page.whole"), words(DIAL, embeds=False))}')}
  <article class="story" id="canisters"><ul class="cans">{canisters}</ul><div class="words"><h3>{t("front.canister.title")}</h3><p>{t("front.canister.p")}</p><p><a href="{home}/films/">{t("front.canister.link")}</a></p></div></article>
  </div>
</section>

<div class="paper">
<section class="wrap ledger" id="release-notes">
  <h2>{t("front.notes.title")}</h2>
  <div class="versions">
    <article>{date("2026-12-28")}<h3>Fonder 2.0</h3><p>{t("front.two.p")}</p></article>
    {version(NINE, "nine")}
    {version(OUT, "out")}
  </div>
</section>
<section class="wrap ledger list" id="archive">{marks}
  <div class="side"><h2>{t("list.title")}</h2>
  <p class="filter"><label for="chapter">{t("list.pick")}</label><select id="chapter"><option value="">{html.escape(plain("list.all").replace("{n}", str(len(entries))))}</option>{options}</select></p></div>
  <div class="months">{listed}</div>
</section>
<section class="wrap about"><details><summary>{t("about.title")}</summary><p>{t("about.p1")}</p><p>{t("about.p2")}</p></details></section>
</div>

</main>
<footer class="site-footer">
  <p>{attr("page.footer")}</p>
  <nav><a href="{self_href}">{html.escape(ch["nav_diary"])}</a><a href="{ch["privacy_href"]}">{html.escape(ch["nav_privacy"])}</a><a href="/terms/">{html.escape(ch["nav_terms"])}</a></nav>
</footer>
<div class="consent-bar" hidden>
  <p>{html.escape(ch["consent_text"])}</p>
  <button class="consent-yes" type="button">{html.escape(ch["consent_ok"])}</button>
  <button class="consent-no" type="button">{html.escape(ch["consent_no"])}</button>
</div>
</body>
</html>
"""


def check_names(page, where):
    """Whole words only, as the recipes page checks (never 'across'/'portraits')."""
    low = page.lower()
    for name in FORBIDDEN:
        if re.search(r"(?<![a-z0-9])" + re.escape(name) + r"(?![a-z0-9])", low):
            fail(f"{where} names a real film or simulation ({name!r})")
    camera = CAMERA.search(page)
    if camera:
        fail(f"{where} names a camera or one of its files ({camera.group()!r})")


def build():
    """Both pages, by the path they are written to."""
    chapters, entries = load()
    vi = load_vi_strings()
    pages = {}
    for lang, rel in (("en", "diary/index.html"), ("vi", "vi/diary/index.html")):
        pages[rel] = render(chapters, entries, lang, vi)
        check_names(pages[rel], rel)
    return pages


def main():
    for rel, page in build().items():
        out = ROOT / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(page, encoding="utf-8")
        print(f"wrote {rel}")
    drafts = waiting()
    if drafts:
        print(f"{len(drafts)} Vietnamese strings are drafts waiting for the owner (empty your_vietnamese in diary/strings.vi.csv)")


if __name__ == "__main__":
    main()
