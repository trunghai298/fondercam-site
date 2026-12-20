import json, re, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_recipe_pages as p

IMG = [{"src": "/img/r/petalpop-1.jpg", "alt": "A blanket", "width": 1200, "height": 800}]


def entry(**kw):
    e = {"id": "summer", "name": "Summer Chrome", "line": "Warm sun.", "note": "Shoot at noon.",
         "images": IMG, "payload": None, "opensIn": None}
    e.update(kw)
    return e


CATALOGUE = {"recipes": [
    {"id": "summer", "name": "Summer Chrome", "film": {"name": "Daylight Cine"},
     "description": "Warm sun.", "guidance": "Shoot at noon."},
    {"id": "amber", "name": "Amber", "film": {"name": "Amber Neg"},
     "description": "Warm.", "guidance": ""}]}


class PageTests(unittest.TestCase):
    def test_page_is_noindex_and_tagged(self):
        page = p.render_page(entry())
        self.assertIn('<meta name="robots" content="noindex">', page)
        self.assertIn("ct=qr-summer", page)

    def test_open_link_without_payload(self):
        self.assertIn('href="fonder://look/summer"', p.render_page(entry()))

    def test_open_link_names_the_look_when_the_slug_differs(self):
        self.assertIn('href="fonder://look/xmas-26"', p.render_page(entry(id="xmas26", lookID="xmas-26")))

    def test_open_link_with_payload(self):
        # 1.9 opens the recipe's own page when it has it, and the payload when it doesn't.
        self.assertIn('href="fonder://look/petalpop?r=QUJD"', p.render_page(entry(id="petalpop", payload="QUJD")))

    def test_a_page_older_apps_open_keeps_the_recipe_link(self):
        # Xmas 26 went out to 1.8, which knows no fonder://look.
        page = p.render_page(entry(id="xmas26", payload="QUJD", openWith="recipe"))
        self.assertIn('href="fonder://recipe?r=QUJD"', page)

    def test_opens_in_hides_the_button(self):
        page = p.render_page(entry(opensIn="1.9", payload="QUJD"))
        self.assertIn('<a class="btn open" hidden href=', page)
        self.assertIn("Opens in Fonder 1.9, coming soon", page)
        self.assertNotIn("coming soon", p.render_page(entry()))

    def test_names_are_escaped(self):
        page = p.render_page(entry(name='A<b>&"c'))
        self.assertIn("A&lt;b&gt;&amp;&quot;c", page)
        self.assertNotIn("A<b>", page)

    def test_images_have_dimensions(self):
        page = p.render_page(entry(images=IMG * 3))
        self.assertIn('class="carousel"', page)
        self.assertEqual(page.count('width="1200" height="800"'), 3)
        for tag in re.findall(r"<img\b[^>]*>", page):
            self.assertIn('width="', tag)
            self.assertIn('height="', tag)


class ImageTests(unittest.TestCase):
    def test_a_missing_image_is_named(self):
        with self.assertRaisesRegex(p.BuildError, "img/r/nope.jpg"):
            p.render_page(entry(images=[{"src": "/img/r/nope.jpg", "alt": "x"}]))


class CarouselTests(unittest.TestCase):
    EXTRA = {"summer": [{"src": "/img/r/petalpop-2.jpg", "alt": "A bridge in fog.", "width": 1200, "height": 800}],
             "notyet": [{"src": "/img/r/petalpop-3.jpg", "alt": "x", "width": 1200, "height": 800}]}

    def test_the_app_sample_leads_then_the_scene_then_the_extras(self):
        e = {x["id"]: x for x in p.catalogue_entries(CATALOGUE, extra=self.EXTRA, scenes={"summer"})}["summer"]
        self.assertEqual([i["src"] for i in e["images"]],
                         ["/img/recipes/samples/summer.jpg", "/img/recipes/scene/summer-1080.jpg", "/img/r/petalpop-2.jpg"])

    def test_a_recipe_with_one_sample_keeps_the_single_photo(self):
        e = {x["id"]: x for x in p.catalogue_entries(CATALOGUE, extra={}, scenes=set())}["amber"]
        self.assertEqual(len(e["images"]), 1)

    def test_a_drop_without_a_sample_shows_the_one_it_borrows(self):
        cat = {"recipes": [{"id": "acid", "name": "Acid Dusk 400", "description": "", "film": {"name": "Acid Cross"}},
                           {"id": "acid-clear", "name": "Acid Clear 400", "description": "", "film": {"name": "Acid Cross"},
                            "drop": True, "borrowed": "acid"}]}
        e = {x["id"]: x for x in p.catalogue_entries(cat, extra={}, scenes=set())}["acid-clear"]
        self.assertEqual(e["images"][0]["src"], "/img/recipes/samples/acid.jpg")
        self.assertIn("Acid Dusk 400", e["images"][0]["alt"])

    def test_samples_for_a_recipe_not_on_the_site_yet_are_listed(self):
        self.assertEqual(p.unplaced(self.EXTRA, CATALOGUE, []), ["notyet"])


class OutputTests(unittest.TestCase):
    def _qr(self, pages):
        f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        json.dump({"pages": pages}, f)
        f.close()
        return f.name

    def test_every_catalogue_recipe_gets_a_page(self):
        files = p.outputs(CATALOGUE, self._qr([]))
        pages = sorted(str(k.relative_to(p.ROOT)) for k in files if k.name == "index.html")
        self.assertEqual(pages, ["r/amber/index.html", "r/summer/index.html"])

    def test_qr_entry_wins_over_catalogue(self):
        files = p.outputs(CATALOGUE, self._qr([entry(id="amber", name="Amber 400", payload="QUJD")]))
        page = files[p.ROOT / "r/amber/index.html"]
        self.assertIn("Amber 400", page)
        self.assertIn("fonder://look/amber?r=QUJD", page)

    def test_aasa_shape(self):
        files = p.outputs(CATALOGUE, self._qr([]))
        d = json.loads(files[p.ROOT / ".well-known/apple-app-site-association"])
        detail = d["applinks"]["details"][0]
        self.assertEqual(detail["appIDs"], ["SC4MJK8235.com.trunghai.Fonder"])
        self.assertEqual(detail["components"], [{"/": "/r/*"}])


if __name__ == "__main__":
    unittest.main()
