import re, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent

EN, VI = "privacy/index.html", "vi/privacy/index.html"
SITE = "https://fondercam.online"


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def main_of(rel):
    return re.search(r"<main>.*?</main>", read(rel), re.S).group(0)


class PrivacyPageTests(unittest.TestCase):
    """The policy is hand-written twice, so a change to one language must reach the other."""

    def test_both_languages_have_the_same_structure(self):
        shape = lambda rel: re.findall(r"<(section|h1|h2|h3|p|li|em|code)\b", main_of(rel))
        en, vi = shape(EN), shape(VI)
        for tag in ("section", "h1", "h2", "h3", "p", "li", "code"):
            self.assertEqual(en.count(tag), vi.count(tag), tag)

    def test_both_languages_link_the_same_places(self):
        links = lambda rel: re.findall(r'href="([^"]+)"', main_of(rel))
        self.assertEqual(links(EN), links(VI))

    def test_both_languages_carry_the_same_effective_date(self):
        months = "January February March April May June July August September October November December".split()
        en = re.findall(r"Effective (\d+) (\w+) (\d+)", read(EN))
        vi = re.findall(r"hiệu lực từ ngày (\d+) tháng (\d+) năm (\d+)", read(VI))
        self.assertEqual(len(en), 2)
        self.assertEqual([(d, str(months.index(m) + 1), y) for d, m, y in en], vi)

    def test_each_names_its_language_and_the_other(self):
        for rel, lang, path, other in ((EN, "en", "/privacy/", "/vi/privacy/"), (VI, "vi", "/vi/privacy/", "/privacy/")):
            page = read(rel)
            with self.subTest(page=rel):
                self.assertIn(f'<html lang="{lang}">', page)
                self.assertIn(f'<link rel="canonical" href="{SITE}{path}">', page)
                self.assertIn(f'<link rel="alternate" hreflang="en" href="{SITE}/privacy/">', page)
                self.assertIn(f'<link rel="alternate" hreflang="vi" href="{SITE}/vi/privacy/">', page)
                self.assertRegex(page, rf'<nav class="top">.*<a href="{other}" hreflang="(en|vi)"')

    def test_every_page_links_the_policy_in_its_own_language(self):
        for page in ("index.html", "diary/index.html", "recipes/index.html", "support/index.html", "terms/index.html"):
            self.assertIn('href="/privacy/"', read(page), page)
            self.assertNotIn('href="/vi/privacy/"', read(page), page)
        for page in ("vi/index.html", "vi/diary/index.html", "vi/recipes/index.html", "vi/support/index.html"):
            self.assertIn('href="/vi/privacy/"', read(page), page)
            self.assertNotIn('href="/privacy/"', read(page), page)


if __name__ == "__main__":
    unittest.main()
