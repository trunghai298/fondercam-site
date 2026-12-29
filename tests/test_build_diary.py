import csv, sys, tempfile, unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest import mock
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_diary as d

EN = lambda key, source: source


class EmbedTests(unittest.TestCase):
    """An entry can embed a live page of the site, such as an interactive prototype, as a
    figure: a lazy iframe, a caption, and a link to open the page on its own."""
    EMBED = {"embed": {"src": "/diary/index.html", "title": "The mode dial, to try", "height": 700,
                       "caption": "A web mock of the dial. Hold the ring, then slide."}}

    def test_an_embed_is_a_lazy_iframe_with_a_caption_and_a_link_to_open_it(self):
        out = d.block(self.EMBED, "x.p3", EN)
        self.assertIn('<figure class="embed"><iframe src="/diary/index.html"', out)
        self.assertIn('title="The mode dial, to try"', out)
        self.assertIn('height="700"', out)
        self.assertIn('loading="lazy"', out)
        self.assertIn('<figcaption>A web mock of the dial. Hold the ring, then slide.', out)
        self.assertIn('<a href="/diary/index.html">Open it full screen</a>', out)

    def test_an_embed_is_translated_by_its_keys(self):
        seen = []
        d.block(self.EMBED, "x.p3", lambda key, source: seen.append(key) or source)
        self.assertEqual(seen, ["x.p3.title", "x.p3.cap", "page.embed_open"])

    def test_an_embed_of_a_missing_page_fails(self):
        missing = {"embed": {**self.EMBED["embed"], "src": "/diary/demos/nope.html"}}
        with self.assertRaises(SystemExit):
            d.block(missing, "x.p3", EN)

    def test_an_embed_needs_a_title_and_a_caption(self):
        for key in ("title", "caption"):
            bare = {"embed": {k: v for k, v in self.EMBED["embed"].items() if k != key}}
            with self.assertRaises(SystemExit):
                d.block(bare, "x.p3", EN)

    def test_an_embedded_page_may_not_name_a_real_film(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "demo.html").write_text("<p>A roll of Portra 400</p>", encoding="utf-8")
            root, d.ROOT = d.ROOT, Path(tmp)
            try:
                with self.assertRaises(SystemExit):
                    d.block({"embed": {**self.EMBED["embed"], "src": "/demo.html"}}, "x.p3", EN)
            finally:
                d.ROOT = root


if __name__ == "__main__":
    unittest.main()


class LinkTests(unittest.TestCase):
    """A link's address is escaped once: a campaign link's & must reach the browser as &, or the
    App Store reads the campaign as "amp;ct" and never counts it."""

    def test_an_ampersand_in_a_link_is_escaped_once(self):
        html_out = d.inline("[Here it is](https://apps.apple.com/app/id1?pt=2&ct=site-diary&mt=8).")
        self.assertIn('href="https://apps.apple.com/app/id1?pt=2&amp;ct=site-diary&amp;mt=8"', html_out)
        self.assertNotIn("&amp;amp;", html_out)

    def test_the_text_around_a_link_is_still_escaped(self):
        self.assertEqual(d.inline("A & B, [x](https://a.test/)"), 'A &amp; B, <a href="https://a.test/">x</a>')


class Tags(HTMLParser):
    """Every start tag of a page in order, as (name, attributes)."""

    def __init__(self, page):
        super().__init__()
        self.all = []
        self.feed(page)

    def handle_starttag(self, tag, attrs):
        self.all.append((tag, dict(attrs)))

    def named(self, name):
        return [a for tag, a in self.all if tag == name]


def in_main(page):
    return page[page.index("<main"):page.index("</main>")]


