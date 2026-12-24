import json, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import challenge_post as c


class FakeAPI:
    """Stands in for Meta: records every call and answers the way the two APIs do."""
    def __init__(self, status="FINISHED", item_states=(), video_states=()):
        self.calls, self.status, self.threads, self.media = [], status, 0, 0
        self.item_states = list(item_states)   # what a carousel item answers first; FINISHED after that
        self.video_states = list(video_states)   # what a Threads video container answers first; FINISHED after that

    def __call__(self, method, url, params=None):
        self.calls.append((method, url, dict(params or {})))
        if url.endswith("/threads"):
            self.threads += 1
            return {"id": f"T-item{self.threads}" if (params or {}).get("is_carousel_item") else "T-container"}
        if url.endswith("/threads_publish"): return {"id": "T-post"}
        if url.endswith("/media"):
            self.media += 1
            return {"id": f"I-item{self.media}" if (params or {}).get("is_carousel_item") else "I-container"}
        if url.endswith("/media_publish"): return {"id": "I-post"}
        if "I-container" in url: return {"status_code": self.status}
        if "T-container" in url:
            state = self.video_states.pop(0) if self.video_states else "FINISHED"
            return {"status": state, "error_message": "bad codec"} if state == "ERROR" else {"status": state}
        if "-item" in url:
            state = self.item_states.pop(0) if self.item_states else "FINISHED"
            return {"status": state} if "T-item" in url else {"status_code": state}
        raise AssertionError(f"unexpected call {method} {url}")

    def posts(self): return [u.rsplit("/", 1)[1] for m, u, _ in self.calls if m == "POST"]


ENV = {"FONDER_THREADS_USER_ID": "111", "FONDER_THREADS_TOKEN": "tt",
       "FONDER_IG_USER_ID": "222", "FONDER_IG_TOKEN": "it"}


class DayFileTests(unittest.TestCase):
    def test_first_line_is_the_recipe_and_the_rest_is_kept_as_written(self):
        recipe, lines = c.parse_day("Harvest 400\n\nthis one was made for autumn.\nwarm light, dry tones, and that soft seasonal feeling.\n")
        self.assertEqual(recipe, "Harvest 400")
        self.assertEqual(lines, ["this one was made for autumn.", "warm light, dry tones, and that soft seasonal feeling."])

    def test_a_file_without_a_recipe_or_without_lines_is_refused(self):
        for text in ("", "\n\n", "Harvest 400\n", "Harvest 400\n\n   \n"):
            with self.assertRaises(c.ChallengeError): c.parse_day(text)

    def test_caption_has_the_header_and_the_sign_off(self):
        text = c.caption(6, "Harvest 400", ["this one was made for autumn.", "warm light, dry tones, and that soft seasonal feeling."])
        self.assertEqual(text, "Day 06/30 — Harvest 400\nthis one was made for autumn.\n"
                               "warm light, dry tones, and that soft seasonal feeling.\niPhone 16 Pro + Fonder.")

    def test_instagram_caption_has_no_day_count_and_ends_with_the_hashtags(self):
        text = c.instagram_caption("Harvest 400", ["this one was made for autumn."])
        self.assertEqual(text, "Harvest 400\nthis one was made for autumn.\niPhone 16 Pro + Fonder.\n\n#fondercam #filmlook #shotoniphone #iphonephotography #indiedev")

    def test_instagram_has_three_to_five_hashtags(self):
        tags = c.INSTAGRAM_HASHTAGS.split()
        self.assertTrue(3 <= len(tags) <= 5, "Instagram counts no more than five")
        self.assertTrue(all(tag.startswith("#") for tag in tags)); self.assertEqual(len(set(tags)), len(tags))

    def test_threads_caption_has_no_hashtags(self):
        self.assertNotIn("#", c.caption(6, "Harvest 400", ["this one was made for autumn."]))

    def test_day_must_be_in_the_challenge(self):
        for day in (0, 31, -1):
            with self.assertRaises(c.ChallengeError): c.caption(day, "Harvest 400", ["a line."])

    def test_a_caption_too_long_for_threads_is_refused(self):
        with self.assertRaises(c.ChallengeError): c.caption(1, "Harvest 400", ["x" * 500])


class ImageTests(unittest.TestCase):
    def test_instagram_canvas_pads_a_tall_photo_to_four_by_five(self):
        self.assertEqual(c.instagram_canvas(1000, 1500), (1200, 1500))   # 2:3 is taller than 4:5
        self.assertEqual(c.instagram_canvas(1200, 1500), (1200, 1500))   # 4:5 already
        self.assertEqual(c.instagram_canvas(1500, 1000), (1500, 1000))   # 3:2 is inside the range

    def test_instagram_canvas_pads_a_very_wide_photo_to_the_widest_allowed(self):
        w, h = c.instagram_canvas(3000, 1000)
        self.assertEqual(w, 3000)
        self.assertAlmostEqual(w / h, 1.91, places=2)

    def test_scaled_keeps_the_long_edge_within_the_limit(self):
        self.assertEqual(c.scaled(4000, 6000, 1440), (960, 1440))
        self.assertEqual(c.scaled(800, 600, 1440), (800, 600))

    def test_public_urls_are_on_the_site(self):
        self.assertEqual(c.public_urls(6), [("https://fondercam.online/img/challenge/day-06.jpg",
                                              "https://fondercam.online/img/challenge/day-06-ig.jpg")])
        self.assertEqual(c.public_urls(6, 2)[1], ("https://fondercam.online/img/challenge/day-06-2.jpg",
                                                  "https://fondercam.online/img/challenge/day-06-2-ig.jpg"))

    def test_a_post_of_several_photos_shares_the_first_photos_instagram_shape(self):
        # A 3:2 photo then its nearly square recipe card: Instagram shows every photo of a post in
        # the first one's shape, so the photo keeps its own and the card is padded out to it.
        photo, card = (1440, 960), (1440, 1363)
        aspect = c.carousel_aspect([photo, card])
        self.assertAlmostEqual(aspect, 1.5)
        self.assertEqual(c.instagram_canvas(*photo, aspect), photo)
        self.assertEqual(c.instagram_canvas(*card, aspect), (2044, 1363))
        self.assertIsNone(c.carousel_aspect([photo]), "one photo keeps its own shape")
        # A first photo taller than Instagram takes is still padded to 4:5, and the rest follow it.
        self.assertAlmostEqual(c.carousel_aspect([(1000, 1500), (1440, 960)]), 0.8)

    @unittest.skipUnless(shutil.which("sips") and shutil.which("ffmpeg"), "needs sips and ffmpeg")
    def test_a_camera_photo_stored_sideways_comes_out_upright_and_unsquashed(self):
        # Cameras often store a portrait photo as landscape pixels with an EXIF tag saying to turn it.
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            plain = tmp / "plain.jpg"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:s=60x40",
                            "-frames:v", "1", str(plain)], check=True)
            # An Exif segment whose only entry is Orientation 6: turn 90° clockwise to display.
            tiff = b"MM\0*\0\0\0\x08" + b"\0\x01" + b"\x01\x12\0\x03\0\0\0\x01\0\x06\0\0" + b"\0\0\0\0"
            exif = b"Exif\0\0" + tiff
            jpeg = plain.read_bytes()
            sideways = tmp / "sideways.jpg"
            sideways.write_bytes(jpeg[:2] + b"\xff\xe1" + (len(exif) + 2).to_bytes(2, "big") + exif + jpeg[2:])
            out, out_ig = tmp / "out.jpg", tmp / "out-ig.jpg"
            c.prepare_photos([sideways], [(out, out_ig)])
            self.assertEqual(c.photo_size(out), (40, 60))
            self.assertEqual(c.photo_size(out_ig), (48, 60), "padded out to 4:5, not squashed")


