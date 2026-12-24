#!/usr/bin/env python3
"""Post one day of the 30-day challenge, or a post that is not a challenge day, to Threads and Instagram.

Usage (from the repository root):
  python3 tools/challenge_post.py 6 --dry-run     # prepare the photos, print everything, post nothing
  python3 tools/challenge_post.py 6               # post day 6 to Threads, then Instagram
  python3 tools/challenge_post.py 6 --only threads
  python3 tools/challenge_post.py 8 --prepare     # put day 8 on the site for the scheduled run; post nothing
  python3 tools/challenge_post.py --due           # post the next prepared day (what the scheduled run does)
  python3 tools/challenge_post.py --post 2026-10-14-diary --dry-run   # a post that is not a challenge day

A day is a text file and its photos in challenge/days: NN.txt and NN.jpg, then NN-2.jpg,
NN-3.jpg for a post of several photos (.jpeg, .png and .heic also work).
NN.txt is the recipe's name on the first line, then the lines of the post as they should read.
The "Day NN/30" header and the sign-off are added here.

A post that is not a challenge day is a folder, challenge/posts/NAME/: post.txt is posted to
Threads exactly as written, instagram.txt (if there is one) is Instagram's caption as written,
and every photo in the folder goes out in filename order. Its photos go to img/posts/NAME/.
A folder may instead hold one video (.mov or .mp4), which goes out as a Threads video and an
Instagram Reel, as img/posts/NAME/01.mp4. topic.txt names the Threads topic (a community's tag)
in place of FonderCam, and ai-generated.txt asks Instagram to label the post AI-generated.

Each photo is written to img/challenge/ in two sizes. Meta's APIs fetch a photo from a public
address, so those files have to be live on fondercam.online before anything is posted:
commit and push them, then run this again. docs/challenge-posting.md has the whole routine
and the one-time Meta app setup.

Only the standard library is used; sips and ffmpeg prepare the photos.
"""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://fondercam.online"
DAYS = 30
SIGN_OFF = "iPhone 16 Pro + Fonder."
# Instagram's caption ends with these, after an empty line. Threads uses its topic tag instead.
# Five is the most Instagram counts: the brand's own tag, then what the photo is, then who made it.
INSTAGRAM_HASHTAGS = "#fondercam #filmlook #shotoniphone #iphonephotography #indiedev"
TOPIC_TAG = "FonderCam"
THREADS_LIMIT = 500
# Threads takes a photo up to 1440 px wide; the same long edge is plenty for Instagram.
LONG_EDGE = 1440
# Instagram's feed takes a photo between 4:5 and 1.91:1; anything outside is padded to fit.
IG_TALLEST, IG_WIDEST = 4 / 5, 1.91
PAD_COLOUR = "white"
PHOTO_TYPES = (".jpg", ".jpeg", ".png", ".heic")
VIDEO_TYPES = (".mov", ".mp4")
# A video is re-encoded for both platforms: H.264 and AAC, at most 1080 px wide. A phone's screen
# recording comes to about 9 MB a minute this way, small enough to serve from the site.
VIDEO_WIDTH = 1080
# Threads takes a video up to five minutes long; a Reel may be longer.
LONGEST_VIDEO = 300
# Threads' rules for a topic tag: 1 to 50 characters, and no period or ampersand.
TOPIC_LIMIT = 50
# Both platforms take up to this many photos in one post.
MOST_PHOTOS = 10
THREADS_API = "https://graph.threads.net/v1.0"
INSTAGRAM_API = "https://graph.instagram.com"
SECRETS = ("FONDER_THREADS_USER_ID", "FONDER_THREADS_TOKEN", "FONDER_IG_USER_ID", "FONDER_IG_TOKEN")

# The apps a post may name a version of, and their App Store ids. A version with no app named is Fonder's.
STORE_IDS = {"fonder": 6836679617, "texturizer": 6848433459}
# The two storefronts asked for the live version: they can be hours apart after a release.
STOREFRONTS = ("us", "vn")
# "Fonder 2.0", "bản 1.9.2", "with 1.6": a number after one of these words is a version, unless it goes on
# as a time, a ratio or a size ("in 2.5 seconds", "in 2.39:1").
VERSION = re.compile(r"\b(?:fonder|texturizer|bản|version|to|with|in|lên|cập nhật)\s+v?(\d{1,2}\.\d{1,2}(?:\.\d{1,2})?)"
                     r"(?!\.?\d|:\d|\s*(?:%|×|x\b|s\b|sec|giây|mm\b|mb\b|gb\b|k\b))", re.IGNORECASE)


