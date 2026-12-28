#!/usr/bin/env python3
"""Build one page per shipped recipe and per film, in English and Vietnamese, plus sitemap.xml
and robots.txt, from the same catalogue the recipes page is built from.

  recipes/<recipe id>/index.html   vi/recipes/<recipe id>/index.html
  films/<film id>/index.html       vi/films/<film id>/index.html
  films/index.html                 vi/films/index.html          (the film shelf: every film)
  sitemap.xml, robots.txt

Usage (from the repository root):
  python3 tools/build_pages.py           # write every page, the sitemap and robots.txt
  python3 tools/build_pages.py --check   # verify they are all current, and nothing stale is left
  python3 tools/build_pages.py --sync    # first copy each film's canister from the filmcam repo

--sync reads the app's own canister artwork (App/Resources/FilmIcons/<film id>.png in the filmcam
repo, the same place tools/build_recipes.py --sync reads from) and writes img/films/<film id>.webp
with cwebp, which keeps the transparency and drops all metadata. Build and --check need only this
repository.

Every fact on a page comes from recipes/data/: catalogue.json (names, films, descriptions,
guidance, grain, palettes), catalogue.vi.json (the app's own Vietnamese for those),
occasions.csv (occasion lines and the short descriptions). Labels written for these pages
live in recipes/data/pages.vi.csv: English source and Vietnamese, each row marked draft
until the owner reviews it. Standard library only.
"""
import csv
import shutil
import subprocess
import json
import re
import sys
from pathlib import Path

from build_home import APP_BANNER_HEAD, BuildError, app_banner_html, banner_strings, load_occasions
from build_recipes import (PAGE_CHROME, by_id, cfg_filmcam, check_names, incoming_tag, sample_of, say_date, check_page, esc, grain_personality, image_dims,
                           load_catalogue_vi, load_data, load_vi_strings, make_tr, swatches_html)

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://fondercam.online"
PAGE_STRINGS = ROOT / "recipes/data/pages.vi.csv"
SITEMAP = ROOT / "sitemap.xml"
ROBOTS = ROOT / "robots.txt"
SCENE_WIDTHS = (1080, 2160)
SCENE_SIZES = "(min-width:1112px) 1080px, calc(100vw - 32px)"
CARD_SIZES = "(min-width:1112px) 304px, (min-width:680px) 44vw, calc(100vw - 64px)"
# The App Store link with its own campaign token, so these pages' downloads show apart in App Analytics.
APPSTORE = "https://apps.apple.com/app/apple-store/id6836679617?pt=129830809&ct=site-pages&mt=8"
# Hand-made pages the sitemap lists beside the generated ones: (English path, Vietnamese path or None).
STATIC_PAGES = [("/", "/vi/"), ("/recipes/", "/vi/recipes/"), ("/diary/", "/vi/diary/"),
                ("/daisycam/", "/vi/daisycam/"),
                ("/reel/", None), ("/support/", "/vi/support/"), ("/privacy/", "/vi/privacy/"), ("/terms/", None)]
META_MAX = 158
CANISTERS = ROOT / "img/films"
CWEBP = shutil.which("cwebp") or "/opt/homebrew/bin/cwebp"


def sync_canisters(argv, films):
    """Each film's canister, from the app's bundle to img/films/<id>.webp."""
    src = cfg_filmcam(argv) / "App/Resources/FilmIcons"
    if not src.is_dir():
        raise BuildError(f"no canister artwork at {src} (config.json `filmcam` or --filmcam PATH)")
    CANISTERS.mkdir(parents=True, exist_ok=True)
    for fid in films:
        png = src / f"{fid}.png"
        if not png.exists():
            raise BuildError(f"the app has no canister for film {fid!r} ({png})")
        subprocess.run([CWEBP, "-quiet", "-q", "86", "-alpha_q", "100", "-m", "6", "-metadata", "none",
                        str(png), "-o", str(CANISTERS / f"{fid}.webp")], check=True)


def webp_size(path):
    """(width, height) of a WebP, from its VP8X, VP8L or VP8 header."""
    b = path.read_bytes()[:30]
    if b[:4] != b"RIFF" or b[8:12] != b"WEBP":
        raise BuildError(f"{path.relative_to(ROOT)} is not a WebP")
    kind = b[12:16]
    if kind == b"VP8X":
        return 1 + int.from_bytes(b[24:27], "little"), 1 + int.from_bytes(b[27:30], "little")
    if kind == b"VP8L":
        bits = int.from_bytes(b[21:25], "little")
        return 1 + (bits & 0x3FFF), 1 + ((bits >> 14) & 0x3FFF)
    return int.from_bytes(b[26:28], "little") & 0x3FFF, int.from_bytes(b[28:30], "little") & 0x3FFF