class PostingTests(unittest.TestCase):
    def test_threads_creates_a_container_waits_then_publishes(self):
        api, waits = FakeAPI(), []
        post = c.post_threads(ENV, ["https://x/day.jpg"], "caption", api, waits.append)
        self.assertEqual(post, "T-post")
        self.assertEqual(api.calls[0], ("POST", "https://graph.threads.net/v1.0/111/threads",
                                        {"media_type": "IMAGE", "image_url": "https://x/day.jpg", "text": "caption",
                                         "topic_tag": "FonderCam", "access_token": "tt"}))
        self.assertEqual(api.calls[1], ("POST", "https://graph.threads.net/v1.0/111/threads_publish",
                                        {"creation_id": "T-container", "access_token": "tt"}))
        self.assertEqual(waits, [30], "Meta recommends about 30 seconds before publishing")

    def test_instagram_publishes_once_the_container_is_finished(self):
        api = FakeAPI()
        post = c.post_instagram(ENV, ["https://x/day-ig.jpg"], "caption", api, lambda s: None)
        self.assertEqual(post, "I-post")
        self.assertEqual(api.calls[0], ("POST", "https://graph.instagram.com/222/media",
                                        {"image_url": "https://x/day-ig.jpg", "caption": "caption", "access_token": "it"}))
        self.assertEqual(api.calls[-1], ("POST", "https://graph.instagram.com/222/media_publish",
                                         {"creation_id": "I-container", "access_token": "it"}))

    def test_instagram_gives_up_on_a_container_that_errors_or_never_finishes(self):
        for status in ("ERROR", "IN_PROGRESS"):
            api = FakeAPI(status)
            with self.assertRaises(c.ChallengeError): c.post_instagram(ENV, ["https://x/a.jpg"], "caption", api, lambda s: None)
            self.assertNotIn("media_publish", api.posts())

    def test_several_photos_go_out_as_one_carousel_on_both(self):
        api = FakeAPI()
        self.assertEqual(c.post_threads(ENV, ["https://x/1.jpg", "https://x/2.jpg"], "caption", api, lambda s: None), "T-post")
        items = [p for m, u, p in api.calls if u.endswith("/threads")]
        self.assertEqual(items[0], {"media_type": "IMAGE", "image_url": "https://x/1.jpg", "is_carousel_item": "true", "access_token": "tt"})
        self.assertEqual(items[2], {"media_type": "CAROUSEL", "children": "T-item1,T-item2", "text": "caption",
                                    "topic_tag": "FonderCam", "access_token": "tt"})
        api = FakeAPI()
        self.assertEqual(c.post_instagram(ENV, ["https://x/1.jpg", "https://x/2.jpg"], "caption", api, lambda s: None), "I-post")
        items = [p for m, u, p in api.calls if u.endswith("/media")]
        self.assertEqual(items[1], {"image_url": "https://x/2.jpg", "is_carousel_item": "true", "access_token": "it"})
        self.assertEqual(items[2], {"media_type": "CAROUSEL", "children": "I-item1,I-item2", "caption": "caption", "access_token": "it"})


    def test_a_carousel_is_joined_only_once_every_item_is_finished(self):
        # Meta refuses to join items it is still fetching, which is what a real Threads post met.
        for post, joined in ((c.post_threads, "T-post"), (c.post_instagram, "I-post")):
            api, waits = FakeAPI(item_states=["IN_PROGRESS", "FINISHED", "FINISHED", "IN_PROGRESS"]), []
            self.assertEqual(post(ENV, ["https://x/1.jpg", "https://x/2.jpg"], "caption", api, waits.append), joined)
            carousel = next(i for i, (m, u, p) in enumerate(api.calls) if p.get("media_type") == "CAROUSEL")
            asked = [u for m, u, p in api.calls[:carousel] if m == "GET"]
            self.assertEqual(len(asked), 6, "both items are asked about three times before the carousel is made")
            self.assertEqual(waits[:2], [5, 5])

    def test_a_carousel_item_that_fails_or_never_finishes_stops_the_post(self):
        for post in (c.post_threads, c.post_instagram):
            for states in (["ERROR"], ["IN_PROGRESS"] * 100):
                api = FakeAPI(item_states=states)
                with self.assertRaises(c.ChallengeError):
                    post(ENV, ["https://x/1.jpg", "https://x/2.jpg"], "caption", api, lambda s: None)
                self.assertFalse(any(p.get("media_type") == "CAROUSEL" for m, u, p in api.calls))
                self.assertFalse(any("publish" in u for m, u, p in api.calls))