class ChallengeError(Exception):
    pass


# The post

def parse_day(text):
    """The recipe's name from the first line, and the post's own lines after it."""
    lines = [line.strip() for line in text.splitlines()]
    kept = [line for line in lines if line]
    if len(kept) < 2:
        raise ChallengeError("a day file is the recipe's name on the first line, then at least one line of the post")
    return kept[0], kept[1:]


def caption(day, recipe, lines):
    if not 1 <= day <= DAYS:
        raise ChallengeError(f"day must be 1 to {DAYS}, got {day}")
    return fits_threads("\n".join([f"Day {day:02d}/{DAYS} — {recipe}", *lines, SIGN_OFF]))


def fits_threads(text):
    if len(text) > THREADS_LIMIT:
        raise ChallengeError(f"the post is {len(text)} characters; Threads allows {THREADS_LIMIT}")
    return text


def instagram_caption(recipe, lines):
    """The challenge is counted on Threads only, so Instagram's caption opens with the recipe alone.
    It ends with the hashtags, which Threads does not carry."""
    return "\n".join([recipe, *lines, SIGN_OFF, "", INSTAGRAM_HASHTAGS])


# The photos

def scaled(width, height, long_edge):
    longest = max(width, height)
    if longest <= long_edge:
        return width, height
    return round(width * long_edge / longest), round(height * long_edge / longest)


def instagram_canvas(width, height, aspect=None):
    """The canvas a photo sits on for Instagram: its own size when its shape is allowed (and is
    `aspect`, when one is asked for), or padded out to the shape wanted."""
    wanted = min(max(aspect if aspect is not None else width / height, IG_TALLEST), IG_WIDEST)
    if abs(width / height - wanted) < 0.005:
        return width, height
    if width / height < wanted:
        return round(height * wanted), height
    return width, round(width / wanted)


def carousel_aspect(sizes):
    """One shape for every photo of a post. Instagram shows a post's photos in its first one's
    shape, so the first keeps its own (as far as Instagram allows) and the rest are padded to it."""
    return min(max(sizes[0][0] / sizes[0][1], IG_TALLEST), IG_WIDEST) if len(sizes) > 1 else None


def public_paths(day, count=1):
    """(Threads path, Instagram path) for each photo of the day."""
    names = [f"day-{day:02d}" + (f"-{i}" if i > 1 else "") for i in range(1, count + 1)]
    return [(f"img/challenge/{name}.jpg", f"img/challenge/{name}-ig.jpg") for name in names]


def public_urls(day, count=1):
    return site_urls(public_paths(day, count))


def site_urls(paths):
    return [tuple(f"{SITE}/{path}" for path in pair) for pair in paths]


def source_photos(root, day):
    """NN.jpg, then NN-2.jpg, NN-3.jpg … for as long as they run on."""
    found = []
    for i in range(1, MOST_PHOTOS + 1):
        stem = f"{day:02d}" + (f"-{i}" if i > 1 else "")
        match = next((root / f"challenge/days/{stem}{s}" for s in PHOTO_TYPES if (root / f"challenge/days/{stem}{s}").exists()), None)
        if match is None:
            break
        found.append(match)
    if not found:
        raise ChallengeError(f"no photo for day {day}: challenge/days/{day:02d}.jpg (or .jpeg, .png, .heic) is missing")
    return found


def prepared_count(root, day):
    """How many prepared photos the day has under img/challenge/, each with its Instagram copy."""
    count = 0
    for plain, padded in public_paths(day, MOST_PHOTOS):
        if not ((root / plain).exists() and (root / padded).exists()):
            break
        count += 1
    return count


def due_day(root, log):
    """The lowest-numbered day that has its text in challenge/days/ and is not yet posted to both.
    One day goes out per scheduled run, so days prepared ahead go out in order, a day apart."""
    for day in range(1, DAYS + 1):
        posted = log.get(f"{day:02d}", {})
        if (root / f"challenge/days/{day:02d}.txt").exists() and not ("threads" in posted and "instagram" in posted):
            return day
    return None


