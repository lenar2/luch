#!/usr/bin/env python3
"""Reproduce the native-only raster and static Inter fonts from the approved, exact Pearl R6 assets.

Inputs are the four original public R3 WOFF2 files and OFL license, separately hash-checked.
No network operation is part of the build. Use fontTools with brotli and installed Inkscape.
"""
import argparse
import hashlib
import pathlib
import shutil
import subprocess
import tempfile

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from fontTools.merge import Merger
from fontTools.pens.recordingPen import DecomposingRecordingPen

ASSETS = {
    "luch-inter-r3-latin-3100e775e8.woff2": "3100e775e8616cd2611beecfa23a4263d7037586789b43f035236a2e6fbd4c62",
    "luch-inter-r3-cyrillic-71d5ee93cc.woff2": "71d5ee93cc1e9f1d520a3a8b66456de18c7879d8df09d57fcd2eaff75fef0075",
    "luch-inter-r3-latin-ext-34b9c504ca.woff2": "34b9c504cab7a73e37b746343a449132e56cf7b5481af2cb81dc74dcff25c956",
    "luch-inter-r3-cyrillic-ext-ca15706333.woff2": "ca157063339ac4ad418f214f3abfed119b0798ab4d377386ce5c9e5a7a435ebd",
    "luch-inter-r3-OFL.txt": "5b9321a4298cfeb6b34354164a1c3afc3db114569984c502b9b35d988fd58c57",
}
WORDMARK = "79c2e907ee5ccd4ca77740319d1027e2acf4fb002f17cb62d6aac8e831285676"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def outline(font, codepoint):
    name = font.getBestCmap()[codepoint]
    glyphs = font.getGlyphSet()
    pen = DecomposingRecordingPen(glyphs)
    glyphs[name].draw(pen)
    return pen.value, font["hmtx"].metrics[name]


def prepare(source, repo):
    for name, sha in ASSETS.items():
        assert digest(source / name) == sha, name
    wordmark = repo / "home/frontend/brand-wordmark.svg"
    assert digest(wordmark) == WORDMARK
    res = repo / "mobile/android/app/src/main/res"
    fonts = res / "font"
    fonts.mkdir(parents=True, exist_ok=True)
    drawings = res / "drawable-nodpi"
    drawings.mkdir(parents=True, exist_ok=True)
    assets = repo / "mobile/android/app/src/main/assets"
    assets.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source / "luch-inter-r3-OFL.txt", assets / "inter-ofl.txt")
    png = drawings / "luch_wordmark.png"
    subprocess.run(["inkscape", str(wordmark), "--export-type=png", "--export-width=512",
                    "--export-height=512", "--export-filename=" + str(png)], check=True)
    with tempfile.TemporaryDirectory(prefix="luch-inter-v8-") as scratch:
        for weight in (400, 550):
            paths = []
            sources = []
            for idx, name in enumerate(n for n in ASSETS if n.endswith(".woff2")):
                f = TTFont(source / name, recalcTimestamp=False)
                assert f["name"].getDebugName(1) == "Inter"
                assert f["name"].getDebugName(5) == "Version 4.001;git-66647c0bb"
                f = instantiateVariableFont(f, {"wght": weight}, inplace=True)
                f.flavor = None
                p = pathlib.Path(scratch) / f"{weight}-{idx}.ttf"
                f.save(p)
                paths.append(str(p))
                sources.append(TTFont(p, recalcTimestamp=False))
            merged = Merger().merge(paths)
            merged.recalcTimestamp = False
            merged["OS/2"].usWeightClass = weight
            # The canonical family/glyph geometry is unchanged; unique static names describe the instances.
            labels = ("Regular" if weight == 400 else "Principal 550")
            for platform, encoding, lang in ((3, 1, 0x409), (1, 0, 0)):
                for nameid, value in ((1, "Inter"), (2, labels), (4, "Inter " + labels),
                                      (6, f"Inter-Luch-{weight}"), (16, "Inter"), (17, labels)):
                    merged["name"].setName(value, nameid, platform, encoding, lang)
            # Keep deterministic canonical timestamps across installs; no runtime font fetching.
            merged["head"].created = sources[0]["head"].created
            merged["head"].modified = sources[0]["head"].modified
            out = fonts / f"inter_{weight}.ttf"
            merged.save(out)
            actual = TTFont(out)
            expected = {}
            for original in reversed(sources):
                for cp in original.getBestCmap():
                    expected[cp] = original
            assert set(actual.getBestCmap()) == set(expected)
            # Check every imported codepoint's de-composed vector outline and horizontal metrics,
            # not only font family names. Overlapping web subsets prefer the Latin-first order.
            for cp, original in expected.items():
                assert outline(original, cp) == outline(actual, cp), (weight, hex(cp))
            assert actual["OS/2"].usWeightClass == weight
            assert "fvar" not in actual
            print(f"{out.name} {len(expected)} codepoints weight={weight}: {digest(out)}")
    print(f"{png.name}: {digest(png)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=pathlib.Path, required=True)
    parser.add_argument("--repo", type=pathlib.Path, required=True)
    args = parser.parse_args()
    prepare(args.source.resolve(), args.repo.resolve())
