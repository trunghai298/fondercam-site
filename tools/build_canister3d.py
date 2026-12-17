#!/usr/bin/env python3
"""Bake the homepage's 3D canister from the app's own code and art.

Compiles the app's App/Sources/Recipes/Canister3D.swift (from the filmcam repo's origin/main, as
the App Store build has it) with tools/canister3d/main.swift, runs it on each film's cut-out art
and writes, per film:

  img/films3d/<id>.webp   the unrolled label (1024 px square, no alpha)
  img/films3d/<id>.json   the lathe profile and where the canister sits in its art

The films baked are those named in config.json's "hero3d": {"film": ...}. The poster the page shows
before the 3D draws is that film's art, written to img/home/canisters/<id>.{webp,png}.

usage: build_canister3d.py [--filmcam PATH] [--check]
--check only verifies the files for the configured film exist and are in budget.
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


def check(film):
    bad = []
    for f in (OUT / f"{film}.webp", OUT / f"{film}.json", POSTERS / f"{film}.webp", POSTERS / f"{film}.png"):
        if not f.exists():
            bad.append(f"missing {f.relative_to(ROOT)}")
    if not bad:
        kb = ((OUT / f"{film}.webp").stat().st_size + (OUT / f"{film}.json").stat().st_size) / 1024
        if kb > BUDGET_KB:
            bad.append(f"{film}: {kb:.0f} KB over the {BUDGET_KB} KB budget")
        prof = json.loads((OUT / f"{film}.json").read_text())
        if prof.get("rings") != len(prof.get("r", [])):
            bad.append(f"{film}.json: ring count does not match")
    return bad


def bake(filmcam, film):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        show = lambda path, dest: dest.write_bytes(run("git", "-C", filmcam, "show", f"origin/main:{path}", capture_output=True).stdout)
        show("App/Sources/Recipes/Canister3D.swift", tmp / "Canister3D.swift")
        art = tmp / f"{film}.heic"
        show(f"App/Resources/FilmCanisters/{film}.heic", art)
        try:
            show(f"App/Resources/FilmCanisters/{film}-back.png", tmp / f"{film}-back.png")
        except subprocess.CalledProcessError:
            pass
        run("swiftc", "-O", "-suppress-warnings", tmp / "Canister3D.swift", ROOT / "tools/canister3d/main.swift", "-o", tmp / "canister3d")
        run(tmp / "canister3d", tmp / "out", art)
        OUT.mkdir(parents=True, exist_ok=True)
        run("cwebp", "-quiet", "-q", "86", "-metadata", "none", tmp / "out" / f"{film}.png", "-o", OUT / f"{film}.webp")
        prof = json.loads((tmp / "out" / f"{film}.json").read_text())
        (OUT / f"{film}.json").write_text(json.dumps(prof, separators=(",", ":"), sort_keys=True) + "\n")
        # The poster: the same art, flat, as the first paint and the fallback.
        png = tmp / f"{film}.png"
        run("sips", "-s", "format", "png", art, "--out", png, capture_output=True)
        run("cwebp", "-quiet", "-q", "86", "-alpha_q", "90", "-resize", "640", "640", "-metadata", "none", png, "-o", POSTERS / f"{film}.webp")
        run("sips", "-Z", "480", png, "--out", POSTERS / f"{film}.png", capture_output=True)
    print(f"build_canister3d: baked {film}")


def main(argv):
    cfg, h = config()
    film = h["film"]
    if "--check" not in argv:
        bake(filmcam_path(argv, cfg), film)
    bad = check(film)
    if bad:
        print("\n".join(f"build_canister3d: {b}" for b in bad))
        return 1
    print("build_canister3d: hero canister is current")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