def photo_size(source):
    try:
        out = subprocess.run(["sips", "-g", "pixelWidth", "-g", "pixelHeight", str(source)],
                             capture_output=True, text=True, check=True).stdout
    except subprocess.CalledProcessError:
        raise ChallengeError(f"could not read {source.name} as a photo")
    size = {line.split(":")[0].strip(): int(line.split(":")[1]) for line in out.splitlines() if "pixel" in line}
    return size["pixelWidth"], size["pixelHeight"]


def prepare_photos(sources, outputs):
    """Writes the two public files for each photo: resized, as JPEG, with no metadata."""
    uprights = []
    try:
        for source, (plain, _) in zip(sources, outputs):
            plain.parent.mkdir(parents=True, exist_ok=True)
            # sips reads HEIC; it keeps a camera's EXIF rotation as a tag, which ffmpeg applies when it
            # writes the PNG. Every size is read from the PNG, so a photo stored sideways is not squashed.
            converted, upright = plain.with_suffix(".tmp.jpg"), plain.with_suffix(".tmp.png")
            uprights.append(upright)
            try:
                subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "100", str(source), "--out", str(converted)],
                               capture_output=True, check=True)
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(converted), str(upright)], check=True)
            except subprocess.CalledProcessError as error:
                raise ChallengeError(f"could not prepare {source.name}: {error.cmd[0]} failed")
            finally:
                converted.unlink(missing_ok=True)
        sizes = [scaled(*photo_size(upright), LONG_EDGE) for upright in uprights]
        aspect = carousel_aspect(sizes)
        for source, upright, (width, height), (plain, padded) in zip(sources, uprights, sizes, outputs):
            canvas_w, canvas_h = instagram_canvas(width, height, aspect)
            # ffmpeg resizes, pads and drops the metadata.
            base = ["ffmpeg", "-v", "error", "-y", "-i", str(upright), "-map_metadata", "-1", "-q:v", "2"]
            try:
                subprocess.run([*base, "-vf", f"scale={width}:{height}:flags=lanczos", str(plain)], check=True)
                if (canvas_w, canvas_h) == (width, height):
                    shutil.copyfile(plain, padded)   # already a shape Instagram takes
                else:
                    subprocess.run([*base, "-vf", f"scale={width}:{height}:flags=lanczos,"
                                                  f"pad={canvas_w}:{canvas_h}:(ow-iw)/2:(oh-ih)/2:color={PAD_COLOUR}", str(padded)], check=True)
            except subprocess.CalledProcessError as error:
                raise ChallengeError(f"could not prepare {source.name}: {error.cmd[0]} failed")
    finally:
        for upright in uprights:
            upright.unlink(missing_ok=True)


# Posts that are not challenge days

# A post's folder name, such as 2026-10-14-diary. It becomes part of paths and of the log's key.
POST_NAME = re.compile(r"[a-z0-9][a-z0-9-]*")


def post_captions(text, instagram_text=None):
    """(Threads, Instagram): post.txt as written, and instagram.txt as written or, without one,
    post.txt followed by the hashtags. Only the blank space around the whole text is dropped."""
    text = text.strip()
    if not text:
        raise ChallengeError("post.txt is empty")
    instagram = instagram_text.strip() if instagram_text is not None else f"{text}\n\n{INSTAGRAM_HASHTAGS}"
    return fits_threads(text), instagram


def post_photos(root, name):
    """Every photo in the post's folder, in filename order."""
    folder = root / f"challenge/posts/{name}"
    found = sorted((path for path in folder.iterdir() if path.suffix.lower() in PHOTO_TYPES), key=lambda path: path.name)
    if not found:
        raise ChallengeError(f"no photo for post {name}: put a .jpg (or .jpeg, .png, .heic) in challenge/posts/{name}/")
    if len(found) > MOST_PHOTOS:
        raise ChallengeError(f"post {name} has {len(found)} photos; a post takes at most {MOST_PHOTOS}")
    return found


def post_public_paths(name, count):
    """(Threads path, Instagram path) for each photo of the post."""
    return [(f"img/posts/{name}/{i:02d}.jpg", f"img/posts/{name}/{i:02d}-ig.jpg") for i in range(1, count + 1)]


