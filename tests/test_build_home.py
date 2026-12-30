import json, re, sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_home as b

BASE = {"stage": "follow", "filmCount": 39,
        "instagram": "https://www.instagram.com/fonder.app",
        "threads": "https://www.threads.com/@fonder.app",
        "testflight": "", "appstore": ""}
S = {"action_follow_title": "TestFlight opens soon", "action_follow_body": "Follow Fonder to get the link first.",
     "action_instagram": "Instagram", "action_threads": "Threads",
     "action_testflight": "Join the beta", "action_testflight_note": "Places are limited.",
     "action_appstore_alt": "Download on the App Store"}

class ConfigTests(unittest.TestCase):
    def test_follow_is_valid(self):
        b.validate_config(dict(BASE))
    def test_unknown_stage_refused(self):
        with self.assertRaisesRegex(b.BuildError, "stage"):
            b.validate_config(dict(BASE, stage="beta"))
    def test_testflight_needs_its_link(self):
        with self.assertRaisesRegex(b.BuildError, "testflight"):
            b.validate_config(dict(BASE, stage="testflight"))
    def test_appstore_needs_its_link(self):
        with self.assertRaisesRegex(b.BuildError, "appstore"):
            b.validate_config(dict(BASE, stage="appstore"))
    def test_links_must_be_https(self):
        with self.assertRaisesRegex(b.BuildError, "https"):
            b.validate_config(dict(BASE, instagram="http://instagram.com/x"))
    def test_film_count_positive_int(self):
        with self.assertRaisesRegex(b.BuildError, "filmCount"):
            b.validate_config(dict(BASE, filmCount="39"))
    def test_repo_config_is_valid(self):
        cfg = b.load_config(ROOT / "config.json")
        # Fonder 1.0 went live on 26 Nov 2026: the page offers the App Store.
        self.assertEqual(cfg["stage"], "appstore")
        self.assertEqual(cfg["appstore"], "https://apps.apple.com/app/apple-store/id6836679617?pt=129830809&ct=site-home&mt=8")
        self.assertEqual(cfg["instagram"], "https://www.instagram.com/fonder.app")
        self.assertEqual(cfg["threads"], "https://www.threads.com/@fonder.app")

    def test_appstore_stage_refused_without_badge_art(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "img/home").mkdir(parents=True)
            with self.assertRaisesRegex(b.BuildError, "app-store-badge"):
                b.validate_config(dict(BASE, stage="appstore", appstore="https://apps.apple.com/app/id1"), root=root)

    def test_appstore_stage_allowed_once_badge_art_exists(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "img/home").mkdir(parents=True)
            (root / "img/home/app-store-badge.svg").write_text("<svg></svg>")
            b.validate_config(dict(BASE, stage="appstore", appstore="https://apps.apple.com/app/id1"), root=root)

class ConsentTests(unittest.TestCase):
    def test_ga4_id_must_look_like_one(self):
        for bad in ["", "UA-123", "G-", "g-xy9h5lmrp0", "G-XY9H5LMRP0 "]:
            with self.assertRaisesRegex(b.BuildError, "ga4", msg=bad):
                b.validate_config(dict(BASE, ga4=bad))
        b.validate_config(dict(BASE, ga4="G-XY9H5LMRP0"))

    def test_repo_consent_matches_config_on_every_page(self):
        b.check_consent(ROOT, b.load_config(ROOT / "config.json"))

    def test_consent_id_mismatch_refused(self):
        import tempfile, shutil
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "home").mkdir()
            (root / "home/consent.js").write_text("const ID = 'G-AAAAAAAAAA';")
            with self.assertRaisesRegex(b.BuildError, "consent.js"):
                b.check_consent(root, dict(BASE, ga4="G-XY9H5LMRP0"))

    def test_banner_buttons_are_named_in_both_languages(self):
        for page in b.build(ROOT).values():
            m = re.search(r'<div class="consent-bar" hidden>(.*?)</div>', page, re.S)
            self.assertIsNotNone(m)
            names = re.findall(r'<button class="consent-(?:yes|no)" type="button">([^<]+)</button>', m.group(1))
            self.assertEqual(len(names), 2)
            self.assertTrue(all(n.strip() for n in names))

    def test_nothing_from_google_in_the_markup(self):
        for rel in b.CONSENT_PAGES:
            self.assertNotIn("googletagmanager", (ROOT / rel).read_text(encoding="utf-8"), rel)


