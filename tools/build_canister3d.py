#!/usr/bin/env python3
"""Bake the site's 3D canister from the app's own files.

Every film wears its flat label on one modelled body, as in the app (CanisterStudio.swift). This
reads the app's files from the filmcam repo (App/Resources/FilmCanisters) and writes:

  img/films3d/canister.bin   the body all films share, packed small (see pack())
  img/films3d/studio.webp    the studio's light, which the enamel and paper reflect
  img/films3d/pressed.webp   the pressed texture on both, as a normal map that repeats
  img/films3d/<id>.webp      each film's flat label, its first column facing the viewer
  img/home/canisters/<id>.webp   the homepage hero's film (config.json "hero3d"), flat: its first paint

home/canister3d.js reads them for the homepage, the film pages (recipes/film3d.js) and the film
shelf (recipes/shelf.js).

usage: build_canister3d.py [--filmcam PATH] [--ref REF] [--check]
REF is the filmcam branch to read, origin/main unless given. --check only verifies that every
film's files exist and are in budget.
"""
import array, gzip, json, math, struct, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "img/films3d"
POSTERS = ROOT / "img/home/canisters"
APP = "App/Resources/FilmCanisters"
LABEL_KB, BODY_KB, TEXTURE_KB = 100, 90, 20
STEP, UV_STEP = 1 / 2500, 1 / 2000    # how finely the body's positions and UVs are kept: well under a pixel on screen


def run(*args, **kw):
    return subprocess.run([str(a) for a in args], check=True, **kw)


def config():
    cfg = json.loads((ROOT / "config.json").read_text())
    h = cfg.get("hero3d") or {}
    if not h.get("film"):
        sys.exit("build_canister3d: config.json has no hero3d.film")
    return cfg, h


def option(argv, name, default):
    return argv[argv.index(name) + 1] if name in argv else default


def catalogue_films():
    cat = json.loads((ROOT / "recipes/data/catalogue.json").read_text(encoding="utf-8"))
    return sorted({r["film"]["id"] for r in cat["recipes"]})


def check(films, hero):
    bad = []
    for path, limit in [(POSTERS / f"{hero}.webp", None), (OUT / "canister.bin", BODY_KB), (OUT / "studio.webp", TEXTURE_KB),
                        (OUT / "pressed.webp", TEXTURE_KB),
                        *((OUT / f"{film}.webp", LABEL_KB) for film in films)]:
        if not path.exists():
            bad.append(f"missing {path.relative_to(ROOT)}")
        elif limit and path.stat().st_size > limit * 1024:
            bad.append(f"{path.relative_to(ROOT)}: {path.stat().st_size / 1024:.0f} KB over the {limit} KB budget")
    if not bad:
        head = unpack_header((OUT / "canister.bin").read_bytes())
        if len(head.get("parts", [])) != 4 or set(head.get("art", {})) != {"size", "centre", "top", "bottom"}:
            bad.append("canister.bin: its parts or art bounds are wrong")
    return bad


def unpack_header(data):
    raw = gzip.decompress(data)
    return json.loads(raw[4:4 + struct.unpack_from("<I", raw)[0]])


def gray(path, *size):
    """An image's alpha or gray values, one byte a pixel."""
    return run("ffmpeg", "-nostdin", "-v", "error", "-i", path, *size, "-f", "rawvideo", "-", capture_output=True).stdout