def post_video(root, name):
    """The post's one video, or None for a post of photos. A video goes out alone: neither
    platform mixes a video with photos in one post the way this script posts them."""
    folder = root / f"challenge/posts/{name}"
    videos = sorted(path for path in folder.iterdir() if path.suffix.lower() in VIDEO_TYPES)
    if not videos:
        return None
    if len(videos) > 1 or any(path.suffix.lower() in PHOTO_TYPES for path in folder.iterdir()):
        raise ChallengeError(f"post {name} has a video, so it takes one video and nothing else: "
                             f"leave one .mov or .mp4 in challenge/posts/{name}/")
    return videos[0]


def video_public_path(name):
    """The re-encoded video, served to both platforms from the same address."""
    return f"img/posts/{name}/01.mp4"


def post_topic(root, name):
    """The Threads topic for the post: topic.txt as written, or FonderCam without one."""
    file = root / f"challenge/posts/{name}/topic.txt"
    if not file.exists():
        return TOPIC_TAG
    topic = file.read_text(encoding="utf-8").strip()
    if not 1 <= len(topic) <= TOPIC_LIMIT or "." in topic or "&" in topic:
        raise ChallengeError(f"challenge/posts/{name}/topic.txt must name a topic of 1 to {TOPIC_LIMIT} characters "
                             f"with no period or ampersand; it has {topic!r}")
    return topic


def video_seconds(source):
    done = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(source)],
                          capture_output=True, text=True)
    if done.returncode != 0:
        raise ChallengeError(f"ffprobe could not read {source.name}: {done.stderr.strip()[:200]}")
    return float(done.stdout.strip())


def prepare_video(source, output):
    """The video for both platforms: H.264 and AAC in an MP4, at most 1080 px wide at its own frame
    rate, with the index first so Meta can read it as it fetches. Every metadata tag is dropped:
    a phone's recording carries the time and, with location on, the place."""
    seconds = video_seconds(source)
    if seconds > LONGEST_VIDEO:
        raise ChallengeError(f"{source.name} runs {seconds:.0f} s; Threads takes a video of up to 5 minutes")
    output.parent.mkdir(parents=True, exist_ok=True)
    done = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(source), "-map_metadata", "-1",
                           "-map", "0:v:0", "-map", "0:a:0?", "-vf", f"scale='min({VIDEO_WIDTH},iw)':-2",
                           "-c:v", "libx264", "-preset", "slow", "-crf", "23", "-pix_fmt", "yuv420p",
                           "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-movflags", "+faststart", str(output)],
                          capture_output=True, text=True)
    if done.returncode != 0:
        raise ChallengeError(f"ffmpeg could not prepare {source.name}: {done.stderr.strip()[:300]}")


# Meta

def http(method, url, params=None):
    data = urllib.parse.urlencode(params or {}).encode()
    request = urllib.request.Request(url, data=data if method == "POST" else None, method=method)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        # Meta explains a refusal in the body; the token never appears in it.
        raise ChallengeError(f"{url.split('?')[0]} answered {error.code}: {error.read().decode(errors='replace')[:400]}")


def url_is_live(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=20) as response:
            return response.status == 200
    except (urllib.error.URLError, TimeoutError):
        return False


def wait_for_items(api, items, field, token, request, sleep):
    """Holds until Meta has fetched every carousel item. Joining items it is still fetching is
    refused as 'children invalid', so ask every five seconds, for no more than two minutes."""
    for attempt in range(24):
        states = [request("GET", f"{api}/{item}?" + urllib.parse.urlencode({"fields": field, "access_token": token}))[field]
                  for item in items]
        if all(state == "FINISHED" for state in states):
            return
        failed = [state for state in states if state not in ("FINISHED", "IN_PROGRESS")]
        if failed:
            raise ChallengeError(f"a photo could not be taken for the carousel: its status is {failed[0]}")
        sleep(5)
    raise ChallengeError("the carousel's photos were still being fetched after two minutes; nothing was published")