class VideoPostingTests(unittest.TestCase):
    """A video goes out as a Threads video and an Instagram Reel, each published only once Meta has
    processed it."""
    def test_threads_posts_a_video_once_meta_has_processed_it(self):
        api, waits = FakeAPI(video_states=["IN_PROGRESS", "FINISHED"]), []
        post = c.post_threads(ENV, ["https://x/01.mp4"], "caption", api, waits.append, topic="Photographers of Threads", video=True)
        self.assertEqual(post, "T-post")
        self.assertEqual(api.calls[0], ("POST", "https://graph.threads.net/v1.0/111/threads",
                                        {"media_type": "VIDEO", "video_url": "https://x/01.mp4", "text": "caption",
                                         "topic_tag": "Photographers of Threads", "access_token": "tt"}))
        gets = [u for m, u, _ in api.calls if m == "GET"]
        self.assertEqual(len(gets), 2, "asked until it is FINISHED")
        self.assertIn("fields=status%2Cerror_message", gets[0])
        self.assertEqual(api.calls[-1], ("POST", "https://graph.threads.net/v1.0/111/threads_publish",
                                         {"creation_id": "T-container", "access_token": "tt"}))

    def test_a_threads_video_that_fails_or_never_finishes_is_not_published(self):
        for states in (["ERROR"], ["IN_PROGRESS"] * 100):
            api = FakeAPI(video_states=states)
            with self.assertRaises(c.ChallengeError) as caught:
                c.post_threads(ENV, ["https://x/01.mp4"], "caption", api, lambda s: None, video=True)
            self.assertNotIn("threads_publish", api.posts())
        self.assertIn("still processing", str(caught.exception))
        api = FakeAPI(video_states=["ERROR"])
        with self.assertRaises(c.ChallengeError) as caught:
            c.post_threads(ENV, ["https://x/01.mp4"], "caption", api, lambda s: None, video=True)
        self.assertIn("ERROR", str(caught.exception))
        self.assertIn("bad codec", str(caught.exception), "Meta's own reason is passed on")

    def test_instagram_posts_a_reel_shared_to_the_feed_with_the_ai_label(self):
        api = FakeAPI()
        post = c.post_instagram(ENV, ["https://x/01.mp4"], "caption", api, lambda s: None, video=True, ai_generated=True)
        self.assertEqual(post, "I-post")
        self.assertEqual(api.calls[0], ("POST", "https://graph.instagram.com/222/media",
                                        {"media_type": "REELS", "video_url": "https://x/01.mp4", "caption": "caption",
                                         "share_to_feed": "true", "is_ai_generated": "true", "access_token": "it"}))
        self.assertEqual(api.calls[-1], ("POST", "https://graph.instagram.com/222/media_publish",
                                         {"creation_id": "I-container", "access_token": "it"}))

    def test_the_ai_label_goes_on_a_photo_post_too_and_on_nothing_unasked(self):
        api = FakeAPI()
        c.post_instagram(ENV, ["https://x/a.jpg"], "caption", api, lambda s: None, ai_generated=True)
        self.assertEqual(api.calls[0][2].get("is_ai_generated"), "true")
        api = FakeAPI()
        c.post_instagram(ENV, ["https://x/a.jpg"], "caption", api, lambda s: None)
        self.assertNotIn("is_ai_generated", api.calls[0][2])

    def test_a_reel_is_given_ten_minutes_to_process(self):
        api = FakeAPI(status="IN_PROGRESS")
        with self.assertRaises(c.ChallengeError):
            c.post_instagram(ENV, ["https://x/01.mp4"], "caption", api, lambda s: None, video=True)
        self.assertEqual(len([u for m, u, _ in api.calls if m == "GET"]), 10)
        self.assertNotIn("media_publish", api.posts())

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs ffmpeg")
    def test_prepare_video_makes_an_h264_mp4_at_most_1080_wide_with_no_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, out = Path(tmp) / "clip.mov", Path(tmp) / "img/posts/x/01.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=1206x2432:rate=60:duration=1",
                            "-metadata", "location=+21.0285+105.8542/", "-metadata", "title=on the street",
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(source)], check=True)
            c.prepare_video(source, out)
            probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams",
                                               str(out)], check=True, capture_output=True, text=True).stdout)
            video = [s for s in probe["streams"] if s["codec_type"] == "video"][0]
            self.assertEqual((video["codec_name"], video["width"], video["pix_fmt"]), ("h264", 1080, "yuv420p"))
            self.assertEqual(video["height"] % 2, 0)
            tags = {k.lower() for k in probe["format"].get("tags", {})}
            self.assertFalse(tags & {"location", "title", "com.apple.quicktime.location.iso6709"}, tags)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs ffmpeg")
    def test_a_video_longer_than_threads_takes_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "long.mov"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=size=16x16:rate=1:duration=301",
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(source)], check=True)
            with self.assertRaises(c.ChallengeError) as caught:
                c.prepare_video(source, Path(tmp) / "out.mp4")
            self.assertIn("5 minutes", str(caught.exception))


class RunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "challenge/days").mkdir(parents=True)
        (self.root / "challenge/days/06.txt").write_text("Harvest 400\n\nthis one was made for autumn.\n", encoding="utf-8")
        (self.root / "challenge/days/06.jpg").write_bytes(b"not really a photo")
        self.prepared, self.clips = [], []

    def tearDown(self): self.tmp.cleanup()

    def run_it(self, argv, api, live=True, env=ENV, branch="main", changed=""):
        out = []
        self.git = []
        def git(*args):
            self.git.append(args)
            if args[:2] == ("rev-parse", "--abbrev-ref"): return branch
            if args[0] == "status": return changed
            if args[0] == "push": self.pushed = True
            return ""
        code = c.run(argv, root=self.root, env=env, request=api, sleep=lambda s: None, say=out.append,
                     prepare=lambda *a: self.prepared.append(a), prepare_clip=lambda *a: self.clips.append(a),
                     is_live=lambda url: live if live is not None else getattr(self, "pushed", False), git=git)
        return code, "\n".join(out)

    def test_dry_run_prepares_and_prints_and_posts_nothing(self):
        api = FakeAPI()
        code, out = self.run_it(["6", "--dry-run"], api)
        self.assertEqual(code, 0)
        self.assertEqual(api.calls, [], "a dry run never calls Meta")
        self.assertIn("Day 06/30 — Harvest 400", out)
        self.assertIn("https://fondercam.online/img/challenge/day-06.jpg", out)
        self.assertEqual(len(self.prepared), 1)
        self.assertFalse((self.root / "challenge/posted.json").exists())

    def test_posts_to_threads_then_instagram_and_records_it(self):
        api = FakeAPI()
        code, _ = self.run_it(["6"], api)
        self.assertEqual(code, 0)
        self.assertEqual(api.posts(), ["threads", "threads_publish", "media", "media_publish"])
        log = json.loads((self.root / "challenge/posted.json").read_text())
        self.assertEqual(log["06"]["threads"], "T-post"); self.assertEqual(log["06"]["instagram"], "I-post")
        sent = {u.rsplit("/", 1)[1]: p for m, u, p in api.calls if u.endswith(("/threads", "/media"))}
        self.assertEqual(sent["threads"]["text"], "Day 06/30 — Harvest 400\nthis one was made for autumn.\niPhone 16 Pro + Fonder.")
        # The challenge is counted on Threads only.
        self.assertEqual(sent["media"]["caption"],
                         "Harvest 400\nthis one was made for autumn.\niPhone 16 Pro + Fonder.\n\n#fondercam #filmlook #shotoniphone #iphonephotography #indiedev")

    def test_a_day_already_posted_is_not_posted_again(self):
        self.run_it(["6"], FakeAPI())
        api = FakeAPI()
        code, out = self.run_it(["6"], api)
        self.assertEqual(api.calls, []); self.assertEqual(code, 0); self.assertIn("already posted", out)

    def test_only_one_platform_leaves_the_other_for_later(self):
        self.run_it(["6", "--only", "threads"], FakeAPI())
        api = FakeAPI()
        self.run_it(["6"], api)
        self.assertEqual(api.posts(), ["media", "media_publish"], "Threads is done; only Instagram is left")

    def test_refuses_to_post_a_photo_that_is_not_live_on_the_site(self):
        api = FakeAPI()
        code, out = self.run_it(["6"], api, live=False)
        self.assertEqual(code, 1); self.assertEqual(api.calls, [])
        self.assertIn("not live", out)

    def test_refuses_to_post_without_the_tokens(self):
        api = FakeAPI()
        code, out = self.run_it(["6"], api, env={})
        self.assertEqual(code, 1); self.assertEqual(api.calls, [])
        self.assertIn("FONDER_THREADS_TOKEN", out)

    def test_extra_photos_are_found_in_order_and_listed(self):
        (self.root / "challenge/days/06-2.png").write_bytes(b"the recipe card")
        code, out = self.run_it(["6", "--dry-run"], FakeAPI())
        self.assertEqual(code, 0)
        sources, outputs = self.prepared[0]
        self.assertEqual([p.name for p in sources], ["06.jpg", "06-2.png"])
        self.assertEqual(outputs[1][1].name, "day-06-2-ig.jpg")
        self.assertIn("https://fondercam.online/img/challenge/day-06-2.jpg", out)

    def test_without_publish_git_is_never_touched(self):
        self.run_it(["6"], FakeAPI())
        self.assertEqual(self.git, [])

    def test_publish_commits_the_days_files_pushes_waits_then_posts(self):
        api = FakeAPI()
        code, out = self.run_it(["6", "--publish"], api, live=None)   # live only once pushed
        self.assertEqual(code, 0, out)
        writes = [g for g in self.git if g[0] in ("add", "commit", "push")]
        self.assertEqual(writes[0], ("add", "--", "challenge/days/06.txt",
                                     "img/challenge/day-06.jpg", "img/challenge/day-06-ig.jpg"))
        self.assertEqual(writes[1], ("commit", "-m", "feat(challenge): day 06 photos"))
        self.assertEqual(writes[2], ("push", "origin", "main"))
        self.assertEqual(api.posts(), ["threads", "threads_publish", "media", "media_publish"])
        # The log of what was posted is published too, so the next run on any machine knows.
        self.assertEqual(writes[3:], [("add", "--", "challenge/posted.json"),
                                      ("commit", "-m", "chore(challenge): day 06 posted"), ("push", "origin", "main")])

    def test_publish_never_stages_a_source_photo(self):
        # A source photo still carries the camera's metadata, which can include where it was taken.
        (self.root / "challenge/days/06-2.heic").write_bytes(b"x")
        code, out = self.run_it(["6", "--publish"], FakeAPI(), live=None)
        self.assertEqual(code, 0, out)
        staged = [path for g in self.git if g[0] == "add" for path in g[2:]]
        self.assertIn("img/challenge/day-06-2.jpg", staged)
        photos = [path for path in staged if path.startswith("challenge/days/") and not path.endswith(".txt")]
        self.assertEqual(photos, [], "only the day's text may be staged from challenge/days/")

    def test_the_repository_ignores_source_photos(self):
        rules = (c.ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn("challenge/days/*", rules)
        self.assertIn("!challenge/days/*.txt", rules)

    def test_publish_is_refused_off_main_where_a_push_would_publish_nothing(self):
        api = FakeAPI()
        code, out = self.run_it(["6", "--publish"], api, live=False, branch="feat/something")
        self.assertEqual(code, 1); self.assertEqual(api.calls, [])
        self.assertEqual([g for g in self.git if g[0] in ("add", "commit", "push")], [])
        self.assertIn("main", out)

    def test_publish_gives_up_when_the_site_never_shows_the_photos(self):
        api = FakeAPI()
        code, out = self.run_it(["6", "--publish"], api, live=False)
        self.assertEqual(code, 1); self.assertEqual(api.calls, [], "nothing is posted with the photos not live")
        self.assertIn("not live", out)

    def test_a_dry_run_with_publish_commits_nothing(self):
        code, out = self.run_it(["6", "--publish", "--dry-run"], FakeAPI(), live=False)
        self.assertEqual(code, 0)
        self.assertEqual([g for g in self.git if g[0] in ("add", "commit", "push")], [])
        self.assertIn("would commit and push", out)

    def test_a_missing_day_says_which_file_it_wants(self):
        code, out = self.run_it(["7", "--dry-run"], FakeAPI())
        self.assertEqual(code, 1); self.assertIn("challenge/days/07.txt", out)


class ScheduledTests(unittest.TestCase):
    """A day is prepared ahead on a Mac; the scheduled run on GitHub posts whichever day is due."""
    setUp, tearDown, run_it = RunTests.setUp, RunTests.tearDown, RunTests.run_it

    def prepared_day(self, day, photos=1, text="Harvest 400\n\nthis one was made for autumn.\n"):
        (self.root / f"challenge/days/{day:02d}.txt").write_text(text, encoding="utf-8")
        for plain, padded in c.public_paths(day, photos):
            for path in (plain, padded):
                (self.root / path).parent.mkdir(parents=True, exist_ok=True)
                (self.root / path).write_bytes(b"prepared")

    def writes(self): return [g for g in self.git if g[0] in ("add", "commit", "push")]

    def test_the_due_day_is_the_lowest_prepared_day_not_posted_to_both(self):
        for day in (7, 9, 8): self.prepared_day(day)
        (self.root / "challenge/days/06.txt").unlink()
        self.assertEqual(c.due_day(self.root, {}), 7)
        self.assertEqual(c.due_day(self.root, {"07": {"threads": "t", "instagram": "i"}}), 8)
        self.assertEqual(c.due_day(self.root, {"07": {"threads": "t"}}), 7, "Instagram is still owed for day 7")
        done = {f"{d:02d}": {"threads": "t", "instagram": "i"} for d in (7, 8, 9)}
        self.assertIsNone(c.due_day(self.root, done))

    def test_due_posts_the_prepared_day_without_its_source_photos(self):
        (self.root / "challenge/days/06.txt").unlink(); (self.root / "challenge/days/06.jpg").unlink()
        self.prepared_day(8, photos=2); self.prepared_day(9)
        api = FakeAPI()
        code, out = self.run_it(["--due"], api)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.prepared, [], "the scheduled run has no sips and no source photos")
        sent = [p["image_url"] for m, u, p in api.calls if u.endswith("/threads") and "image_url" in p]
        self.assertEqual(sent, ["https://fondercam.online/img/challenge/day-08.jpg",
                                "https://fondercam.online/img/challenge/day-08-2.jpg"])
        log = json.loads((self.root / "challenge/posted.json").read_text())
        self.assertEqual(sorted(log), ["08"], "one day per run")
        self.assertEqual(self.writes(), [("add", "--", "challenge/posted.json"),
                                         ("commit", "-m", "chore(challenge): day 08 posted"), ("push", "origin", "main")])

    def test_due_does_nothing_when_every_prepared_day_is_posted(self):
        (self.root / "challenge/posted.json").write_text(json.dumps({"06": {"threads": "t", "instagram": "i"}}))
        api = FakeAPI()
        code, out = self.run_it(["--due"], api)
        self.assertEqual(code, 0); self.assertEqual(api.calls, []); self.assertEqual(self.writes(), [])
        self.assertIn("Nothing is due", out)

    def test_due_finishes_a_day_that_reached_only_one_platform(self):
        self.prepared_day(6)
        (self.root / "challenge/posted.json").write_text(json.dumps({"06": {"threads": "T-old"}}))
        api = FakeAPI()
        code, out = self.run_it(["--due"], api)
        self.assertEqual(code, 0, out)
        self.assertEqual(api.posts(), ["media", "media_publish"])
        log = json.loads((self.root / "challenge/posted.json").read_text())
        self.assertEqual(log["06"]["threads"], "T-old")

    def test_due_refuses_a_day_whose_photos_are_missing_or_not_live(self):
        api = FakeAPI()
        code, out = self.run_it(["--due"], api)   # day 6 has its text, but nothing under img/challenge/
        self.assertEqual(code, 1); self.assertEqual(api.calls, []); self.assertIn("6 --prepare", out)
        self.prepared_day(6)
        code, out = self.run_it(["--due"], api, live=False)
        self.assertEqual(code, 1); self.assertEqual(api.calls, []); self.assertIn("not live", out)

    def test_due_takes_no_day_and_works_from_main_only(self):
        self.prepared_day(6)
        api = FakeAPI()
        self.assertEqual(self.run_it(["6", "--due"], api)[0], 1)
        self.assertEqual(self.run_it(["--due"], api, branch="feat/something")[0], 1)
        self.assertEqual(self.run_it([], api)[0], 1)
        self.assertEqual(api.calls, [])

    def test_the_log_is_pushed_even_when_the_second_post_fails(self):
        # Without it the next scheduled run, starting from a fresh copy, would post to Threads again.
        self.prepared_day(6)
        api = FakeAPI(status="ERROR")
        code, out = self.run_it(["--due"], api)
        self.assertEqual(code, 1)
        log = json.loads((self.root / "challenge/posted.json").read_text())
        self.assertEqual(log["06"]["threads"], "T-post"); self.assertNotIn("instagram", log["06"])
        self.assertEqual(self.writes()[-1], ("push", "origin", "main"))
        self.assertIn(("add", "--", "challenge/posted.json"), self.writes())

    def test_a_run_that_pushes_reads_the_latest_log_first(self):
        self.prepared_day(6)
        self.run_it(["--due"], FakeAPI())
        self.assertEqual(self.git[:2], [("rev-parse", "--abbrev-ref", "HEAD"),
                                        ("pull", "--rebase", "--autostash", "origin", "main")])

    def test_prepare_pushes_the_days_files_and_posts_nothing(self):
        api = FakeAPI()
        code, out = self.run_it(["6", "--prepare"], api, live=None, changed="?? challenge/days/06.txt")
        self.assertEqual(code, 0, out)
        self.assertEqual(api.calls, [], "--prepare never calls Meta")
        self.assertEqual(self.writes(), [("add", "--", "challenge/days/06.txt", "img/challenge/day-06.jpg", "img/challenge/day-06-ig.jpg"),
                                         ("commit", "-m", "feat(challenge): day 06 photos"), ("push", "origin", "main")])
        self.assertFalse((self.root / "challenge/posted.json").exists())
        self.assertIn("Nothing was posted", out)

    def test_prepare_pushes_a_change_to_the_text_alone(self):
        code, out = self.run_it(["6", "--prepare"], FakeAPI(), live=True, changed=" M challenge/days/06.txt")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.writes()[-1], ("push", "origin", "main"))

    def test_prepare_with_nothing_new_pushes_nothing(self):
        code, out = self.run_it(["6", "--prepare"], FakeAPI(), live=True)
        self.assertEqual(code, 0, out); self.assertEqual(self.writes(), [])

    def test_prepare_does_not_mix_with_posting_flags(self):
        for extra in ("--publish", "--force", "--only=threads"):
            self.assertEqual(self.run_it(["6", "--prepare", extra], FakeAPI())[0], 1)
        self.assertEqual(self.writes(), [])

    def test_the_workflow_runs_due_at_eight_in_the_evening_in_hanoi_with_the_four_secrets(self):
        workflow = (c.ROOT / ".github/workflows/challenge-post.yml").read_text(encoding="utf-8")
        self.assertIn('cron: "0 13 * * *"', workflow)   # 13:00 UTC is 20:00 in Hanoi
        self.assertIn("python3 tools/challenge_post.py --due", workflow)
        for name in c.SECRETS:
            self.assertIn(f"{name}: ${{{{ secrets.{name} }}}}", workflow)
        self.assertNotIn("pull_request", workflow, "a pull request must never run with the tokens")