class StringTests(unittest.TestCase):
    def test_parity_names_missing_keys(self):
        with self.assertRaisesRegex(b.BuildError, "only in en: b"):
            b.check_parity({"a": "1", "b": "2"}, {"a": "1"})
    def test_repo_strings_have_parity(self):
        en = json.loads((ROOT / "home/strings.en.json").read_text())
        vi = json.loads((ROOT / "home/strings.vi.json").read_text())
        b.check_parity(en, vi)
    def test_forbidden_names_refused(self):
        for bad in ["Portra 400 look", "like Classic Chrome", "KODAK", "Superia"]:
            with self.assertRaises(b.BuildError, msg=bad):
                b.check_names({"k": bad})
    def test_repo_strings_have_no_forbidden_names(self):
        for lang in ("en", "vi"):
            b.check_names(json.loads((ROOT / f"home/strings.{lang}.json").read_text()))

class FillTests(unittest.TestCase):
    def test_escapes_plain_values(self):
        self.assertEqual(b.fill("<p>{{t}}</p>", {"t": "a < b & c"}), "<p>a &lt; b &amp; c</p>")
    def test_html_keys_pass_through(self):
        self.assertEqual(b.fill("{{x_html}}", {"x_html": "<em>hi</em>"}), "<em>hi</em>")
    def test_unknown_key_refused(self):
        with self.assertRaisesRegex(b.BuildError, "nope"):
            b.fill("{{nope}}", {})
    def test_nested_values(self):
        self.assertEqual(b.fill("{{a}}", {"a": "{{n}} films", "n": "39"}), "39 films")

class ActionTests(unittest.TestCase):
    def test_follow_links_both_accounts(self):
        h = b.action_html(dict(BASE), S)
        self.assertIn('href="https://www.instagram.com/fonder.app"', h)
        self.assertIn('href="https://www.threads.com/@fonder.app"', h)
        self.assertIn("TestFlight opens soon", h)
    def test_testflight_button(self):
        h = b.action_html(dict(BASE, stage="testflight", testflight="https://testflight.apple.com/join/ABC"), S)
        self.assertIn('href="https://testflight.apple.com/join/ABC"', h)
        self.assertIn("Join the beta", h)
    def test_appstore_badge(self):
        h = b.action_html(dict(BASE, stage="appstore", appstore="https://apps.apple.com/app/id1"), S)
        self.assertIn('href="https://apps.apple.com/app/id1"', h)
        self.assertIn('alt="Download on the App Store"', h)
    def test_external_links_are_safe(self):
        h = b.action_html(dict(BASE), S)
        self.assertEqual(h.count('rel="noopener"'), h.count("<a "))

class PageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = b.build(ROOT)
        cls.en = cls.pages["index.html"]
        cls.vi = cls.pages["vi/index.html"]

    def test_both_pages_built(self):
        self.assertEqual(sorted(self.pages), ["index.html", "vi/index.html"])

    def test_lang_and_hreflang(self):
        self.assertIn('<html lang="en"', self.en)
        self.assertIn('<html lang="vi"', self.vi)
        for page in (self.en, self.vi):
            self.assertIn('hreflang="en" href="https://fondercam.online/"', page)
            self.assertIn('hreflang="vi" href="https://fondercam.online/vi/"', page)
            self.assertIn('hreflang="x-default" href="https://fondercam.online/"', page)

    def test_no_placeholder_left(self):
        for page in (self.en, self.vi):
            self.assertNotIn("{{", page)

    def test_every_chapter_present(self):
        for page in (self.en, self.vi):
            for i in range(5):
                self.assertIn(f'id="ch{i}"', page)

    def test_film_count_filled(self):
        # "40+": a floor that stays true as films are added, not a count that goes stale.
        self.assertIn("40+ films", self.en)
        self.assertIn("40+ màu phim", self.vi)
        self.assertNotIn("42 films", self.en)

    def test_app_structured_data(self):
        for page, lang, home in ((self.en, "en", "https://fondercam.online/"), (self.vi, "vi", "https://fondercam.online/vi/")):
            blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
            self.assertEqual(len(blocks), 1)
            data = json.loads(blocks[0])
            self.assertEqual(data["@type"], "MobileApplication")
            self.assertEqual(data["name"], "Fonder")
            self.assertEqual(data["operatingSystem"], "iOS")
            self.assertEqual(data["applicationCategory"], "PhotographyApplication")
            self.assertEqual(data["inLanguage"], lang)
            self.assertEqual(data["url"], home)
            self.assertTrue(data["downloadUrl"].startswith("https://apps.apple.com/app/apple-store/id6836679617"))
            self.assertEqual(data["offers"], {"@type": "Offer", "price": "0", "priceCurrency": "USD"})
            self.assertIn("40+", data["description"])
            self.assertNotIn("aggregateRating", data)   # no rating is claimed that the page cannot show

    def test_action_slot_filled(self):
        for page, alt in ((self.en, "Download on the App Store"), (self.vi, "Tải về trên App Store")):
            self.assertIn('data-stage="appstore"', page)
            # The site-home campaign link, so App Store Connect counts the site's downloads.
            self.assertIn('href="https://apps.apple.com/app/apple-store/id6836679617?pt=129830809&amp;ct=site-home&amp;mt=8"', page)
            self.assertIn(f'src="/img/home/app-store-badge.svg" width="156" height="52" alt="{alt}"', page)

    def test_every_image_sized_and_described(self):
        for page in (self.en, self.vi):
            for tag in re.findall(r"<img\b[^>]*>", page):
                self.assertRegex(tag, r'width="\d+"', tag)
                self.assertRegex(tag, r'height="\d+"', tag)
                m = re.search(r'alt="([^"]*)"', tag)
                self.assertIsNotNone(m, tag)
                if not m.group(1):
                    self.assertIn('aria-hidden="true"', tag, tag)

    def test_scripts_deferred(self):
        # A module script is deferred by the spec, so it needs no attribute.
        for tag in re.findall(r"<script\b[^>]*src=[^>]*>", self.en):
            if 'type="module"' not in tag:
                self.assertIn("defer", tag)

    def test_hero3d_hooks(self):
        for rel in ("index.html", "vi/index.html"):
            page = self.pages[rel]
            canvas = re.search(r'<canvas class="hero3d-canvas"[^>]*>', page).group(0)
            self.assertIn('aria-hidden="true"', canvas)
            self.assertIn('data-film="lost-summer-neg"', canvas)
            self.assertIn('data-frames="cityneg,siesta,augustroll,fogline,folio"', canvas)
            self.assertIn('data-develop="augustroll"', canvas)
            self.assertIn('August Roll 400 · Lost Summer Neg', page)
            self.assertIn('<script type="module" src="/home/hero3d.js', page)
            self.assertIn('/img/home/canisters/lost-summer-neg.webp', page)
            # The board the canister is pulled out of: its slot in board pixels, and the empty slot it leaves.
            self.assertRegex(page, r'<img class="board-photo"[^>]*width="1280" height="2186"[^>]*data-slot="792.7,1500.9,250.6">')
            self.assertIn('<img class="board-slot" src="/img/home/board/board-slot.webp"', page)

    def test_hero3d_config_rejects_unknown_frame(self):
        cfg = json.loads((b.ROOT / "config.json").read_text())
        cfg["hero3d"] = dict(cfg["hero3d"], frames=["cityneg", "siesta", "nope", "fogline"], develop="nope")
        with self.assertRaises(b.BuildError):
            b.hero3d_values(cfg)

    def test_pages_are_current(self):
        for rel, content in self.pages.items():
            self.assertEqual((ROOT / rel).read_text(encoding="utf-8"), content,
                             f"{rel} is stale: run python3 tools/build_home.py")


@unittest.skipUnless(__import__("os").environ.get("HOME_SHOTS"), "set HOME_SHOTS=1 to run the browser checks")
class BrowserTests(unittest.TestCase):
    def test_consent_decision(self):
        import subprocess
        out = subprocess.run([sys.executable, str(ROOT / "tools/shots.py"), "--consent"],
                             capture_output=True, text=True, check=True).stdout
        self.assertNotIn("FAIL", out)
        self.assertEqual(out.count("ok "), 8, out)

    def test_app_banner_decision_and_bar(self):
        import subprocess
        out = subprocess.run([sys.executable, str(ROOT / "tools/shots.py"), "--app-banner"],
                             capture_output=True, text=True, check=True).stdout
        self.assertNotIn("FAIL", out)
        self.assertEqual(out.count("ok "), 25, out)

    def test_nothing_overflows_at_390_in_vietnamese(self):
        import subprocess
        out = subprocess.run([sys.executable, str(ROOT / "tools/shots.py"), "--overflow", "/vi/", "390"],
                             capture_output=True, text=True, check=True).stdout
        self.assertEqual(out.strip(), "overflow: none")