def wait_for_video(api, container, token, request, sleep):
    """Holds until Threads has processed a video container: publishing one still IN_PROGRESS is
    refused. Asks every ten seconds, for no more than five minutes."""
    for attempt in range(30):
        answer = request("GET", f"{api}/{container}?" + urllib.parse.urlencode(
            {"fields": "status,error_message", "access_token": token}))
        if answer["status"] == "FINISHED":
            return
        if answer["status"] != "IN_PROGRESS":
            raise ChallengeError(f"Threads could not take the video: its status is {answer['status']}"
                                 + (f" ({answer['error_message']})" if answer.get("error_message") else ""))
        sleep(10)
    raise ChallengeError("Threads was still processing the video after five minutes; nothing was published there")


def post_threads(env, urls, text, request, sleep, topic=TOPIC_TAG, video=False):
    """One photo is a post of its own; several are a carousel of item containers; a video is one
    video container, published once Threads has processed it. `topic` is the post's topic tag:
    a community's tag puts it in that community."""
    user, token = env["FONDER_THREADS_USER_ID"], env["FONDER_THREADS_TOKEN"]
    image_urls = urls
    words = {"text": text, "topic_tag": topic, "access_token": token}
    if video:
        container = request("POST", f"{THREADS_API}/{user}/threads",
                            {"media_type": "VIDEO", "video_url": urls[0], **words})["id"]
        wait_for_video(THREADS_API, container, token, request, sleep)
    elif len(image_urls) == 1:
        container = request("POST", f"{THREADS_API}/{user}/threads",
                            {"media_type": "IMAGE", "image_url": image_urls[0], **words})["id"]
    else:
        items = [request("POST", f"{THREADS_API}/{user}/threads",
                         {"media_type": "IMAGE", "image_url": url, "is_carousel_item": "true", "access_token": token})["id"]
                 for url in image_urls]
        wait_for_items(THREADS_API, items, "status", token, request, sleep)
        container = request("POST", f"{THREADS_API}/{user}/threads",
                            {"media_type": "CAROUSEL", "children": ",".join(items), **words})["id"]
    sleep(30)   # Meta's recommended wait before publishing a container
    return request("POST", f"{THREADS_API}/{user}/threads_publish", {"creation_id": container, "access_token": token})["id"]


def post_instagram(env, urls, text, request, sleep, video=False, ai_generated=False):
    """A photo, a carousel, or a video as a Reel shared to the feed. `ai_generated` sets
    Instagram's own AI label on the post (`is_ai_generated`, on the container it publishes)."""
    user, token = env["FONDER_IG_USER_ID"], env["FONDER_IG_TOKEN"]
    image_urls = urls
    label = {"is_ai_generated": "true"} if ai_generated else {}
    if video:
        container = request("POST", f"{INSTAGRAM_API}/{user}/media",
                            {"media_type": "REELS", "video_url": urls[0], "caption": text, "share_to_feed": "true",
                             **label, "access_token": token})["id"]
    elif len(image_urls) == 1:
        container = request("POST", f"{INSTAGRAM_API}/{user}/media",
                            {"image_url": image_urls[0], "caption": text, **label, "access_token": token})["id"]
    else:
        items = [request("POST", f"{INSTAGRAM_API}/{user}/media",
                         {"image_url": url, "is_carousel_item": "true", "access_token": token})["id"]
                 for url in image_urls]
        wait_for_items(INSTAGRAM_API, items, "status_code", token, request, sleep)
        container = request("POST", f"{INSTAGRAM_API}/{user}/media",
                            {"media_type": "CAROUSEL", "children": ",".join(items), "caption": text, **label,
                             "access_token": token})["id"]
    # Meta's guidance: ask once a minute, for no more than five minutes; a Reel gets ten.
    for attempt in range(10 if video else 5):
        status = request("GET", f"{INSTAGRAM_API}/{container}?" + urllib.parse.urlencode(
            {"fields": "status_code", "access_token": token}))["status_code"]
        if status == "FINISHED":
            return request("POST", f"{INSTAGRAM_API}/{user}/media_publish", {"creation_id": container, "access_token": token})["id"]
        if status != "IN_PROGRESS":
            raise ChallengeError(f"Instagram could not take the post: the container's status is {status}")
        sleep(60)
    raise ChallengeError(f"Instagram was still processing the post after {'ten' if video else 'five'} minutes; "
                         "nothing was published there")


# The site

