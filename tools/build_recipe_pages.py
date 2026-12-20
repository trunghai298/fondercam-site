#!/usr/bin/env python3
"""The /r/<id> pages: one per recipe, behind every recipe link and QR.

With Fonder installed, https://fondercam.online/r/<id> opens the app straight on the recipe
(a universal link, through .well-known/apple-app-site-association). Without it, this page
shows: the recipe, Open in Fonder, and the App Store tagged ct=qr-<id>.

Two sources:
* recipes/data/catalogue.json — every shipped recipe (the snapshot build_recipes.py --sync keeps).
* recipes/data/qr-pages.json — pages written by hand: QR-first recipes the shipped app does not
  have yet (they carry the recipe itself, `payload`, the text a fonder://recipe?r= link holds)
  and drops. An entry here wins over a catalogue recipe with the same id.

Run through build_recipes.py, which writes these with its own pages (and --check checks them).
"""
import html
import json
from pathlib import Path

from build_home import BuildError, jpeg_size

ROOT = Path(__file__).resolve().parent.parent
QR_PAGES = ROOT / "recipes/data/qr-pages.json"
# Extra photos for a recipe's carousel, after the app's own sample: the graded scenes of its daily
# post and the sample sets made for it. The app keeps one sample per recipe; these live only here.
SAMPLES = ROOT / "recipes/data/samples.json"
SCENES = ROOT / "img/recipes/scene"
AASA = ROOT / ".well-known/apple-app-site-association"
APP_ID = "SC4MJK8235.com.trunghai.Fonder"
STORE = "https://apps.apple.com/app/apple-store/id6836679617?pt=129830809&ct=qr-{id}&mt=8"

CSS = """@font-face{font-family:'Bricolage Grotesque';font-weight:600;font-display:swap;src:url(/fonts/bricolage-grotesque-600-opsz18-latin.woff2) format('woff2')}
@font-face{font-family:'Be Vietnam Pro';font-weight:400;font-display:swap;src:url(/fonts/be-vietnam-pro-400-latin.woff2) format('woff2')}
@font-face{font-family:'Be Vietnam Pro';font-weight:500;font-display:swap;src:url(/fonts/be-vietnam-pro-500-latin.woff2) format('woff2')}
:root{--ground:#161412;--ink:#f3efe8;--muted:#bdb4a8;--amber:#e1ad66;color-scheme:dark}
*{box-sizing:border-box}
body{margin:0;min-height:100svh;background:var(--ground);color:var(--ink);font:400 17px/1.5 "Be Vietnam Pro",system-ui,-apple-system,sans-serif;
  display:flex;justify-content:center;padding:max(24px,env(safe-area-inset-top)) 20px max(32px,env(safe-area-inset-bottom))}
main{width:100%;max-width:440px}
.top{display:flex;align-items:center;gap:10px;color:var(--muted);font-size:14px}
.top img{width:28px;height:28px;border-radius:7px}
.photo{display:block;width:100%;height:auto;aspect-ratio:3/2;object-fit:cover;border-radius:12px;margin:20px 0 22px}
.carousel{display:flex;gap:10px;overflow-x:auto;scroll-snap-type:x mandatory;border-radius:12px;margin:20px 0 10px;scrollbar-width:none;-webkit-overflow-scrolling:touch}
.carousel::-webkit-scrollbar{display:none}
.carousel img{flex:0 0 100%;width:100%;height:auto;aspect-ratio:3/2;object-fit:cover;border-radius:12px;scroll-snap-align:center}
.dots{display:flex;justify-content:center;gap:7px;margin:0 0 20px}
.dots i{width:6px;height:6px;border-radius:50%;background:rgba(243,239,232,.3)}
.dots i.on{background:var(--amber)}
.kicker{margin:0;color:var(--amber);font-weight:500;font-size:13px;letter-spacing:.12em;text-transform:uppercase}
h1{margin:4px 0 6px;font:600 44px/1.05 "Bricolage Grotesque",system-ui,sans-serif;letter-spacing:-.01em}
.line{margin:0 0 26px;color:var(--muted)}
.btn{display:block;text-align:center;text-decoration:none;border-radius:12px;padding:16px 18px;font-weight:500;font-size:17px}
.open{background:var(--amber);color:#1c1a18}
.store{margin-top:12px;border:1px solid rgba(243,239,232,.28);color:var(--ink)}
.note{margin:22px 0 0;color:var(--muted);font-size:14px}
.soon{margin:0;border:1px dashed rgba(225,173,102,.6);color:var(--amber)}
[hidden]{display:none!important}"""