# The film pages' 3D canister (recipes/film3d.js), baked per film by tools/build_canister3d.py.
FILM3D_MODULE = "/recipes/film3d.js?v=2"
SHELF_MODULE = "/recipes/shelf.js?v=4"


def canister_html(fid, name, pt):
    path = CANISTERS / f"{fid}.webp"
    if not path.exists():
        raise BuildError(f"{path.relative_to(ROOT)} is missing; run python3 tools/build_pages.py --sync")
    w, h = webp_size(path)
    # The wrapper holds recipes/film3d.js's canvas over the image when the 3D canister runs.
    return (f'<div class="film-canister-wrap"><img class="film-canister" src="/img/films/{esc(fid)}.webp" '
            f'width="{w}" height="{h}" alt="{esc(pt("page.film.canister_alt", film=name))}" decoding="async" '
            f'data-film="{esc(fid)}"></div>')


def load_page_strings():
    """recipes/data/pages.vi.csv: key -> (english, vietnamese)."""
    if not PAGE_STRINGS.exists():
        raise BuildError(f"{PAGE_STRINGS.relative_to(ROOT)} is missing")
    with PAGE_STRINGS.open(encoding="utf-8-sig", newline="") as f:
        return {r["key"]: (r["en"], r["vi"]) for r in csv.DictReader(f)}


def make_pt(lang, rows):
    """pt(key, **values): this page's own label in the page's language, with {name}-style values filled in."""
    def pt(key, **values):
        if key not in rows:
            raise BuildError(f"recipes/data/pages.vi.csv is missing key {key!r}")
        text = rows[key][0 if lang == "en" else 1]
        for k, v in values.items():
            text = text.replace("{" + k + "}", v)
        return text
    return pt


def clip(text, limit=META_MAX):
    """A meta description that ends on a whole word."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    cut = text[:limit - 1].rsplit(" ", 1)[0].rstrip(",;:—–-")
    return cut + "…"


def prefix(lang):
    return "" if lang == "en" else "/vi"


def films_of(data):
    """Each film the shipped recipes stand on, in catalogue order, with its recipes."""
    films = {}
    for r in data["recipes"]:
        f = films.setdefault(r["film"]["id"], {**r["film"], "recipes": []})
        f["recipes"].append(r)
    return films


# ---------------------------------------------------------------------------- page parts

def head(lang, title, description, path_en, path_vi, image, ld, module=None):
    self_path = path_en if lang == "en" else path_vi
    vn_preload = ('\n<link rel="preload" href="/fonts/be-vietnam-pro-400-vietnamese.woff2" as="font" type="font/woff2" crossorigin>'
                  if lang == "vi" else "")
    body = json.dumps(ld, ensure_ascii=False, indent=2).replace("</", "<\\/")
    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{SITE}{self_path}">
<link rel="alternate" hreflang="en" href="{SITE}{path_en}">
<link rel="alternate" hreflang="vi" href="{SITE}{path_vi}">
<link rel="alternate" hreflang="x-default" href="{SITE}{path_en}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:image" content="{SITE}{image}">
<link rel="icon" href="/icon.png?v=2">
<link rel="apple-touch-icon" href="/apple-touch-icon.png?v=2">
{APP_BANNER_HEAD}
<link rel="preload" href="/fonts/bricolage-grotesque-700-opsz72-latin.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/fonts/be-vietnam-pro-400-latin.woff2" as="font" type="font/woff2" crossorigin>{vn_preload}
<link rel="stylesheet" href="/home/home.css?v=5">
<link rel="stylesheet" href="/recipes/recipes.css?v=5">
<link rel="stylesheet" href="/recipes/page.css?v=6">
<script defer src="/recipes/recipes.js"></script>
<script defer src="/home/consent.js"></script>{f'{chr(10)}<script type="module" src="{module}"></script>' if module else ""}
<script type="application/ld+json">
{body}
</script>
</head>"""