class ImageTests(unittest.TestCase):
    def test_images_pass_the_check(self):
        b.check_images(ROOT)

    def test_check_refuses_exif(self):
        import tempfile, shutil
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); (root / "img/home").mkdir(parents=True)
            # A minimal JPEG with an APP1 Exif segment, then SOF0 1x1.
            data = (b"\xff\xd8" + b"\xff\xe1\x00\x08Exif\x00\x00"
                    + b"\xff\xc0\x00\x0b\x08\x00\x01\x00\x01\x01\x01\x11\x00" + b"\xff\xd9")
            (root / "img/home/x.jpg").write_bytes(data)
            with self.assertRaisesRegex(b.BuildError, "metadata"):
                b.check_images(root)

    def test_every_referenced_image_exists(self):
        for page in b.build(ROOT).values():
            for src in re.findall(r'(?:src|data-src)="(/img/home/[^"]+)"', page):
                self.assertTrue((ROOT / src.lstrip("/")).exists(), src)


_ATTR = re.compile(r'([\w-]+)="([^"]*)"')


def _attrs(tag):
    return dict(_ATTR.findall(tag))


class LazyNoScriptTests(unittest.TestCase):
    def test_every_lazy_image_has_a_matching_noscript_twin(self):
        for page in b.build(ROOT).values():
            lazy_imgs = re.findall(r'<img\b[^>]*data-src="[^"]*"[^>]*>', page)
            self.assertTrue(lazy_imgs)
            pairs = re.findall(r'(<img\b[^>]*data-src="[^"]*"[^>]*>)\s*<noscript>(<img\b[^>]*>)</noscript>', page)
            self.assertEqual(len(pairs), len(lazy_imgs),
                              "every img[data-src] must be immediately followed by a <noscript><img> twin")
            for lazy_tag, noscript_tag in pairs:
                lazy, twin = _attrs(lazy_tag), _attrs(noscript_tag)
                self.assertEqual(twin.get("src"), lazy.get("data-src"), lazy_tag)
                self.assertEqual(twin.get("width"), lazy.get("width"), lazy_tag)
                self.assertEqual(twin.get("height"), lazy.get("height"), lazy_tag)
                self.assertEqual(twin.get("alt", ""), lazy.get("alt", ""), lazy_tag)


class ViPagesTests(unittest.TestCase):
    """The Vietnamese recipes and diary pages: built, in Vietnamese, and paired with English."""
    PAIRS = [("recipes/index.html", "vi/recipes/index.html", "/recipes/", "/vi/recipes/"),
             ("diary/index.html", "vi/diary/index.html", "/diary/", "/vi/diary/")]

    def test_vi_pages_exist_and_declare_their_language(self):
        for en_rel, vi_rel, _, _ in self.PAIRS:
            self.assertIn('<html lang="en">', (ROOT / en_rel).read_text(encoding="utf-8"))
            self.assertIn('<html lang="vi">', (ROOT / vi_rel).read_text(encoding="utf-8"))

    def test_each_pair_carries_hreflang_alternates_and_canonical(self):
        for en_rel, vi_rel, en_url, vi_url in self.PAIRS:
            for rel, self_url in ((en_rel, en_url), (vi_rel, vi_url)):
                page = (ROOT / rel).read_text(encoding="utf-8")
                self.assertIn(f'<link rel="canonical" href="https://fondercam.online{self_url}">', page, rel)
                self.assertIn(f'hreflang="en" href="https://fondercam.online{en_url}"', page, rel)
                self.assertIn(f'hreflang="vi" href="https://fondercam.online{vi_url}"', page, rel)

    def test_language_toggle_links_the_other_page(self):
        for en_rel, vi_rel, en_url, vi_url in self.PAIRS:
            self.assertIn(f'href="{vi_url}" hreflang="vi"', (ROOT / en_rel).read_text(encoding="utf-8"))
            self.assertIn(f'href="{en_url}" hreflang="en"', (ROOT / vi_rel).read_text(encoding="utf-8"))

    def test_vi_recipes_build_fails_on_a_missing_key(self):
        sys.path.insert(0, str(ROOT / "tools"))
        import build_recipes as br
        tr = br.make_tr("vi", {})
        with self.assertRaisesRegex(b.BuildError, "missing key"):
            tr("hero.title", "What a recipe is")

    def test_vi_homepage_links_vi_recipes_and_diary(self):
        vi = (ROOT / "vi/index.html").read_text(encoding="utf-8")
        self.assertIn('href="/vi/recipes/"', vi)
        self.assertIn('href="/vi/diary/"', vi)