class JournalTests(unittest.TestCase):
    """The diary opens on pictures: a few stories told with their photographs, then the release notes,
    then every entry in one list, newest first. Both languages have the same parts, and every address
    that was ever shared still leads to its entry or its chapter."""

    @classmethod
    def setUpClass(cls):
        cls.pages = d.build()
        cls.chapters, cls.entries = d.load()

    def each(self):
        for rel, page in self.pages.items():
            with self.subTest(page=rel):
                yield rel, page

    def test_both_languages_are_built(self):
        self.assertEqual(list(self.pages), ["diary/index.html", "vi/diary/index.html"])

    def test_every_entry_and_every_chapter_has_its_address_once(self):
        for _, page in self.each():
            ids = [a["id"] for _, a in Tags(page).all if "id" in a]
            self.assertEqual(len(ids), len(set(ids)))
            for address in [e["slug"] for e in self.entries] + [c["id"] for c in self.chapters]:
                self.assertIn(address, ids)

    def test_the_list_has_every_entry_newest_first(self):
        for _, page in self.each():
            days = [a["datetime"] for a in Tags(page[page.index('id="archive"'):]).named("time")]
            self.assertEqual(days, sorted((e["date"] for e in self.entries), reverse=True))

    def test_an_entry_told_above_is_linked_to_and_the_others_open_in_place(self):
        for _, page in self.each():
            listed = Tags(page[page.index('id="archive"'):])
            links = [a["href"][1:] for a in listed.named("a") if a.get("class") == "row"]
            opens = [a["id"] for a in listed.named("details") if "id" in a]
            self.assertEqual(sorted(links), sorted(d.TOLD))
            self.assertEqual(sorted(links + opens), sorted(e["slug"] for e in self.entries))

    def test_every_link_inside_the_page_leads_somewhere(self):
        for _, page in self.each():
            tags = Tags(page)
            ids = {a["id"] for _, a in tags.all if "id" in a}
            for a in tags.named("a"):
                if a["href"].startswith("#"):
                    self.assertIn(a["href"][1:], ids)

    def test_the_words_of_every_entry_are_in_the_page_itself(self):
        vi = d.load_vi_strings()
        for rel, page in self.each():
            tr = d.make_tr("vi" if rel.startswith("vi/") else "en", vi)
            for e in self.entries:
                for j, words in enumerate(e["body"], 1):
                    if isinstance(words, str):
                        self.assertIn(d.inline(tr(f"{e['slug']}.p{j}", words)), page, e["slug"])

    def test_the_page_opens_on_a_photograph_and_only_that_one_loads_at_once(self):
        for _, page in self.each():
            first, *others = Tags(in_main(page)).named("img")
            self.assertLess(in_main(page).index("<img"), in_main(page).index("<h1"))
            self.assertEqual(first.get("fetchpriority"), "high")
            self.assertNotIn("loading", first)
            self.assertIn(f'<link rel="preload" as="image" href="{first["src"]}"', page)
            for img in others:
                self.assertEqual(img.get("loading"), "lazy", img["src"])

    def test_every_picture_is_here_with_its_real_size_and_a_description(self):
        for _, page in self.each():
            for img in Tags(in_main(page)).named("img"):
                files = [img["src"]] + [s.split()[0] for s in img.get("srcset", "").split(",") if s]
                for file in files:
                    self.assertTrue((ROOT / file.lstrip("/")).is_file(), file)
                if img["src"].endswith(".jpg"):
                    size = d.jpeg_size(ROOT / img["src"].lstrip("/"))
                    self.assertEqual((int(img["width"]), int(img["height"])), size, img["src"])
                # Only the small pictures beside a title in the list repeat what is already said.
                self.assertEqual(img["alt"] == "", "/thumb/" in img["src"], img["src"])

    def test_both_languages_have_the_same_parts(self):
        shapes = [[(tag, a.get("id"), a.get("class"), a.get("src") if tag == "img" else None)
                   for tag, a in Tags(in_main(page)).all] for page in self.pages.values()]
        self.assertEqual(*shapes)

    def test_a_shared_link_shows_a_photograph(self):
        for rel, page in self.each():
            meta = {a.get("property") or a.get("name"): a["content"] for a in Tags(page).named("meta") if "content" in a}
            self.assertEqual(meta["og:url"], "https://fondercam.online/" + rel.removesuffix("index.html"))
            self.assertEqual(meta["og:description"], meta["description"])
            self.assertEqual(meta["twitter:card"], "summary_large_image")
            picture = ROOT / meta["og:image"].removeprefix("https://fondercam.online/")
            self.assertEqual(d.jpeg_size(picture), (1200, 630))
            self.assertEqual((meta["og:image:width"], meta["og:image:height"]), ("1200", "630"))

    def test_the_pages_on_disk_are_current(self):
        for rel, page in self.each():
            self.assertEqual((ROOT / rel).read_text(encoding="utf-8"), page, f"{rel} is stale: run tools/build_diary.py")