def chrome_top(lang, tr, alt_path):
    ch = PAGE_CHROME[lang]
    other = PAGE_CHROME["vi" if lang == "en" else "en"]
    return f"""<body>
{app_banner_html(banner_strings(lang))}
<header class="site-nav">
  <a class="brand" href="{ch["home"]}"><img src="/img/home/brand-56.png" width="28" height="28" alt="" aria-hidden="true"><span class="brand-word">Fonder</span></a>
  <nav><a href="{ch["self"]}">{esc(tr("nav.recipes", "Recipes"))}</a><a href="{prefix(lang)}/films/">{esc(tr("nav.films", "Films"))}</a><a href="{ch["diary"]}">{esc(tr("nav.diary", "Diary"))}</a><a class="nav-reel" href="/reel/">{esc(tr("nav.reel", "Reel"))}</a><a href="{alt_path}" hreflang="{ch["toggle_lang"]}" lang="{ch["toggle_lang"]}"><span class="lang-long">{esc(ch["toggle_label"])}</span><span class="lang-short" aria-hidden="true">{ch["toggle_lang"].upper()}</span></a></nav>
</header>"""


def chrome_bottom(lang, tr):
    ch = PAGE_CHROME[lang]
    return f"""
<footer class="site-footer">
  <p>{esc(tr("footer.line", "Made in Hà Nội by Trung Hai. Every picture on this page is rendered through Fonder. The recipe samples are illustrations; the rest are the owner's own frames."))}</p>
  <nav><a href="{ch["home"]}">{esc(tr("nav.home", "Home"))}</a><a href="{ch["self"]}">{esc(tr("nav.recipes", "Recipes"))}</a><a href="{ch["diary"]}">{esc(tr("nav.diary", "Diary"))}</a><a href="/reel/">{esc(tr("nav.reel", "Reel"))}</a><a href="{ch["privacy_href"]}">{esc(ch["privacy"])}</a><a href="/terms/">{esc(ch["terms"])}</a></nav>
</footer>
<div class="consent-bar" hidden>
  <p>{esc(tr("consent.text", "This site uses Google Analytics to count visits. OK?"))}</p>
  <button class="consent-yes" type="button">{esc(tr("consent.ok", "OK"))}</button>
  <button class="consent-no" type="button">{esc(tr("consent.no", "No thanks"))}</button>
</div>
</body>
</html>
"""


def crumbs_html(lang, tr, pt, last, mid=None):
    """Home / mid / last; mid, a (label, href), is the recipes index unless a page says otherwise."""
    ch = PAGE_CHROME[lang]
    label, href = mid or (tr("nav.recipes", "Recipes"), ch["self"])
    return (f'<nav class="crumbs" aria-label="{esc(pt("page.crumbs"))}"><a href="{ch["home"]}">{esc(tr("nav.home", "Home"))}</a>'
            f' / <a href="{href}">{esc(label)}</a> / <span aria-current="page">{esc(last)}</span></nav>')


def crumbs_ld(lang, tr, last, path, mid=None):
    ch = PAGE_CHROME[lang]
    items = [(tr("nav.home", "Home"), ch["home"]), mid or (tr("nav.recipes", "Recipes"), ch["self"]), (last, path)]
    return {"@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": n, "item": SITE + p}
                                for i, (n, p) in enumerate(items)]}


def cta_html(lang, text):
    alt = json.loads((ROOT / f"home/strings.{lang}.json").read_text(encoding="utf-8"))["action_appstore_alt"]
    return f"""
  <section class="chapter rc-cta" data-chapter="page_cta">
    <div class="wrap">
      <p class="lead">{esc(text)}</p>
      <p><a class="badge" href="{esc(APPSTORE)}" rel="noopener" target="_blank"><img src="/img/home/app-store-badge.svg" width="156" height="52" alt="{esc(alt)}"></a></p>
    </div>
  </section>"""