def run_git(root):
    def git(*args):
        done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
        if done.returncode != 0:
            raise ChallengeError(f"git {args[0]} failed: {done.stderr.strip()[:300]}")
        return done.stdout.strip()
    return git


def publish(git, files, message):
    """Commits exactly these files and pushes them. Only ever from main: the site is served from
    main, so a push from anywhere else would publish nothing."""
    git("add", "--", *files)
    git("commit", "-m", message)
    # main may have moved since the run began: the scheduled run and this machine both push to it.
    git("pull", "--rebase", "--autostash", "origin", "main")
    git("push", "origin", "main")


# The version check

def version_key(version):
    parts = [int(part) for part in version.split(".")]
    return tuple(parts + [0] * (3 - len(parts)))


def named_versions(text):
    """The newest version the text names of each app, such as {"fonder": "2.0"}. A number belongs to the
    app named last before it, or without one to the first app the text names."""
    apps = [(m.start(), m[0].lower()) for m in re.finditer("|".join(STORE_IDS), text, re.IGNORECASE)]
    newest = {}
    for match in VERSION.finditer(text):
        before = [app for at, app in apps if at < match.start(1)]
        app = before[-1] if before else apps[0][1] if apps else "fonder"
        if app not in newest or version_key(match[1]) > version_key(newest[app]):
            newest[app] = match[1]
    return newest


def live_version(app):
    """The app's newest version on the App Store, over the storefronts asked."""
    found = []
    for country in STOREFRONTS:
        url = f"https://itunes.apple.com/lookup?id={STORE_IDS[app]}&country={country}"
        try:
            with urllib.request.urlopen(url, timeout=20) as response:
                found += [result["version"] for result in json.loads(response.read())["results"]]
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError):
            continue  # the other storefront may still answer
    if not found:
        raise ChallengeError(f"the App Store did not say which version of {app.title()} is live")
    return max(found, key=version_key)


def check_versions(texts, store):
    """(a line for each version the texts name, why the post must wait or None)."""
    lines, stop = [], None
    for app, version in sorted(named_versions("\n".join(texts)).items()):
        try:
            live = store(app)
        except ChallengeError as error:
            lines.append(f"{app.title()} {version}: not checked")
            stop = str(error)
            continue
        if version_key(version) <= version_key(live):
            lines.append(f"{app.title()} {version}: on the App Store (live: {live})")
        else:
            lines.append(f"{app.title()} {version}: NOT on the App Store yet (live: {live})")
            stop = f"the text names {app.title()} {version}, but the App Store still has {live}"
    return lines, stop


# The run

