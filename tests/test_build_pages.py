import html, json, re, sys, unittest
from pathlib import Path
from xml.etree import ElementTree
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_canister3d as canister3d
import build_pages as b
from build_home import BuildError

DATA = json.loads((ROOT / "recipes/data/catalogue.json").read_text(encoding="utf-8"))
OUT = b.build()


def page(rel):
    return OUT[ROOT / rel]


class PagesTests(unittest.TestCase):
    def test_one_page_per_recipe_and_film_in_each_language(self):
        films = {r["film"]["id"] for r in DATA["recipes"]}
        for r in DATA["recipes"]:
            for pre in ("", "vi/"):
                self.assertIn(ROOT / f"{pre}recipes/{r['id']}/index.html", OUT)
        for f in films:
            for pre in ("", "vi/"):
                self.assertIn(ROOT / f"{pre}films/{f}/index.html", OUT)
        self.assertEqual(len(OUT), 2 * (len(DATA["recipes"]) + len(films) + 1) + 2)   # + the shelf, sitemap, robots

    def test_film_pages_carry_the_3d_canister_and_recipe_pages_do_not(self):
        films = sorted({r["film"]["id"] for r in DATA["recipes"]})
        for f in films:
            for pre in ("", "vi/"):
                html = page(f"{pre}films/{f}/index.html")
                self.assertRegex(html, rf'<div class="film-canister-wrap"><img class="film-canister" src="/img/films/{f}.webp"[^>]*data-film="{f}"></div>')
                self.assertIn(f'<script type="module" src="{b.FILM3D_MODULE}"></script>', html)
        self.assertNotIn("film3d.js", page(f"recipes/{DATA['recipes'][0]['id']}/index.html"))

    def test_every_film_has_a_label_for_the_canister_they_share_and_a_place_in_the_box(self):
        films = canister3d.catalogue_films()
        self.assertEqual(canister3d.check(films, canister3d.config()[1]["film"]), [])
        rows = re.search(r"^ROWS = \[(.*?)^\]", (ROOT / "tools/film_box.py").read_text(), re.S | re.M).group(1)
        boxed = " ".join(re.findall(r'"([^"]+)"', rows)).split()
        self.assertEqual(len(boxed), len(set(boxed)))
        self.assertEqual([f for f in films if f not in boxed], [])

    def test_the_shelf_lists_every_film_once_and_loads_only_its_own_script(self):
        films = list(dict.fromkeys(r["film"]["id"] for r in DATA["recipes"]))
        for pre in ("", "vi/"):
            html = page(f"{pre}films/index.html")
            hrefs = re.findall(r'<a class="shelf-can" href="([^"]+)" data-film="([^"]+)"', html)
            self.assertEqual([f for _, f in hrefs], films)
            self.assertEqual({h for h, _ in hrefs}, {f"/{pre}films/{f}/" for f in films})
            self.assertIn(f'<script type="module" src="{b.SHELF_MODULE}"></script>', html)
            self.assertNotIn("film3d.js", html)
            # What the pulled-out canister shows comes with the page: name, line and recipe links per film.
            data = json.loads(re.search(r'<script type="application/json" id="shelf-data">(.*?)</script>', html, re.S).group(1))
            self.assertEqual(list(data), films)
            first = DATA["recipes"][0]
            self.assertIn({"name": first["name"], "href": f"/{pre}recipes/{first['id']}/"}, data[first["film"]["id"]]["recipes"])
        self.assertNotIn("shelf.js", page(f"films/{films[0]}/index.html"))

    def test_film_pages_lead_back_to_the_shelf(self):
        f = DATA["recipes"][0]["film"]["id"]
        self.assertIn('<a href="/films/">Films</a>', page(f"films/{f}/index.html"))
        self.assertIn('<a href="/vi/films/">', page(f"vi/films/{f}/index.html"))
        self.assertIn('<a href="/recipes/">', page(f"recipes/{DATA['recipes'][0]['id']}/index.html"))

    def test_every_page_nav_leads_to_the_shelf(self):
        f, r = DATA["recipes"][0]["film"]["id"], DATA["recipes"][0]["id"]
        for rel in ("index.html", "vi/index.html", "recipes/index.html", "vi/recipes/index.html", f"films/{f}/index.html",
                    f"recipes/{r}/index.html", "films/index.html", "diary/index.html", "vi/diary/index.html"):
            html = (ROOT / rel).read_text(encoding="utf-8") if ROOT / rel not in OUT else OUT[ROOT / rel]
            nav = re.search(r'<header class="site-nav">(.*?)</header>', html, re.S).group(1)
            self.assertIn('/films/">', nav, rel)
            self.assertIn('<span class="brand-word">Fonder</span>', nav, rel)
            self.assertIn('class="lang-short" aria-hidden="true">', nav, rel)
            # The same links in the same order on every page: Recipes, Films, Diary, Reel, then the language.
            hrefs = re.findall(r'<a (?:class="nav-reel" )?href="([^"]+)"', nav.split("<nav>", 1)[1])
            self.assertEqual([h.replace("/vi/", "/") for h in hrefs[:4]], ["/recipes/", "/films/", "/diary/", "/reel/"], rel)

    def test_sitemap_lists_the_shelf(self):
        self.assertIn("<loc>https://fondercam.online/films/</loc>", OUT[b.SITEMAP])

    def test_say_date(self):
        from build_recipes import say_date
        self.assertEqual(say_date("2026-12-17", "en"), "17 December")
        self.assertEqual(say_date("2026-12-17", "vi"), "17 tháng 12")

    def test_recipe_page_carries_its_own_text_in_the_html(self):
        r = DATA["recipes"][0]
        html = page(f"recipes/{r['id']}/index.html")
        self.assertIn(f"<h1>{r['name']}</h1>", html)
        self.assertIn(b.esc(r["description"]), html)
        self.assertIn(f'href="/films/{r["film"]["id"]}/"', html)
        self.assertIn("apps.apple.com", html)

    def test_vietnamese_page_uses_the_apps_vietnamese(self):
        r = DATA["recipes"][0]
        vi = json.loads((ROOT / "recipes/data/catalogue.vi.json").read_text(encoding="utf-8"))
        html = page(f"vi/recipes/{r['id']}/index.html")
        self.assertIn('<html lang="vi">', html)
        self.assertIn(b.esc(vi["looks"][r["id"]]["description"]), html)
        self.assertIn(f'href="/vi/films/{r["film"]["id"]}/"', html)

    def test_canonical_and_hreflang_pair_up(self):
        r = DATA["recipes"][0]["id"]
        en, vi = page(f"recipes/{r}/index.html"), page(f"vi/recipes/{r}/index.html")
        self.assertIn(f'<link rel="canonical" href="https://fondercam.online/recipes/{r}/">', en)
        self.assertIn(f'<link rel="canonical" href="https://fondercam.online/vi/recipes/{r}/">', vi)
        for h in (en, vi):
            self.assertIn(f'hreflang="vi" href="https://fondercam.online/vi/recipes/{r}/"', h)
            self.assertIn(f'hreflang="x-default" href="https://fondercam.online/recipes/{r}/"', h)

    def test_structured_data_parses(self):
        html = page(f"films/{DATA['recipes'][0]['film']['id']}/index.html")
        block = re.search(r'<script type="application/ld\+json">\n(.*?)\n</script>', html, re.S).group(1)
        self.assertEqual(json.loads(block)[0]["@type"], "BreadcrumbList")

    def test_meta_descriptions_fit(self):
        for path, text in OUT.items():
            m = re.search(r'<meta name="description" content="([^"]*)"', text)
            if m:
                self.assertLessEqual(len(html.unescape(m.group(1))), b.META_MAX, path)

    def test_sitemap_lists_every_page_once_and_parses(self):
        root = ElementTree.fromstring(OUT[b.SITEMAP])
        ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        locs = [e.text for e in root.findall("s:url/s:loc", ns)]
        self.assertEqual(len(locs), len(set(locs)))
        self.assertIn("https://fondercam.online/", locs)
        self.assertIn("https://fondercam.online/vi/recipes/", locs)
        self.assertIn(f"https://fondercam.online/films/{DATA['recipes'][0]['film']['id']}/", locs)
        self.assertFalse([l for l in locs if "/r/" in l], "the noindex campaign pages stay out")

    def test_robots_points_at_the_sitemap(self):
        self.assertIn("Sitemap: https://fondercam.online/sitemap.xml", OUT[b.ROBOTS])
        self.assertNotIn("Disallow: /\n", OUT[b.ROBOTS])

    def test_clip_ends_on_a_word(self):
        self.assertEqual(b.clip("short"), "short")
        cut = b.clip("word " * 60)
        self.assertLessEqual(len(cut), b.META_MAX)
        self.assertTrue(cut.endswith("word…"))

    def test_missing_page_string_fails_loudly(self):
        with self.assertRaisesRegex(BuildError, "pages.vi.csv"):
            b.make_pt("vi", {})("page.nope")

    def test_no_real_stock_names_anywhere(self):
        for path, text in OUT.items():
            b.check_names(text, str(path))   # raises on a real stock or simulation name

    def test_only_the_whole_coined_name_is_allowed(self):
        b.check_names("Fonder Gold 200", "test")
        with self.assertRaisesRegex(BuildError, "gold 200"):
            b.check_names("a Gold 200 look", "test")

    def test_incoming_recipes_say_so(self):
        coming = [r for r in json.loads((ROOT / "recipes/data/catalogue.json").read_text(encoding="utf-8"))["recipes"] if "incoming" in r]
        for r in coming:
            html_en = page(f"recipes/{r['id']}/index.html")
            self.assertIn("Coming", html_en, r["id"])

    def test_a_borrowed_sample_says_whose_it_is(self):
        recipes = json.loads((ROOT / "recipes/data/catalogue.json").read_text(encoding="utf-8"))["recipes"]
        r = next(x for x in recipes if x.get("borrowed"))
        html_en = page(f"recipes/{r['id']}/index.html")
        self.assertIn(f'/img/recipes/samples/{r["borrowed"]}.jpg', html_en)
        self.assertIn("has no sample photo of its own yet", html_en)

    def test_a_coming_film_says_it_arrives_instead_of_being_one_of_the_films(self):
        films = b.films_of(DATA)
        out = next(f for f in films.values() if not any("incoming" in r for r in f["recipes"]))
        self.assertIn("is one of its films", page(f"films/{out['id']}/index.html"))
        coming = [f for f in films.values() if all("incoming" in r for r in f["recipes"])]
        if not coming:
            self.skipTest("no coming film in the catalogue between releases")
        for f in coming:
            en = page(f"films/{f['id']}/index.html")
            self.assertNotIn("is one of its films", en)
            self.assertIn(f"{f['name']} arrives in", en)

    def test_film_cta_picks_the_date_only_when_every_recipe_is_a_dated_drop(self):
        pt = b.make_pt("en", b.load_page_strings())
        f = {"name": "X Neg", "recipes": [{"incoming": "2026-12-20"}, {"incoming": "2026-12-18"}]}
        self.assertIn("on 18 December", b.film_cta(f, "en", pt))
        f["recipes"].append({"incoming": ""})
        self.assertIn("next Fonder update", b.film_cta(f, "en", pt))
        f["recipes"].append({})
        self.assertIn("is one of its films", b.film_cta(f, "en", pt))


if __name__ == "__main__":
    unittest.main()