class AppBannerTests(unittest.TestCase):
    """The App Store banner on every page: Apple's Smart App Banner meta for Safari on iPhone and iPad,
    and the site's own bar above the header for every other browser, linking the site-banner campaign."""
    HREF = 'href="https://apps.apple.com/app/apple-store/id6836679617?pt=129830809&amp;ct=site-banner&amp;mt=8"'

    @classmethod
    def setUpClass(cls):
        cls.pages = {rel: (ROOT / rel).read_text(encoding="utf-8") for rel in b.CONSENT_PAGES}

    @staticmethod
    def bar(page):
        return re.search(r'<aside class="app-banner".*?</aside>', page, re.S).group(0)

    def test_every_page_passes_the_check(self):
        b.check_app_banner(ROOT)

    def test_the_smart_app_banner_meta_is_in_every_head_once(self):
        for rel, page in self.pages.items():
            head, body = page.split("</head>", 1)
            self.assertEqual(head.count('<meta name="apple-itunes-app" content="app-id=6836679617">'), 1, rel)
            self.assertNotIn("apple-itunes-app", body, rel)

    def test_the_bar_links_the_site_banner_campaign_escaped_once(self):
        self.assertEqual(b.APP_BANNER_HREF,
                         "https://apps.apple.com/app/apple-store/id6836679617?pt=129830809&ct=site-banner&mt=8")
        for rel, page in self.pages.items():
            bar = self.bar(page)
            self.assertIn(f'{self.HREF} target="_blank" rel="noopener"', bar, rel)
            self.assertNotIn("&amp;amp;", bar, rel)

    def test_the_bar_comes_before_the_header(self):
        for rel, page in self.pages.items():
            body = page.split("<body", 1)[1]
            header = min(i for i in (body.find('<header class="site-nav">'), body.find('<nav class="top">')) if i >= 0)
            self.assertLess(body.index('<aside class="app-banner"'), header, rel)

    def test_the_bar_and_its_close_button_are_named(self):
        for rel, page in self.pages.items():
            s = b.banner_strings("vi" if rel.startswith("vi/") else "en")
            bar = self.bar(page)
            self.assertTrue(bar.startswith('<aside class="app-banner" aria-label="App Store">'), rel)
            self.assertIn(f'<button class="app-banner-close" type="button" aria-label="{s["banner_close"]}">', bar, rel)
            self.assertRegex(bar, r'<img src="/icon\.png\?v=2" width="\d+" height="\d+" alt="" aria-hidden="true">')

    def test_vietnamese_reuses_reviewed_strings(self):
        vi = json.loads((ROOT / "home/strings.vi.json").read_text(encoding="utf-8"))
        self.assertEqual(vi["banner_title"], vi["action_appstore_alt"])   # the badge's "Tải về trên App Store"
        self.assertEqual(vi["banner_close"], vi["lang_bar_no"])           # the language bar's "Đóng"
        self.assertIn(f'<div class="eyebrow">Fonder · {vi["banner_sub"]}</div>',
                      (ROOT / "vi/support/index.html").read_text(encoding="utf-8"))   # the support page's eyebrow
        for rel in ("vi/index.html", "vi/diary/index.html", "vi/recipes/index.html", "vi/support/index.html"):
            self.assertIn("<b>Tải về trên App Store</b>", self.pages[rel], rel)

    def test_the_bar_stays_hidden_until_the_head_script_shows_it(self):
        css = (ROOT / "home/app-banner.css").read_text(encoding="utf-8")
        self.assertIn(".app-banner{display:none}", css)
        self.assertIn("html.show-app-banner .app-banner{display:block}", css)
        self.assertIn("root.classList.add('show-app-banner')", b.APP_BANNER_HEAD)
        # Nothing from another site: neither the look nor the script names any address.
        self.assertEqual(re.findall(r"https?://[^\s\"')]+", css + b.APP_BANNER_HEAD), [])
        self.assertNotIn("url(", css)

    def _copy_site(self, root):
        import shutil
        for rel in b.CONSENT_PAGES + ["home/strings.en.json", "home/strings.vi.json"]:
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / rel, root / rel)

    def test_check_refuses_a_page_without_the_bar_or_the_meta(self):
        import tempfile
        for rel, cut in (("privacy/index.html", r'<aside class="app-banner".*?</aside>'),
                         ("terms/index.html", r'<meta name="apple-itunes-app"[^>]*>')):
            with tempfile.TemporaryDirectory() as d:
                root = Path(d)
                self._copy_site(root)
                page = root / rel
                page.write_text(re.sub(cut, "", page.read_text(encoding="utf-8"), count=1, flags=re.S), encoding="utf-8")
                with self.assertRaisesRegex(b.BuildError, re.escape(rel)):
                    b.check_app_banner(root)

    def test_check_refuses_a_bar_in_the_wrong_language(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self._copy_site(root)
            page = root / "vi/support/index.html"
            en_bar = b.app_banner_html(b.banner_strings("en"))
            page.write_text(re.sub(r'<aside class="app-banner".*?</aside>', lambda m: en_bar,
                                   page.read_text(encoding="utf-8"), flags=re.S), encoding="utf-8")
            with self.assertRaisesRegex(b.BuildError, "vi/support/index.html"):
                b.check_app_banner(root)


class SliderTests(unittest.TestCase):
    def test_slider_is_a_labelled_range(self):
        for page in b.build(ROOT).values():
            m = re.search(r'<input type="range"[^>]*>', page)
            self.assertIsNotNone(m)
            self.assertRegex(m.group(0), r'aria-label="[^"]+"')
            self.assertIn('min="0"', m.group(0)); self.assertIn('max="100"', m.group(0))


if __name__ == "__main__":
    unittest.main()


class WhyCycleTests(unittest.TestCase):
    def test_each_word_of_the_loop_is_its_own_span_and_the_arrows_are_hidden(self):
        out = b.why_cycle_html("Shoot. Check. Delete. Reshoot. Edit. Post.")
        self.assertEqual(re.findall(r'<span class="wc">([^<]*)</span>', out),
                         ["Shoot.", "Check.", "Delete.", "Reshoot.", "Edit.", "Post."])
        arrows = re.findall(r'<span class="wa[^"]*"[^>]*>', out)
        self.assertEqual(len(arrows), 6)
        self.assertTrue(all('aria-hidden="true"' in a for a in arrows))

    def test_vietnamese_words_with_spaces_stay_whole_and_text_is_escaped(self):
        out = b.why_cycle_html("Chụp. Xem lại. Xóa. Chụp lại. Chỉnh. Đăng. <b>")
        words = re.findall(r'<span class="wc">([^<]*)</span>', out)
        self.assertEqual(words[:6], ["Chụp.", "Xem lại.", "Xóa.", "Chụp lại.", "Chỉnh.", "Đăng."])
        self.assertNotIn("<b>", out)


class DiaryExcerptTests(unittest.TestCase):
    def test_excerpt_is_the_opening_sentences_as_plain_text_within_the_limit(self):
        text = "Fonder 1.0 is on the App Store. I sent it to [Apple](https://apple.com) on 25 November. " + "Then " * 30 + "end."
        self.assertEqual(b.diary_excerpt(text), "Fonder 1.0 is on the App Store. I sent it to Apple on 25 November.")

    def test_a_long_first_sentence_stands_alone_and_markup_goes(self):
        self.assertEqual(b.diary_excerpt("It **shipped** with `code`. " + "x" * 120 + "."), "It shipped with code.")

    def test_cards_carry_an_excerpt_in_each_language(self):
        for lang in ("en", "vi"):
            out = b.diary_cards_html(lang)
            self.assertEqual(out.count('class="dc-excerpt"'), 3, lang)
        self.assertIn("Fonder 1.0 ra mắt", b.diary_cards_html("vi"))
