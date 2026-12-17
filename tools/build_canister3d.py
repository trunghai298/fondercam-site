#!/usr/bin/env python3
"""Bake the site's 3D canisters from the app's own code and art.

Compiles the app's App/Sources/Recipes/Canister3D.swift (from the filmcam repo's origin/main, as
the App Store build has it) with tools/canister3d/main.swift, runs it on every film's cut-out art
and writes, per film in recipes/data/catalogue.json:

  img/films3d/<id>.webp   the unrolled label (1024 px square, no alpha)
  img/films3d/<id>.json   the lathe profile and where the canister sits in its art

The homepage hero (config.json "hero3d": {"film": ...}) and every film page (recipes/film3d.js) read
them. The hero's poster, the hero film's art flat, is written to img/home/canisters/<id>.{webp,png}.

usage: build_canister3d.py [--filmcam PATH] [--check]
--check only verifies every film's files exist and are in budget.
"""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "img/films3d"
POSTERS = ROOT / "img/home/canisters"
BUDGET_KB = 120          # one film: label texture + profile


def run(*args, **kw):
    return subprocess.run([str(a) for a in args], check=True, **kw)


def config():
    cfg = json.loads((ROOT / "config.json").read_text())
    h = cfg.get("hero3d") or {}
    if not h.get("film"):
        sys.exit("build_canister3d: config.json has no hero3d.film")
    return cfg, h


def filmcam_path(argv, cfg):
    if "--filmcam" in argv:
        return Path(argv[argv.index("--filmcam") + 1]).expanduser()
    return Path(cfg.get("filmcam", "~/personal/filmcam")).expanduser()


def catalogue_films():
    cat = json.loads((ROOT / "recipes/data/catalogue.json").read_text(encoding="utf-8"))
    return sorted({r["film"]["id"] for r in cat["recipes"]})


def check(films, hero):
    bad = [f"missing {f.relative_to(ROOT)}" for f in (POSTERS / f"{hero}.webp", POSTERS / f"{hero}.png") if not f.exists()]
    for film in films:
        webp, prof = OUT / f"{film}.webp", OUT / f"{film}.json"
        if not (webp.exists() and prof.exists()):
            bad.append(f"missing img/films3d/{film}.webp or .json")
            continue
        kb = (webp.stat().st_size + prof.stat().st_size) / 1024
        if kb > BUDGET_KB:
            bad.append(f"{film}: {kb:.0f} KB over the {BUDGET_KB} KB budget")
        p = json.loads(prof.read_text())
        if p.get("rings") != len(p.get("r", [])) or "art" not in p:
            bad.append(f"{film}.json: ring count or art bounds wrong")
    return bad


def bake(filmcam, films, hero):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        show = lambda path, dest: dest.write_bytes(run("git", "-C", filmcam, "show", f"origin/main:{path}", capture_output=True).stdout)
        show("App/Sources/Recipes/Canister3D.swift", tmp / "Canister3D.swift")
        arts = []
        for film in films:
            art = tmp / f"{film}.heic"
            show(f"App/Resources/FilmCanisters/{film}.heic", art)
            try:
                show(f"App/Resources/FilmCanisters/{film}-back.png", tmp / f"{film}-back.png")
            except subprocess.CalledProcessError:
                pass
            arts.append(art)
        run("swiftc", "-O", "-suppress-warnings", tmp / "Canister3D.swift", ROOT / "tools/canister3d/main.swift", "-o", tmp / "canister3d")
        run(tmp / "canister3d", tmp / "out", *arts, capture_output=True)
        OUT.mkdir(parents=True, exist_ok=True)
        for film in films:
            run("cwebp", "-quiet", "-q", "86", "-metadata", "none", tmp / "out" / f"{film}.png", "-o", OUT / f"{film}.webp")
            prof = json.loads((tmp / "out" / f"{film}.json").read_text())
            (OUT / f"{film}.json").write_text(json.dumps(prof, separators=(",", ":"), sort_keys=True) + "\n")
        # The hero's poster: the same art, flat, as its first paint and fallback.
        png = tmp / f"{hero}.png"
        run("sips", "-s", "format", "png", tmp / f"{hero}.heic", "--out", png, capture_output=True)
        run("cwebp", "-quiet", "-q", "86", "-alpha_q", "90", "-resize", "640", "640", "-metadata", "none", png, "-o", POSTERS / f"{hero}.webp")
        run("sips", "-Z", "480", png, "--out", POSTERS / f"{hero}.png", capture_output=True)
    print(f"build_canister3d: baked {len(films)} films")


def main(argv):
    cfg, h = config()
    films, hero = catalogue_films(), h["film"]
    if hero not in films:
        sys.exit(f"build_canister3d: config hero3d.film {hero!r} is not a film in the catalogue")
    if "--check" not in argv:
        bake(filmcam_path(argv, cfg), films, hero)
    bad = check(films, hero)
    if bad:
        print("\n".join(f"build_canister3d: {b}" for b in bad))
        return 1
    print(f"build_canister3d: {len(films)} canisters are current")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