CAROUSEL_JS = """<script>
const c=document.querySelector('.carousel'),d=document.querySelectorAll('.dots i');
c.addEventListener('scroll',()=>{const i=Math.round(c.scrollLeft/c.clientWidth);d.forEach((e,k)=>e.classList.toggle('on',k===i))},{passive:true});
</script>
"""

NUMBERS = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten"]


def esc(s):
    return html.escape(str(s), quote=True)


def open_href(entry):
    """The Open in Fonder link. 1.9 reads fonder://look/<id>: the recipe's own page when the app
    has it, and the payload (`?r=`) as a recipe someone sent when it doesn't. A page that went
    out to 1.8 or earlier, which know no fonder://look, says "openWith": "recipe" and keeps the
    fonder://recipe link every version reads (Xmas 26)."""
    payload = entry.get("payload")
    if payload and entry.get("openWith") == "recipe":
        return f"fonder://recipe?r={payload}"
    link = f"fonder://look/{entry.get('lookID') or entry['id']}"
    return f"{link}?r={payload}" if payload else link


def image_tag(img, first, cls=None):
    w, h = img.get("width"), img.get("height")
    if not (w and h):
        path = ROOT / img["src"].lstrip("/")
        if not path.exists():
            raise BuildError(f"{img['src'].lstrip('/')} missing (a /r page shows it)")
        w, h = jpeg_size(path)
    c = f' class="{cls}"' if cls else ""
    lazy = "" if first else ' loading="lazy"'
    return f'<img{c} src="{esc(img["src"])}" width="{w}" height="{h}" alt="{esc(img["alt"])}"{lazy}>'


def render_page(entry):
    id_, name = entry["id"], entry["name"]
    images = entry["images"]
    title = f"{name} · a Fonder recipe"
    og_line = entry.get("ogLine") or entry["line"]
    out = ["<!doctype html>", '<html lang="en">', "<head>", '<meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">',
           f"<title>{esc(title)}</title>",
           f'<meta name="description" content="{esc(og_line)} Open the {esc(name)} recipe in Fonder.">',
           '<meta name="robots" content="noindex">', '<meta name="theme-color" content="#161412">',
           f'<meta property="og:title" content="{esc(title)}">',
           f'<meta property="og:description" content="{esc(og_line)} Open it in Fonder.">',
           f'<meta property="og:image" content="https://fondercam.online{esc(images[0]["src"])}">',
           f'<meta property="og:url" content="https://fondercam.online/r/{esc(id_)}/">',
           '<link rel="icon" href="/icon.png">', '<link rel="apple-touch-icon" href="/apple-touch-icon.png">',
           f"<style>\n{CSS}\n</style>", "</head>", "<body>", "<main>",
           '  <div class="top"><img src="/apple-touch-icon.png" width="28" height="28" alt="">Fonder</div>']
    if len(images) == 1:
        out.append("  " + image_tag(images[0], True, "photo"))
    else:
        count = NUMBERS[len(images)] if len(images) < len(NUMBERS) else str(len(images))
        out.append(f'  <div class="carousel" aria-label="{count} sample photos on {esc(name)}; swipe for more">')
        out += ["    " + image_tag(img, i == 0) for i, img in enumerate(images)]
        out.append("  </div>")
        out.append('  <div class="dots" aria-hidden="true">' + '<i class="on"></i>' + "<i></i>" * (len(images) - 1) + "</div>")
    out.append(f'  <p class="kicker">{esc(entry.get("kicker") or "Recipe")}</p>')
    out.append(f"  <h1>{esc(name)}</h1>")
    out.append(f'  <p class="line">{esc(entry["line"])}</p>')
    opens_in = entry.get("opensIn")
    if opens_in:
        out.append(f"  <!-- {esc(name)} arrives with Fonder {esc(opens_in)}; until then the app cannot open this recipe.\n"
                   f"       On {esc(opens_in)}'s release day: set \"opensIn\" to null in recipes/data/qr-pages.json and rebuild. -->")
        out.append(f'  <p class="btn soon">Opens in Fonder {esc(opens_in)}, coming soon</p>')
    hidden = " hidden" if opens_in else ""
    out.append(f'  <a class="btn open"{hidden} href="{esc(open_href(entry))}">Open in Fonder</a>')
    out.append(f'  <a class="btn store" href="{esc(STORE.format(id=id_))}">Get Fonder on the App Store</a>')
    if entry.get("note"):
        out.append(f'  <p class="note">{esc(entry["note"])}</p>')
    out.append("</main>")
    if len(images) > 1:
        out.append(CAROUSEL_JS.rstrip("\n"))
    out += ["</body>", "</html>", ""]
    return "\n".join(out)