def card_html(r, lang, dims, occasions, tr, cat_vi):
    """A small linked card for another recipe: its sample, name, film and occasion line."""
    w, h = dims[f"samples/{sample_of(r)}.jpg"]
    occ = occasions.get(r["id"], {}).get("occasion_vi" if lang == "vi" else "occasion_en", "")
    occ_line = f'<p class="card-occasion">{esc(occ)}</p>' if occ else ""
    tag = incoming_tag(r, lang, tr("catalogue.incoming", "Coming soon"), tr("catalogue.incoming_on", "Coming {date}"))
    occ_line = (f'<p class="card-tag">{esc(tag)}</p>' if tag else "") + occ_line
    alt = tr("catalogue.alt_template", "Sample image developed with {name}").replace("{name}", r.get("lender_name") or r["name"])
    return f"""<article class="recipe-card">
        <a class="card-link" href="{prefix(lang)}/recipes/{esc(r['id'])}/"><img src="/img/recipes/samples/{esc(sample_of(r))}.jpg" width="{w}" height="{h}"
          sizes="{CARD_SIZES}" alt="{esc(alt)}" loading="lazy" decoding="async"></a>
        <div class="card-body">
          {occ_line}<h3><a href="{prefix(lang)}/recipes/{esc(r['id'])}/">{esc(r['name'])}</a></h3>
          <p class="card-film">{esc(r['film']['name'])}{swatches_html(r['film']['palette'])}</p>
        </div></article>"""


def scene_compare(slug, name, dims, tr, pt):
    """The shared scene frame with no recipe against the same frame with this one: real renders, never CSS."""
    if f"scene/{slug}-{SCENE_WIDTHS[0]}.jpg" not in dims:
        return ""
    w, h = dims[f"scene/no-look-{SCENE_WIDTHS[-1]}.jpg"]

    def img(s, cls, alt):
        srcset = ", ".join(f"/img/recipes/scene/{s}-{v}.jpg {v}w" for v in SCENE_WIDTHS)
        a = 'alt="" aria-hidden="true"' if alt is None else f'alt="{esc(alt)}"'
        return (f'<img class="{cls}" src="/img/recipes/scene/{s}-{SCENE_WIDTHS[0]}.jpg" srcset="{srcset}" '
                f'sizes="{SCENE_SIZES}" width="{w}" height="{h}" {a} loading="lazy" decoding="async">')
    title = pt("page.recipe.compare_title", name=name)
    return f"""
  <section class="chapter page-compare" data-chapter="page_compare">
    <div class="wrap">
      <h2>{esc(title)}</h2>
      <p class="lead">{esc(pt("page.recipe.compare_lead", name=name))}</p>
      <div class="compare" style="aspect-ratio:{w}/{h}">{img("no-look", "compare-before", None)}{img(slug, "compare-after", title)}<label class="compare-label"><span class="sr-only">{esc(title)}</span><input type="range" min="0" max="100" value="50" aria-label="{esc(title)}"></label><span class="compare-tag before">{esc(tr("scene.chip_none", "No recipe"))}</span><span class="compare-tag after">{esc(name)}</span></div>
    </div>
  </section>"""


# ---------------------------------------------------------------------------- pages