class PostTests(unittest.TestCase):
    """A post that is not a challenge day: challenge/posts/NAME/ with post.txt and its photos."""
    NAME = "2026-10-14-diary"
    TEXT = "Two recipes came from reference pictures.\n\nThe diary has the whole story.\n"
    HASHTAGS = "#fondercam #filmlook #shotoniphone #iphonephotography #indiedev"

    def setUp(self):
        RunTests.setUp(self)
        self.folder = self.root / f"challenge/posts/{self.NAME}"
        self.folder.mkdir(parents=True)
        (self.folder / "post.txt").write_text(self.TEXT, encoding="utf-8")
        (self.folder / "02-bus.jpg").write_bytes(b"second")
        (self.folder / "01-exit.jpg").write_bytes(b"first")

    tearDown, run_it = RunTests.tearDown, RunTests.run_it

    def writes(self): return [g for g in self.git if g[0] in ("add", "commit", "push")]

    def test_threads_gets_post_txt_as_written(self):
        threads, instagram = c.post_captions(self.TEXT)
        self.assertEqual(threads, "Two recipes came from reference pictures.\n\nThe diary has the whole story.")
        self.assertNotIn("Day", threads); self.assertNotIn(c.SIGN_OFF, threads)

    def test_without_instagram_txt_instagram_gets_the_post_and_the_hashtags(self):
        _, instagram = c.post_captions(self.TEXT)
        self.assertEqual(instagram, "Two recipes came from reference pictures.\n\nThe diary has the whole story.\n\n" + self.HASHTAGS)

    def test_instagram_txt_is_instagrams_caption_as_written(self):
        _, instagram = c.post_captions(self.TEXT, "A caption of its own.\n#fondercam\n")
        self.assertEqual(instagram, "A caption of its own.\n#fondercam")

    def test_a_post_too_long_for_threads_or_empty_is_refused(self):
        with self.assertRaises(c.ChallengeError) as caught: c.post_captions("x" * 501)
        self.assertIn("Threads allows 500", str(caught.exception))
        self.assertEqual(c.post_captions("x" * 500)[0], "x" * 500)
        for text in ("", "  \n\n"):
            with self.assertRaises(c.ChallengeError): c.post_captions(text)

    def test_photos_are_every_photo_in_the_folder_in_filename_order(self):
        (self.folder / "03-card.HEIC").write_bytes(b"third")
        (self.folder / "instagram.txt").write_text("caption", encoding="utf-8")
        (self.folder / "notes.md").write_text("not a photo", encoding="utf-8")
        self.assertEqual([p.name for p in c.post_photos(self.root, self.NAME)], ["01-exit.jpg", "02-bus.jpg", "03-card.HEIC"])

    def test_a_post_needs_one_to_ten_photos(self):
        for photo in self.folder.glob("*.jpg"): photo.unlink()
        with self.assertRaises(c.ChallengeError) as caught: c.post_photos(self.root, self.NAME)
        self.assertIn(f"challenge/posts/{self.NAME}", str(caught.exception))
        for i in range(11): (self.folder / f"{i:02d}.png").write_bytes(b"x")
        with self.assertRaises(c.ChallengeError): c.post_photos(self.root, self.NAME)

    def test_public_paths_are_numbered_under_img_posts(self):
        self.assertEqual(c.post_public_paths(self.NAME, 2),
                         [(f"img/posts/{self.NAME}/01.jpg", f"img/posts/{self.NAME}/01-ig.jpg"),
                          (f"img/posts/{self.NAME}/02.jpg", f"img/posts/{self.NAME}/02-ig.jpg")])

    def test_a_name_that_is_not_a_folder_slug_is_refused(self):
        for name in ("../days", "a/b", "", "Diary Post", ".hidden"):
            code, out = self.run_it(["--post", name, "--dry-run"], FakeAPI())
            self.assertEqual(code, 1, name); self.assertIn("slug", out)

    def test_a_missing_post_says_which_file_it_wants(self):
        code, out = self.run_it(["--post", "2026-10-15-nothing", "--dry-run"], FakeAPI())
        self.assertEqual(code, 1); self.assertIn("challenge/posts/2026-10-15-nothing/post.txt", out)

    def test_post_refuses_a_day_due_and_prepare(self):
        for argv in (["6", "--post", self.NAME], ["--post", self.NAME, "--due"], ["--post", self.NAME, "--prepare"]):
            api = FakeAPI()
            code, out = self.run_it(argv, api)
            self.assertEqual(code, 1, argv); self.assertIn("--post", out)
            self.assertEqual(api.calls, []); self.assertEqual(self.writes(), [])
            self.assertEqual(self.prepared, [])

    def test_dry_run_prints_both_captions_and_the_urls_and_posts_nothing(self):
        api = FakeAPI()
        code, out = self.run_it(["--post", self.NAME, "--dry-run"], api)
        self.assertEqual(code, 0, out)
        self.assertEqual(api.calls, [], "a dry run never calls Meta")
        self.assertIn("Threads:\nTwo recipes came from reference pictures.\n\nThe diary has the whole story.\n", out)
        self.assertIn("Instagram:\nTwo recipes came from reference pictures.\n\nThe diary has the whole story.\n\n" + self.HASHTAGS, out)
        for url in (f"https://fondercam.online/img/posts/{self.NAME}/01.jpg", f"https://fondercam.online/img/posts/{self.NAME}/02-ig.jpg"):
            self.assertIn(url, out)
        self.assertNotIn("Day ", out)
        self.assertFalse((self.root / "challenge/posted.json").exists())

    def test_a_post_goes_out_as_one_carousel_on_each_and_is_logged_under_its_own_key(self):
        api = FakeAPI()
        code, out = self.run_it(["--post", self.NAME], api)
        self.assertEqual(code, 0, out)
        sources, outputs = self.prepared[0]
        self.assertEqual([p.name for p in sources], ["01-exit.jpg", "02-bus.jpg"])
        self.assertEqual([p.relative_to(self.root).as_posix() for pair in outputs for p in pair],
                         [path for pair in c.post_public_paths(self.NAME, 2) for path in pair])
        self.assertEqual(api.posts(), ["threads", "threads", "threads", "threads_publish",
                                       "media", "media", "media", "media_publish"])
        carousels = {u.rsplit("/", 1)[1]: p for m, u, p in api.calls if p.get("media_type") == "CAROUSEL"}
        self.assertEqual(carousels["threads"]["text"], "Two recipes came from reference pictures.\n\nThe diary has the whole story.")
        self.assertEqual(carousels["media"]["caption"],
                         "Two recipes came from reference pictures.\n\nThe diary has the whole story.\n\n" + self.HASHTAGS)
        items = [p["image_url"] for m, u, p in api.calls if p.get("is_carousel_item")]
        self.assertEqual(items, [f"https://fondercam.online/img/posts/{self.NAME}/01.jpg",
                                 f"https://fondercam.online/img/posts/{self.NAME}/02.jpg",
                                 f"https://fondercam.online/img/posts/{self.NAME}/01-ig.jpg",
                                 f"https://fondercam.online/img/posts/{self.NAME}/02-ig.jpg"])
        log = json.loads((self.root / "challenge/posted.json").read_text())
        self.assertEqual(sorted(log), [f"post/{self.NAME}"])
        self.assertEqual(log[f"post/{self.NAME}"]["threads"], "T-post")
        self.assertEqual(log[f"post/{self.NAME}"]["instagram"], "I-post")
        self.assertIn("at", log[f"post/{self.NAME}"])

    def test_instagram_txt_is_sent_as_written(self):
        (self.folder / "instagram.txt").write_text("Instagram's own words.\n", encoding="utf-8")
        api = FakeAPI()
        code, out = self.run_it(["--post", self.NAME, "--only", "instagram"], api)
        self.assertEqual(code, 0, out)
        carousel = next(p for m, u, p in api.calls if p.get("media_type") == "CAROUSEL")
        self.assertEqual(carousel["caption"], "Instagram's own words.")
        self.assertEqual(api.posts()[-1], "media_publish")
        self.assertNotIn("threads", api.posts())

    def test_a_post_already_posted_is_not_posted_again_unless_forced(self):
        self.run_it(["--post", self.NAME], FakeAPI())
        api = FakeAPI()
        code, out = self.run_it(["--post", self.NAME], api)
        self.assertEqual(code, 0); self.assertEqual(api.calls, []); self.assertIn("already posted", out)
        code, out = self.run_it(["--post", self.NAME, "--force", "--only", "threads"], api)
        self.assertEqual(code, 0, out); self.assertEqual(api.posts()[-1], "threads_publish")

    def test_a_logged_post_never_changes_which_day_is_due(self):
        log = {f"post/{self.NAME}": {"threads": "t", "instagram": "i"}, "post/06": {"threads": "t", "instagram": "i"}}
        self.assertEqual(c.due_day(self.root, log), c.due_day(self.root, {}))
        self.assertEqual(c.due_day(self.root, log), 6)
        # Posted for real, then the scheduled run still posts day 6.
        self.run_it(["--post", self.NAME], FakeAPI())
        for plain, padded in c.public_paths(6):
            for path in (plain, padded):
                (self.root / path).parent.mkdir(parents=True, exist_ok=True); (self.root / path).write_bytes(b"prepared")
        api = FakeAPI()
        code, out = self.run_it(["--due"], api)
        self.assertEqual(code, 0, out)
        self.assertIn("Day 06/30", next(p for m, u, p in api.calls if u.endswith("/threads"))["text"])
        self.assertEqual(sorted(json.loads((self.root / "challenge/posted.json").read_text())), ["06", f"post/{self.NAME}"])

    def test_publish_commits_exactly_the_posts_files_waits_then_posts(self):
        (self.folder / "instagram.txt").write_text("caption", encoding="utf-8")
        api = FakeAPI()
        code, out = self.run_it(["--post", self.NAME, "--publish"], api, live=None)   # live only once pushed
        self.assertEqual(code, 0, out)
        folder, img = f"challenge/posts/{self.NAME}", f"img/posts/{self.NAME}"
        self.assertEqual(self.writes(), [
            ("add", "--", f"{folder}/post.txt", f"{folder}/instagram.txt",
             f"{img}/01.jpg", f"{img}/01-ig.jpg", f"{img}/02.jpg", f"{img}/02-ig.jpg"),
            ("commit", "-m", f"feat(challenge): {self.NAME} photos"), ("push", "origin", "main"),
            ("add", "--", "challenge/posted.json"),
            ("commit", "-m", f"chore(challenge): {self.NAME} posted"), ("push", "origin", "main")])
        self.assertEqual(api.posts()[-1], "media_publish")

    def test_publish_is_refused_off_main(self):
        api = FakeAPI()
        code, out = self.run_it(["--post", self.NAME, "--publish"], api, live=False, branch="feat/something")
        self.assertEqual(code, 1); self.assertEqual(api.calls, []); self.assertEqual(self.writes(), [])

    def test_without_publish_a_post_that_is_not_live_is_refused(self):
        api = FakeAPI()
        code, out = self.run_it(["--post", self.NAME], api, live=False)
        self.assertEqual(code, 1); self.assertEqual(api.calls, []); self.assertIn("not live", out)
        self.assertEqual(self.git, [])

    def test_the_repository_ignores_a_posts_source_photos(self):
        rules = (c.ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn("challenge/posts/*/*", rules)
        self.assertIn("!challenge/posts/*/*.txt", rules)


class VersionCheckTests(unittest.TestCase):
    """A post that names a version goes out only once the App Store has it."""
    NAME = "roll-2-0"
    setUp, tearDown = RunTests.setUp, RunTests.tearDown

    def write(self, text, instagram=None):
        folder = self.root / f"challenge/posts/{self.NAME}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "01.jpg").write_bytes(b"photo")
        (folder / "post.txt").write_text(text, encoding="utf-8")
        if instagram: (folder / "instagram.txt").write_text(instagram, encoding="utf-8")

    def go(self, *argv, live="1.9.2", day=False, api=None):
        """(exit code, output, what reached Meta, what git was asked to write)"""
        self.asked, out, git, api = [], [], [], api or FakeAPI()
        def store(app):
            self.asked.append(app)
            if live is None: raise c.ChallengeError("the App Store did not say which version of Fonder is live")
            return live
        def fake_git(*args):
            git.append(args)
            return "main" if args[0] == "rev-parse" else ""
        code = c.run([*(argv if day else ("--post", self.NAME, *argv))], root=self.root, env=ENV, request=api, sleep=lambda s: None,
                     say=out.append, prepare=lambda *a: None, is_live=lambda url: True, git=fake_git, store=store)
        return code, "\n".join(out), api.calls, [g for g in git if g[0] in ("add", "commit", "push")]

    def test_versions_are_found_as_the_posts_write_them(self):
        for text, want in (("It's in Fonder 2.0. Sound on.", {"fonder": "2.0"}),
                           ("Có trong Fonder 2.0 rồi, ae chụp thử", {"fonder": "2.0"}),
                           ("Ae cập nhật bản 1.9.2 là có đủ nha.", {"fonder": "1.9.2"}),
                           ("Update to 1.9.2 to get them all.", {"fonder": "1.9.2"}),
                           ("comes free with 1.6 this week", {"fonder": "1.6"}),
                           ("It's in Fonder 1.9.2:\nhttps://apps.apple.com/x", {"fonder": "1.9.2"}),
                           ("Fonder 1.9 was fun. Fonder 1.10 is out.", {"fonder": "1.10"}),
                           ("Texturizer lên bản 1.1 rồi. Bạn nào tải bản 1.0", {"texturizer": "1.1"}),
                           ("Fonder 1.9 and Texturizer 1.4 are out", {"fonder": "1.9", "texturizer": "1.4"})):
            self.assertEqual(c.named_versions(text), want, text)

    def test_other_numbers_are_not_versions(self):
        for text in ("Shot in 2.5 seconds", "crop to 2.39:1", "Pro is $7.49, not 14.99", "at f/1.8 with 0.5x", "a clip in 1.5 giây",
                     "from square to 65:24", "82 recipes, 55 free, until 26/12", "zoom to 2.0x"):
            self.assertEqual(c.named_versions(text), {}, text)

    def test_a_post_ahead_of_the_app_store_stops_before_anything_goes_out(self):
        self.write("It's in Fonder 2.0.")
        for flags in ((), ("--publish",), ("--force",)):
            code, out, calls, writes = self.go(*flags)
            self.assertEqual((code, calls, writes), (1, [], []), flags)
            self.assertIn("the App Store still has 1.9.2", out); self.assertIn("--version-ok", out)
        self.assertFalse((self.root / "challenge/posted.json").exists())

    def test_the_same_post_goes_out_once_the_version_is_live(self):
        self.write("It's in Fonder 2.0.")
        for live in ("2.0", "2.0.1", "10.0"):
            code, out, calls, _ = self.go("--force", live=live)
            self.assertEqual(code, 0, out); self.assertTrue(calls)

    def test_a_teaser_goes_out_when_told_so(self):
        self.write("Coming in Fonder 2.0.")
        code, out, calls, _ = self.go("--version-ok")
        self.assertEqual(code, 0, out); self.assertTrue(calls)
        self.assertIn("NOT on the App Store yet", out)

    def test_no_answer_from_the_app_store_stops_the_post(self):
        self.write("It's in Fonder 1.9.")
        code, out, calls, _ = self.go(live=None)
        self.assertEqual((code, calls), (1, [])); self.assertIn("did not say", out)

    def test_a_post_without_a_version_never_asks(self):
        self.write("Every film in Fonder, in one box.")
        code, out, calls, _ = self.go(live=None)
        self.assertEqual((code, self.asked), (0, []), out); self.assertTrue(calls)

    def test_only_the_texts_that_go_out_are_read(self):
        self.write("Every film.", instagram="New in Fonder 2.0.")
        self.assertEqual(self.go("--only", "threads")[0], 0)
        self.assertEqual(self.go("--only", "instagram")[0], 1)

    def test_a_dry_run_shows_the_result_and_still_succeeds(self):
        self.write("It's in Fonder 2.0.")
        code, out, calls, _ = self.go("--dry-run")
        self.assertEqual((code, calls), (0, []))
        self.assertIn("NOT on the App Store yet (live: 1.9.2)", out); self.assertIn("Would stop:", out)

    def test_a_day_can_be_prepared_early_but_not_posted_early(self):
        (self.root / "challenge/days/06.txt").write_text("Harvest 400\n\nnew in Fonder 2.0.\n", encoding="utf-8")
        code, out, _, _ = self.go("6", "--prepare", day=True)
        self.assertEqual(code, 0, out)
        code, out, calls, _ = self.go("6", day=True)
        self.assertEqual((code, calls), (1, []))


if __name__ == "__main__":
    unittest.main()


class VideoPostTests(unittest.TestCase):
    """A post whose folder holds one video: a Threads video in the community topic.txt names, and
    an Instagram Reel, labelled AI-generated when ai-generated.txt is there."""
    NAME = "2026-11-18-lens-blur"
    TOPIC = "Photographers of Threads"
    URL = f"https://fondercam.online/img/posts/{NAME}/01.mp4"

    def setUp(self):
        RunTests.setUp(self)
        self.folder = self.root / f"challenge/posts/{self.NAME}"
        self.folder.mkdir(parents=True)
        (self.folder / "post.txt").write_text("It learned to blur.\n", encoding="utf-8")
        (self.folder / "instagram.txt").write_text("It learned to blur.\n\n#fondercam\n", encoding="utf-8")
        (self.folder / "topic.txt").write_text(self.TOPIC + "\n", encoding="utf-8")
        (self.folder / "ai-generated.txt").write_text("The photo in the demo is a generated image.\n", encoding="utf-8")
        (self.folder / "01-demo.mov").write_bytes(b"not really a video")

    tearDown, run_it = RunTests.tearDown, RunTests.run_it

    def test_a_video_post_goes_out_as_a_video_on_both_with_its_topic_and_label(self):
        api = FakeAPI()
        code, out = self.run_it(["--post", self.NAME], api)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.prepared, [], "no photo to prepare")
        source, output = self.clips[0]
        self.assertEqual((source.name, output.relative_to(self.root).as_posix()), ("01-demo.mov", f"img/posts/{self.NAME}/01.mp4"))
        self.assertEqual(api.posts(), ["threads", "threads_publish", "media", "media_publish"])
        threads = api.calls[0][2]
        self.assertEqual((threads["media_type"], threads["video_url"], threads["topic_tag"], threads["text"]),
                         ("VIDEO", self.URL, self.TOPIC, "It learned to blur."))
        reel = [p for m, u, p in api.calls if u.endswith("/media")][0]
        self.assertEqual((reel["media_type"], reel["video_url"], reel["share_to_feed"], reel["is_ai_generated"], reel["caption"]),
                         ("REELS", self.URL, "true", "true", "It learned to blur.\n\n#fondercam"))
        log = json.loads((self.root / "challenge/posted.json").read_text())
        self.assertEqual((log[f"post/{self.NAME}"]["threads"], log[f"post/{self.NAME}"]["instagram"]), ("T-post", "I-post"))

    def test_without_topic_txt_threads_gets_the_fondercam_topic_and_without_the_label_file_no_label(self):
        (self.folder / "topic.txt").unlink()
        (self.folder / "ai-generated.txt").unlink()
        api = FakeAPI()
        code, out = self.run_it(["--post", self.NAME], api)
        self.assertEqual(code, 0, out)
        self.assertEqual(api.calls[0][2]["topic_tag"], "FonderCam")
        self.assertNotIn("is_ai_generated", [p for m, u, p in api.calls if u.endswith("/media")][0])

    def test_a_topic_is_one_to_fifty_characters_with_no_period_or_ampersand(self):
        for bad in ("Photo & Video", "photos.daily", "x" * 51, "  "):
            (self.folder / "topic.txt").write_text(bad, encoding="utf-8")
            code, out = self.run_it(["--post", self.NAME, "--dry-run"], FakeAPI())
            self.assertEqual(code, 1, bad)
            self.assertIn("topic.txt", out)

    def test_a_post_takes_one_video_and_nothing_else(self):
        (self.folder / "02-still.jpg").write_bytes(b"a photo")
        code, out = self.run_it(["--post", self.NAME, "--dry-run"], FakeAPI())
        self.assertEqual(code, 1)
        self.assertIn("one video and nothing else", out)
        (self.folder / "02-still.jpg").unlink()
        (self.folder / "02-more.mp4").write_bytes(b"another video")
        code, out = self.run_it(["--post", self.NAME, "--dry-run"], FakeAPI())
        self.assertEqual(code, 1)
        self.assertIn("one video and nothing else", out)

    def test_dry_run_shows_the_video_the_topic_and_the_label_and_posts_nothing(self):
        api = FakeAPI()
        code, out = self.run_it(["--post", self.NAME, "--dry-run"], api)
        self.assertEqual(code, 0, out)
        self.assertEqual(api.calls, [])
        self.assertIn(f"Threads video:   {self.URL}", out)
        self.assertIn(f"Instagram video: {self.URL}", out)
        self.assertIn(f"Threads topic:   {self.TOPIC}", out)
        self.assertIn("AI label:", out)
        self.assertIn("add it in the Threads app", out)

    def test_publish_commits_the_video_once_with_the_texts_and_never_the_source(self):
        api = FakeAPI()
        code, out = self.run_it(["--post", self.NAME, "--publish"], api, live=None)
        self.assertEqual(code, 0, out)
        added = [g for g in self.git if g[0] == "add"][0]
        files = list(added[2:])
        self.assertEqual(files.count(f"img/posts/{self.NAME}/01.mp4"), 1)
        for name in ("post.txt", "instagram.txt", "topic.txt", "ai-generated.txt"):
            self.assertIn(f"challenge/posts/{self.NAME}/{name}", files)
        self.assertFalse(any(f.endswith(".mov") for f in files), "the phone's own file never leaves the Mac")
