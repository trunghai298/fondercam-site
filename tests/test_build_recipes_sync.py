import sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_recipes as b


class KeepPhotosTests(unittest.TestCase):
    """--keep-photos: the catalogue grows from the app, the photos already on the site stay."""

    def test_the_scene_strip_and_its_flags_carry_over(self):
        old = {"scene": [{"slug": "no-look"}, {"slug": "ferry", "label": "Ferry", "custom": False}],
               "recipes": [{"id": "ferry", "scene": True}]}
        recipes = [{"id": "ferry"}, {"id": "fogline"}]
        scene = b.carried_scene(recipes, old)
        self.assertEqual(scene, old["scene"])
        self.assertTrue(recipes[0].get("scene"))
        self.assertNotIn("scene", recipes[1])

    def test_no_old_catalogue_means_no_scene(self):
        recipes = [{"id": "ferry"}]
        self.assertEqual(b.carried_scene(recipes, None), [])
        self.assertNotIn("scene", recipes[0])


class HarnessTests(unittest.TestCase):
    def test_every_test_target_is_stripped_even_with_resources(self):
        manifest = """targets: [
        .target(name: "FilmKit"),
        .testTarget(name: "FilmKitTests", dependencies: ["FilmKit"], exclude: ["Golden"], resources: [.copy("Fixtures")]),
        .testTarget(name: "FilmProofTests", dependencies: ["FilmProof", "FilmKit"]),
    ]"""
        out = b.strip_test_targets(manifest)
        self.assertNotIn("testTarget", out)
        self.assertIn('.target(name: "FilmKit"),', out)


class DropTests(unittest.TestCase):
    def test_grain_comes_from_the_recipe_text(self):
        self.assertEqual(b.drop_grain("Base: X\nGrain: 50 / Large\nHalation: 0"), {"strength": 50, "large": True})
        self.assertEqual(b.drop_grain("Grain: 20 / Small"), {"strength": 20, "large": False})
        self.assertEqual(b.drop_grain("Base: X"), {"strength": 0, "large": False})

    def test_flag_reads_its_value(self):
        self.assertEqual(b.flag(["--sync", "--drops", "d.json"], "--drops"), "d.json")
        self.assertIsNone(b.flag(["--drops"], "--drops"))


if __name__ == "__main__":
    unittest.main()