def recipe_page(r, data, films, lang, dims, occasions, tr, pt, cat_vi):
    rid, name, film = r["id"], r["name"], r["film"]
    path_en, path_vi = f"/recipes/{rid}/", f"/vi/recipes/{rid}/"
    occ_row = occasions.get(rid, {})
    if lang == "vi":
        look = cat_vi["looks"].get(rid, {})
        if not look.get("description") or not look.get("guidance"):
            raise BuildError(f"catalogue.vi.json is missing description/guidance for {rid!r}")
        film_line = cat_vi["films"].get(film["id"])
        if not film_line:
            raise BuildError(f"catalogue.vi.json is missing the film line for {film['id']!r}")
        desc, guidance = look["description"], look["guidance"]
        occ, short = occ_row.get("occasion_vi", ""), occ_row.get("simpler_description_vi", "")
    else:
        desc, guidance, film_line = r["description"], r["guidance"], film["line"]
        occ, short = occ_row.get("occasion_en", ""), occ_row.get("simpler_description_en", "")
    title = pt("page.recipe.title", name=name)
    meta = clip(pt("page.recipe.meta", name=name, film=film["name"], text=short or desc))
    w, h = dims[f"samples/{sample_of(r)}.jpg"]
    amount, word = grain_personality(r["grain"], tr)
    lender = r.get("lender_name")
    alt = tr("catalogue.alt_template", "Sample image developed with {name}").replace("{name}", lender or name)
    note = (pt("page.recipe.borrowed_note", name=name, lender=lender) if lender
            else pt("page.recipe.sample_note", name=name))
    tag = incoming_tag(r, lang, tr("catalogue.incoming", "Coming soon"), tr("catalogue.incoming_on", "Coming {date}"))
    kind = pt("page.recipe.kind") + (f" · {tag}" if tag else "")
    if "incoming" in r:
        cta = (pt("page.cta.incoming_on", name=name, date=say_date(r["incoming"], lang)) if r["incoming"]
               else pt("page.cta.incoming", name=name))
    else:
        cta = pt("page.cta.recipe", name=name)
    others = [x for x in films[film["id"]]["recipes"] if x["id"] != rid]
    others_html = (f"""
  <section class="chapter page-related" data-chapter="page_related">
    <div class="wrap">
      <h2>{esc(pt("page.recipe.same_film", film=film["name"]))}</h2>
      <div class="cards">{"".join(card_html(x, lang, dims, occasions, tr, cat_vi) for x in others)}</div>
    </div>
  </section>""" if others else "")
    film_href = f"{prefix(lang)}/films/{film['id']}/"
    ld = [crumbs_ld(lang, tr, name, path_en if lang == "en" else path_vi)]
    return f"""{head(lang, title, meta, path_en, path_vi, f"/img/recipes/samples/{sample_of(r)}.jpg", ld)}
{chrome_top(lang, tr, path_vi if lang == "en" else path_en)}
<main>
  <section class="chapter page-main" data-chapter="page_recipe">
    <div class="wrap">
      {crumbs_html(lang, tr, pt, name)}
      <article class="feature">
        <img src="/img/recipes/samples/{esc(sample_of(r))}.jpg" width="{w}" height="{h}" alt="{esc(alt)}" decoding="async">
        <div class="feature-body">
          <p class="feature-kind">{esc(kind)}</p>
          <h1>{esc(name)}</h1>
          {f'<p class="feature-occ">{esc(occ)}</p>' if occ else ""}
          <p class="feature-intro">{esc(desc)}</p>
          <p class="feature-best"><b>{esc(pt("page.recipe.film"))}</b> — <a href="{film_href}">{esc(film["name"])}</a>{swatches_html(film["palette"])}</p>
          <p class="feature-best">{esc(film_line)}</p>
          <p class="feature-when"><b>{esc(amount)}</b> — {esc(word)}</p>
          <p class="feature-when"><b>{esc(pt("page.recipe.when"))}</b> — {esc(guidance)}</p>
          <p class="note">{esc(note)}</p>
          <p class="feature-links"><a href="{PAGE_CHROME[lang]["self"]}#rc4">{esc(pt("page.all_recipes"))}</a></p>
        </div>
      </article>
    </div>
  </section>{scene_compare(rid, name, dims, tr, pt) if r.get("scene") else ""}{others_html}{cta_html(lang, cta)}
</main>{chrome_bottom(lang, tr)}"""


def film_cta(f, lang, pt):
    """The closing line: a film that is out is one of Fonder's films; one whose every recipe is still
    coming arrives in the next update, or on its drop's date when every one of them is a dated drop."""
    if not all("incoming" in r for r in f["recipes"]):
        return pt("page.cta.film", film=f["name"])
    dates = [r["incoming"] for r in f["recipes"]]
    if all(dates):
        return pt("page.cta.incoming_on", name=f["name"], date=say_date(min(dates), lang))
    return pt("page.cta.incoming", name=f["name"])


def film_page(f, lang, dims, occasions, tr, pt, cat_vi):
    fid, name = f["id"], f["name"]
    path_en, path_vi = f"/films/{fid}/", f"/vi/films/{fid}/"
    line = cat_vi["films"].get(fid) if lang == "vi" else f["line"]
    if not line:
        raise BuildError(f"catalogue.vi.json is missing the film line for {fid!r}")
    title = pt("page.film.title", film=name)
    meta = clip(pt("page.film.meta", film=name, text=line))
    shelf = (pt("page.films.crumb"), f"{prefix(lang)}/films/")
    ld = [crumbs_ld(lang, tr, name, path_en if lang == "en" else path_vi, shelf)]
    first = sample_of(f["recipes"][0])
    # A film whose every recipe is still coming is itself coming: say so where it is named.
    coming = all("incoming" in r for r in f["recipes"])
    kind = pt("page.film.kind") + (f' · {tr("catalogue.incoming", "Coming soon")}' if coming else "")
    return f"""{head(lang, title, meta, path_en, path_vi, f"/img/recipes/samples/{first}.jpg", ld, FILM3D_MODULE)}
{chrome_top(lang, tr, path_vi if lang == "en" else path_en)}
<main>
  <section class="chapter page-main" data-chapter="page_film">
    <div class="wrap">
      {crumbs_html(lang, tr, pt, name, shelf)}
      <div class="film-hero">
        {canister_html(fid, name, pt)}
        <div class="film-text">
          <p class="kicker">{esc(kind)}</p>
          <h1>{esc(name)}</h1>
          <p class="lead">{esc(line)}</p>
          <p class="film-palette">{swatches_html(f["palette"])}<span>{esc(pt("page.film.palette"))}</span></p>
        </div>
      </div>
    </div>
  </section>
  <section class="chapter page-related" data-chapter="page_related">
    <div class="wrap">
      <h2>{esc(pt("page.film.recipes", film=name))}</h2>
      <div class="cards">{"".join(card_html(r, lang, dims, occasions, tr, cat_vi) for r in f["recipes"])}</div>
    </div>
  </section>{cta_html(lang, film_cta(f, lang, pt))}
</main>{chrome_bottom(lang, tr)}"""