def load_samples(path=SAMPLES):
    return json.loads(Path(path).read_text(encoding="utf-8"))["samples"] if Path(path).exists() else {}


def scene_ids():
    """Recipes the /recipes page's same-scene strip has a render for."""
    return {f.name[:-len("-1080.jpg")] for f in SCENES.glob("*-1080.jpg")}


def catalogue_entries(catalogue, extra=None, scenes=None):
    """One page per catalogue recipe. Its carousel: the app's own sample, then the same city
    scene through it (when the /recipes strip has one), then its extra photos."""
    extra = load_samples() if extra is None else extra
    scenes = scene_ids() if scenes is None else scenes
    entries = []
    for r in catalogue["recipes"]:
        # A drop with no sample of its own shows the one it borrows from a recipe on the same film.
        lender = next((x for x in catalogue["recipes"] if x["id"] == r.get("borrowed")), None)
        images = [{"src": f"/img/recipes/samples/{lender['id']}.jpg",
                   "alt": f"A sample photo on {lender['name']}, on the same film as {r['name']}."} if lender else
                  {"src": f"/img/recipes/samples/{r['id']}.jpg", "alt": f"A sample photo on the {r['name']} recipe."}]
        if r["id"] in scenes:
            images.append({"src": f"/img/recipes/scene/{r['id']}-1080.jpg",
                           "alt": f"The same city view as every recipe on the recipes page, through {r['name']}."})
        images += extra.get(r["id"], [])
        entries.append({"id": r["id"], "name": r["name"], "kicker": f"Recipe · {r['film']['name']}",
                        "line": r["description"], "note": r.get("guidance") or "",
                        "images": images, "payload": None, "opensIn": None})
    return entries


def unplaced(extra, catalogue, qr):
    """Ids in samples.json with no page to go on yet (a recipe the catalogue snapshot predates)."""
    ids = {r["id"] for r in catalogue["recipes"]} | {e["id"] for e in qr}
    return sorted(k for k in extra if k not in ids)


def qr_entries(path=QR_PAGES):
    if not Path(path).exists():
        return []
    return json.loads(Path(path).read_text(encoding="utf-8"))["pages"]


def aasa():
    return json.dumps({"applinks": {"details": [{"appIDs": [APP_ID], "components": [{"/": "/r/*"}]}]}},
                      indent=2) + "\n"


def outputs(catalogue, qr_path=QR_PAGES):
    """Every file this module owns, path → text."""
    entries = {e["id"]: e for e in catalogue_entries(catalogue)}
    entries.update({e["id"]: e for e in qr_entries(qr_path)})
    files = {ROOT / "r" / id_ / "index.html": render_page(e) for id_, e in sorted(entries.items())}
    files[AASA] = aasa()
    return files