class ControlTests(unittest.TestCase):
    """Every moving part is an ordinary control: a button that says whether it is chosen, or a range
    input. The script only makes them work, so what the reader hears matches what they see."""
    PICTURE = "img/front/glow-on.jpg"

    def test_a_switch_has_a_button_for_every_picture_and_says_which_is_chosen(self):
        out = d.switch([(self.PICTURE, "The first", "One", "the note"), (self.PICTURE, "The second", "Two", "")],
                       "Recipe", "Tap a name.")
        tags = Tags(out)
        self.assertEqual([b["aria-pressed"] for b in tags.named("button")], ["true", "false"])
        self.assertEqual([i["alt"] for i in tags.named("img")], ["The first", "The second"])
        self.assertIn('role="group" aria-label="Recipe"', out)
        self.assertIn("One <span>the note</span></button>", out)

    def test_a_switch_names_each_picture_for_a_page_without_the_script(self):
        out = d.switch([(self.PICTURE, "", "One", ""), (self.PICTURE, "", "Two", "")], "Recipe", "")
        self.assertEqual([a["data-name"] for a in Tags(out).named("div") if "data-name" in a], ["One", "Two"])

    def test_a_before_and_after_is_moved_by_a_range_input(self):
        out = d.slider((self.PICTURE, "Without it", "Off"), (self.PICTURE, "With it", "On"), "How much shows", "A caption.")
        self.assertIn('<input type="range" min="0" max="100" value="50" aria-label="How much shows">', out)
        self.assertEqual([i["alt"] for i in Tags(out).named("img")], ["Without it", "With it"])

    def test_the_date_on_a_photograph_is_drawn_digit_by_digit(self):
        out = d.stamp("2026-12-25")
        self.assertEqual(out.count("<path"), len("25" "12" "'26"))
        self.assertIn('aria-hidden="true"', out)


class TranslationTests(unittest.TestCase):
    """The Vietnamese page is built from diary/strings.vi.csv. The owner's text always wins; until there
    is one the draft stands in, so the page can be read in place, and the build says how many still wait."""

    def strings(self, *rows):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "diary").mkdir()
            lines = ["key,english,draft_vietnamese,your_vietnamese", *rows]
            (Path(tmp) / "diary/strings.vi.csv").write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
            return d.load_vi_strings(tmp), d.waiting(tmp)

    def test_the_owners_text_wins_over_the_draft(self):
        self.assertEqual(self.strings("a.title,Hello,Nháp,Của mình"), ({"a.title": "Của mình"}, []))

    def test_a_draft_stands_in_until_the_owner_has_written_theirs(self):
        self.assertEqual(self.strings("a.title,Hello,Nháp,"), ({"a.title": "Nháp"}, ["a.title"]))

    def test_a_row_with_neither_fails(self):
        with self.assertRaises(SystemExit):
            self.strings("a.title,Hello,,")

    def test_the_file_has_one_row_for_every_string_and_its_english_is_the_pages(self):
        used = {}
        with mock.patch.object(d, "make_tr", lambda lang, vi: lambda key, source: used.setdefault(key, source)):
            chapters, entries = d.load()
            d.render(chapters, entries, "vi", {})
        with (ROOT / "diary/strings.vi.csv").open(encoding="utf-8-sig", newline="") as f:
            rows = [(r["key"], r["english"]) for r in csv.DictReader(f)]
        self.assertEqual(len(rows), len(dict(rows)))
        self.assertEqual(dict(rows), used)


class NameTests(unittest.TestCase):
    """The diary names no real film and no camera, and a camera's file names stay out of its captions."""

    def test_a_camera_or_one_of_its_files_fails_the_build(self):
        for words in ("shot on an X-T9", "from DSCF1234", "a roll of Portra 400"):
            with self.assertRaises(SystemExit):
                d.check_names(f"<p>{words}</p>", "the page")

    def test_ordinary_words_pass(self):
        d.check_names("<p>Portraits from across the lake, at 1.4 and at 400.</p>", "the page")