def shelf_page(films, lang, tr, pt, cat_vi):
    """/films/: every film's canister on a wooden shelf, each a link to its page. With motion and WebGL2,
    recipes/shelf.js turns a click into the canister coming off the shelf in 3D, with its line and
    recipes beside it; the JSON block below is what that panel shows."""
    path_en, path_vi = "/films/", "/vi/films/"
    count = str(len(films))
    title, h1 = pt("page.films.title"), pt("page.films.h1")
    meta = clip(pt("page.films.meta", count=count))
    ld = [crumbs_ld(lang, tr, pt("page.films.crumb"), path_en if lang == "en" else path_vi)]
    soon = tr("catalogue.incoming", "Coming soon")
    items, data = [], {}
    for i, f in enumerate(films.values()):
        fid, name = f["id"], f["name"]
        coming = all("incoming" in r for r in f["recipes"])
        tag = f'<span class="shelf-tag">{esc(soon)}</span>' if coming else ""
        lazy = "" if i < 14 else ' loading="lazy"'
        items.append(f'<li><a class="shelf-can" href="{prefix(lang)}/films/{esc(fid)}/" data-film="{esc(fid)}">'
                     f'<img class="shelf-img" src="/img/films/{esc(fid)}.webp" width="320" height="320" alt=""{lazy} decoding="async">'
                     f'<span class="shelf-name">{esc(name)}</span>{tag}</a></li>')
        line = cat_vi["films"].get(fid) if lang == "vi" else f["line"]
        if not line:
            raise BuildError(f"catalogue.vi.json is missing the film line for {fid!r}")
        data[fid] = {"name": name, "line": line, "href": f"{prefix(lang)}/films/{fid}/", "coming": coming,
                     "recipes": [{"name": r["name"], "href": f"{prefix(lang)}/recipes/{r['id']}/"} for r in f["recipes"]]}
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    labels = {"open": pt("page.films.open"), "recipes": pt("page.films.recipes"), "close": pt("page.films.close"),
              "drag": pt("page.films.drag"), "soon": soon}
    first = sample_of(next(iter(films.values()))["recipes"][0])
    return f"""{head(lang, title, meta, path_en, path_vi, f"/img/recipes/samples/{first}.jpg", ld, SHELF_MODULE)}
{chrome_top(lang, tr, path_vi if lang == "en" else path_en)}
<main>
  <section class="chapter page-main page-shelf" data-chapter="page_shelf">
    <div class="wrap">
      {crumbs_html(lang, tr, pt, pt("page.films.crumb"), (tr("nav.recipes", "Recipes"), PAGE_CHROME[lang]["self"]))}
      <p class="kicker">{esc(pt("page.films.kicker"))}</p>
      <h1>{esc(h1)}</h1>
      <p class="lead">{esc(pt("page.films.lead", count=count))}</p>
    </div>
    <div class="shelf-box"><ul class="shelf">{"".join(items)}</ul></div>
  </section>{cta_html(lang, pt("page.films.cta"))}
</main>
<dialog class="shelf-pick" aria-labelledby="shelf-pick-name"></dialog>
<script type="application/json" id="shelf-data">{blob}</script>
<script type="application/json" id="shelf-labels">{json.dumps(labels, ensure_ascii=False)}</script>{chrome_bottom(lang, tr)}"""