def run(argv, root=ROOT, env=os.environ, request=http, sleep=time.sleep, say=print,
        prepare=prepare_photos, prepare_clip=prepare_video, is_live=url_is_live, git=None, store=live_version):
    parser = argparse.ArgumentParser(description="Post one day of the 30-day challenge, or a post from "
                                                 "challenge/posts/, to Threads and Instagram.")
    parser.add_argument("day", type=int, nargs="?")
    parser.add_argument("--post", metavar="NAME",
                        help="post challenge/posts/NAME/ as written, with no day header and no sign-off; takes no day")
    parser.add_argument("--dry-run", action="store_true", help="prepare the photos and print the post; post nothing")
    parser.add_argument("--only", choices=("threads", "instagram"), help="post to one of the two")
    parser.add_argument("--force", action="store_true", help="post again a day or post the log says is posted")
    parser.add_argument("--publish", action="store_true",
                        help="commit the day's files and push them to main, wait for the site, then post")
    parser.add_argument("--prepare", action="store_true",
                        help="commit the day's files and push them to main for the scheduled run; post nothing")
    parser.add_argument("--due", action="store_true",
                        help="post the next prepared day that is not posted yet; takes no day")
    parser.add_argument("--version-ok", action="store_true",
                        help="post although the text names a version the App Store does not show: a teaser, "
                             "or a release you have seen on the App Store yourself")
    args = parser.parse_args(argv)
    root = Path(root)
    try:
        if args.post is not None and (args.day is not None or args.due or args.prepare):
            raise ChallengeError("--post names what it posts: give it no day, and neither --due nor --prepare")
        if args.post is not None and not POST_NAME.fullmatch(args.post):
            raise ChallengeError(f"{args.post!r} is not a post's name: use a folder slug of lowercase letters, "
                                 "digits and hyphens, such as 2026-10-14-diary")
        if args.due and (args.day is not None or args.prepare or args.publish or args.force):
            raise ChallengeError("--due picks the day itself: give it no day, and none of --prepare, --publish, --force")
        if args.prepare and (args.publish or args.only or args.force):
            raise ChallengeError("--prepare posts nothing, so it takes none of --publish, --only, --force")
        if not args.due and args.day is None and args.post is None:
            raise ChallengeError("give a day, or --due to post the next prepared day, or --post NAME")
        pushes = (args.publish or args.prepare or args.due) and not args.dry_run
        if pushes:
            git = git or run_git(root)
            if git("rev-parse", "--abbrev-ref", "HEAD") != "main":
                raise ChallengeError("--publish, --prepare and --due work from main only: the site is served "
                                     "from main, so a push from another branch would publish nothing")
            # The log of what is posted is pushed by whichever machine posted; read the latest.
            git("pull", "--rebase", "--autostash", "origin", "main")
        log_file = root / "challenge/posted.json"
        log = json.loads(log_file.read_text(encoding="utf-8")) if log_file.exists() else {}
        video = False
        if args.post is not None:
            # Logged under its own key, which due_day never reads, so a post never moves the challenge on.
            key, title, noun, subject = f"post/{args.post}", f"Post {args.post}", "post", args.post
            folder = f"challenge/posts/{args.post}"
            if not (root / folder / "post.txt").exists():
                raise ChallengeError(f"no text for post {args.post}: {folder}/post.txt is missing")
            captions = [f"{folder}/{file}" for file in ("post.txt", "instagram.txt") if (root / folder / file).exists()]
            text, instagram_text = post_captions(*((root / file).read_text(encoding="utf-8") for file in captions))
            texts = captions + [f"{folder}/{file}" for file in ("topic.txt", "ai-generated.txt") if (root / folder / file).exists()]
            topic = post_topic(root, args.post)
            ai_generated = (root / folder / "ai-generated.txt").exists()
            clip = post_video(root, args.post)
            if clip is not None:
                video, sources = True, [clip]
                paths = [(video_public_path(args.post), video_public_path(args.post))]
            else:
                sources = post_photos(root, args.post)
                paths = post_public_paths(args.post, len(sources))
        else:
            topic, ai_generated, video = TOPIC_TAG, False, False
            day = due_day(root, log) if args.due else args.day
            if day is None:
                say("Nothing is due: every prepared day is posted.")
                return 0
            key = f"{day:02d}"
            title, noun, subject = f"Day {day}", "day", f"day {key}"
            day_file = root / f"challenge/days/{key}.txt"
            if not day_file.exists():
                raise ChallengeError(f"no text for day {day}: challenge/days/{key}.txt is missing")
            texts = [f"challenge/days/{key}.txt"]
            recipe, lines = parse_day(day_file.read_text(encoding="utf-8"))
            text = caption(day, recipe, lines)
            instagram_text = instagram_caption(recipe, lines)
            if args.due:
                # The scheduled run has no source photos and no sips: it posts what --prepare pushed.
                count = prepared_count(root, day)
                if not count:
                    raise ChallengeError(f"day {day} has its text but no prepared photos under img/challenge/: "
                                         f"run this with {day} --prepare")
            else:
                sources = source_photos(root, day)
                count = len(sources)
            paths = public_paths(day, count)
        if video:
            prepare_clip(sources[0], root / paths[0][0])
        elif not args.due:
            prepare(sources, [(root / plain, root / padded) for plain, padded in paths])
        urls = site_urls(paths)
        threads_urls, instagram_urls = [u[0] for u in urls], [u[1] for u in urls]

        done = {} if args.force else log.get(key, {})
        wanted = [name for name in ("threads", "instagram") if args.only in (None, name) and name not in done]
        live = {url: is_live(url) for url in threads_urls + instagram_urls}

        say("Threads:")
        say(text)
        say("")
        say("Instagram:")
        say(instagram_text)
        say("")
        kind = "video" if video else "photo"
        for label, group in (("Threads", threads_urls), ("Instagram", instagram_urls)):
            for url in group:
                say(f"{label + ' ' + kind + ':':17}{url}  ({'live' if live[url] else 'not live yet'})")
        say(f"{'Threads topic:':17}{topic}")
        if ai_generated:
            say("AI label:        Instagram gets its label through the API; Threads has none, so add it "
                "in the Threads app straight after posting.")
        if video and (root / paths[0][0]).exists():
            prepared = root / paths[0][0]
            say(f"{'Video:':17}{video_seconds(prepared):.1f} s, {prepared.stat().st_size / 1_048_576:.1f} MB")
        if not wanted:
            say(f"{title} is already posted: {', '.join(f'{k} {v}' for k, v in done.items() if k != 'at')}")
            return 0
        versions, stop = check_versions([{"threads": text, "instagram": instagram_text}[name] for name in wanted], store)
        for line in versions:
            say(f"{'Version:':17}{line}")
        # --prepare posts nothing: the scheduled run asks again on the day.
        if stop and not args.version_ok and not args.prepare:
            stop += ". Post it once the version is live, or add --version-ok if it is a teaser or you have seen it live"
            if not args.dry_run:
                raise ChallengeError(f"{stop}. Nothing was posted")
            say(f"{'Would stop:':17}{stop}.")
        # The source photos stay on this machine: they still carry what the camera wrote into them
        # (time, and the place when location is on). Only the prepared copies, which have none, go out.
        tracked_files = list(dict.fromkeys([*texts, *(path for pair in paths for path in pair)]))
        if args.dry_run:
            if args.publish or args.prepare:
                say(f"Dry run: would commit and push {', '.join(tracked_files)}.")
            if args.prepare:
                say("Dry run: --prepare posts nothing.")
            else:
                say(f"Dry run: would post to {' then '.join(wanted)}. Nothing was posted.")
            return 0
        if args.publish or args.prepare:
            # --prepare also pushes a change to the text alone, which the live photos would not show.
            if not all(live.values()) or (args.prepare and git("status", "--porcelain", "--", *tracked_files)):
                publish(git, tracked_files, f"feat(challenge): {subject} photos")
                say(f"Pushed the {noun}'s files; waiting for fondercam.online to show them.")
                # GitHub Pages usually takes a minute or two; ask every 20 seconds for ten minutes.
                for attempt in range(30):
                    live = {url: is_live(url) for url in live}
                    if all(live.values()):
                        break
                    sleep(20)
        if args.prepare:
            if not all(live.values()):
                raise ChallengeError("the day's files are pushed but fondercam.online does not show the photos yet; "
                                     "the scheduled run will refuse the day until it does")
            say(f"Day {day} is prepared and live. Nothing was posted: the scheduled run posts the next "
                "prepared day that is not posted yet.")
            return 0
        if not all(live.values()):
            files = ", ".join(dict.fromkeys(path for pair in paths for path in pair))
            raise ChallengeError(f"the photos are not live on fondercam.online yet: commit and push {files}, "
                                 "wait for the site, then run this again")
        needed = [name for name in SECRETS
                  if ("THREADS" in name and "threads" in wanted) or ("IG" in name and "instagram" in wanted)]
        missing = [name for name in needed if not env.get(name)]
        if missing:
            raise ChallengeError(f"missing {', '.join(missing)}: see docs/challenge-posting.md")

        entry = dict(log.get(key, {}))
        posted = []
        try:
            for name in wanted:
                post = post_threads(env, threads_urls, text, request, sleep, topic=topic, video=video) if name == "threads" \
                    else post_instagram(env, instagram_urls, instagram_text, request, sleep, video=video, ai_generated=ai_generated)
                entry[name] = post
                entry["at"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
                # Written after each post, so a failure on the second never loses the first.
                log[key] = entry
                log_file.write_text(json.dumps(log, indent=2, sort_keys=True) + "\n", encoding="utf-8")
                posted.append(name)
                say(f"Posted to {name}: {post}")
        finally:
            # Pushed even when the second post fails: the scheduled run starts from a fresh copy
            # each time, and without the log it would post the first one again.
            if posted and (args.publish or args.due):
                publish(git, ["challenge/posted.json"], f"chore(challenge): {subject} posted")
        return 0
    except ChallengeError as error:
        say(f"challenge_post: {error}")
        return 1


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