def art_bounds(png):
    """Where the canister sits in its square picture, in pixels: every film's picture is taken alike."""
    alpha = gray(png, "-vf", "alphaextract,format=gray")
    size = round(len(alpha) ** 0.5)
    rows = [y for y in range(size) if max(alpha[y * size:(y + 1) * size]) > 127]
    return {"size": size, "centre": size // 2, "top": rows[0], "bottom": rows[-1] + 1}


def pack(mesh, shade, art):
    """The app's canister.bin (see CanisterStudio.Mesh) as a small gzip: a length, a JSON header, then
    int16 columns: x, y and z, the two UVs, the normal's three parts and the shading (how open each
    point is to the light, from the app's ao.png) of every vertex, then the triangles. Each value is
    the difference from the one before it in its column, which packs to a tenth of the size."""
    assert mesh[:8] == b"FNDCAN02", "not the app's canister.bin"
    count, *parts = struct.unpack_from("<5I", mesh, 8)
    verts = list(struct.iter_unpack("<10f", mesh[28:28 + 40 * count]))
    index = struct.unpack_from(f"<{sum(parts)}H", mesh, 28 + 40 * count)
    side = round(len(shade) ** 0.5)
    label = {i for i in index[:parts[0]]}
    open_to_light = lambda v: shade[min(side - 1, int(v[9] * side)) * side + min(side - 1, int(v[8] * side))]

    columns = [[round(v[k] / STEP) for v in verts] for k in (0, 1, 2)]
    columns += [[round(v[k] / UV_STEP) for v in verts] for k in (6, 7)]
    columns += [[round(v[k] * 127) for v in verts] for k in (3, 4, 5)]
    columns += [[255 if i in label else open_to_light(v) for i, v in enumerate(verts)], index]
    body = b"".join(array.array("h", (b - a for a, b in zip((0, *column), column))).tobytes() for column in columns)
    head = json.dumps({"vertices": count, "parts": parts, "step": STEP, "uvStep": UV_STEP, "art": art,
                       "bodyR": round(max(math.hypot(v[0], v[2]) for i, v in enumerate(verts) if i in label), 4),
                       "lipX": round(max(v[0] for v in verts), 4)}, separators=(",", ":")).encode()
    head += b" " * (-len(head) % 4)                       # what follows starts on a whole word
    return gzip.compress(struct.pack("<I", len(head)) + head + body, 9, mtime=0)


def bake(filmcam, ref, films, hero):
    webp = lambda src, dest, *opts: run("cwebp", "-quiet", "-metadata", "none", *opts, src, "-o", dest)
    png = lambda src, dest: run("sips", "-s", "format", "png", src, "--out", dest, capture_output=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)

        def show(name):
            dest = tmp / Path(name).name
            dest.write_bytes(run("git", "-C", filmcam, "show", f"{ref}:{APP}/{name}", capture_output=True).stdout)
            return dest

        OUT.mkdir(parents=True, exist_ok=True)
        # The hero's poster: its picture, flat, as its first paint and fallback.
        flat = tmp / "flat.png"
        png(show(f"{hero}.heic"), flat)
        webp(flat, POSTERS / f"{hero}.webp", "-q", "86", "-alpha_q", "90", "-resize", "640", "640")
        art = art_bounds(flat)
        (OUT / "canister.bin").write_bytes(pack(show("Studio/canister.bin").read_bytes(),
                                                gray(show("Studio/ao.png"), "-pix_fmt", "gray"), art))
        webp(show("Studio/studio-env.png"), OUT / "studio.webp", "-q", "90", "-resize", "512", "256")
        webp(show("Studio/crinkle.png"), OUT / "pressed.webp", "-q", "90", "-resize", "128", "128")

        def label(film):
            flat = tmp / f"{film}-label.png"
            png(show(f"{film}-label.heic"), flat)
            webp(flat, OUT / f"{film}.webp", "-q", "86")

        with ThreadPoolExecutor(4) as pool:
            list(pool.map(label, films))
    print(f"build_canister3d: baked the canister and {len(films)} labels")


def main(argv):
    cfg, h = config()
    films, hero = catalogue_films(), h["film"]
    if hero not in films:
        sys.exit(f"build_canister3d: config hero3d.film {hero!r} is not a film in the catalogue")
    if "--check" not in argv:
        filmcam = Path(option(argv, "--filmcam", cfg.get("filmcam", "~/personal/filmcam"))).expanduser()
        bake(filmcam, option(argv, "--ref", "origin/main"), films, hero)
    bad = check(films, hero)
    if bad:
        print("\n".join(f"build_canister3d: {b}" for b in bad))
        return 1
    print(f"build_canister3d: {len(films)} canisters are current")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