def sitemap_xml(pairs):
    """Every page, each with its language pair, so a search engine can match English and Vietnamese."""
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    for en, vi in pairs:
        for loc in (en, vi):
            if loc is None:
                continue
            out.append(f"  <url>\n    <loc>{SITE}{loc}</loc>")
            if vi:
                out.append(f'    <xhtml:link rel="alternate" hreflang="en" href="{SITE}{en}"/>')
                out.append(f'    <xhtml:link rel="alternate" hreflang="vi" href="{SITE}{vi}"/>')
                out.append(f'    <xhtml:link rel="alternate" hreflang="x-default" href="{SITE}{en}"/>')
            out.append("  </url>")
    out.append("</urlset>")
    return "\n".join(out) + "\n"


ROBOTS_TXT = f"""User-agent: *
Allow: /

Sitemap: {SITE}/sitemap.xml
"""


def build():
    """Every output path and its text."""
    data = load_data()
    check_names(json.dumps(data, ensure_ascii=False), "recipes/data/catalogue.json")
    cat_vi = load_catalogue_vi()
    occasions = load_occasions()
    vi_rows = load_vi_strings()
    rows = load_page_strings()
    check_names(json.dumps(rows, ensure_ascii=False), "recipes/data/pages.vi.csv")
    dims = image_dims()
    names = by_id(data)
    for r in data["recipes"]:
        if r.get("borrowed"):
            r["lender_name"] = names[r["borrowed"]]["name"]
    # What is out first, what is coming after, here as on /recipes/.
    data["recipes"].sort(key=lambda r: "incoming" in r)
    films = films_of(data)
    clash = {r["id"] for r in data["recipes"]} & {"data"}
    if clash:
        raise BuildError(f"recipe id {clash.pop()!r} would collide with recipes/data/")
    out, pairs = {}, list(STATIC_PAGES)
    for lang in ("en", "vi"):
        tr, pt = make_tr(lang, vi_rows), make_pt(lang, rows)
        for r in data["recipes"]:
            out[ROOT / prefix(lang).lstrip("/") / "recipes" / r["id"] / "index.html"] = recipe_page(
                r, data, films, lang, dims, occasions, tr, pt, cat_vi)
        for f in films.values():
            out[ROOT / prefix(lang).lstrip("/") / "films" / f["id"] / "index.html"] = film_page(
                f, lang, dims, occasions, tr, pt, cat_vi)
        out[ROOT / prefix(lang).lstrip("/") / "films" / "index.html"] = shelf_page(films, lang, tr, pt, cat_vi)
    pairs += [(f"/recipes/{r['id']}/", f"/vi/recipes/{r['id']}/") for r in data["recipes"]]
    pairs += [(f"/films/{fid}/", f"/vi/films/{fid}/") for fid in films]
    pairs.append(("/films/", "/vi/films/"))
    for path, page in out.items():
        check_page(page)
        check_names(page, str(path.relative_to(ROOT)))
    for en, vi in pairs:
        for p in (en, vi):
            if p and not ((ROOT / p.strip("/") / "index.html") in out or (ROOT / p.strip("/") / "index.html").exists()):
                raise BuildError(f"the sitemap lists {p}, but there is no page there")
    out[SITEMAP] = sitemap_xml(pairs)
    out[ROBOTS] = ROBOTS_TXT
    return out


def generated_dirs():
    """The folders this script owns: one per recipe or film, in each language."""
    for base in ("recipes", "vi/recipes", "films", "vi/films"):
        d = ROOT / base
        if d.is_dir():
            for sub in d.iterdir():
                if sub.is_dir() and sub.name != "data" and (sub / "index.html").exists():
                    yield sub / "index.html"


def main(argv):
    try:
        if "--sync" in argv:
            sync_canisters(argv, films_of(load_data()))
        out = build()
        stale = [p for p in generated_dirs() if p not in out]
        if "--check" in argv:
            for path, text in out.items():
                if not path.exists() or path.read_text(encoding="utf-8") != text:
                    raise BuildError(f"{path.relative_to(ROOT)} is stale; run python3 tools/build_pages.py")
            if stale:
                raise BuildError(f"{stale[0].relative_to(ROOT)} has no recipe or film any more; run python3 tools/build_pages.py")
            print(f"build_pages: {len(out)} files are current")
        else:
            for path, text in out.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
            for p in stale:            # a recipe or film that left the catalogue takes its page with it
                p.unlink()
                p.parent.rmdir()
            print(f"build_pages: wrote {len(out)} files" + (f", removed {len(stale)}" if stale else ""))
    except BuildError as e:
        sys.exit(f"build_pages: {e}")


if __name__ == "__main__":
    main(sys.argv[1:])
