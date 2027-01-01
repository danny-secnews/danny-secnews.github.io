"""Prepare self-hosted variable WOFF2 assets offline. No font build during publication."""
import argparse
from hashlib import sha256
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

ASSETS = Path(__file__).resolve().parents[1] / "docs" / "assets"
SOURCE = ASSETS / "pretendard.woff2"
OUTPUT = ASSETS / "fonts"
ORDER = Path(__file__).with_name("font-usage.txt")
# Retain the old core for browsers still using v1.css.
LEGACY = OUTPUT / "core.woff2"
FREQUENT = set(map(ord, "\u00a0·…’‘“”←→–↑「」é‹›‧↗—ö↓×²₩✓▼▶−™"))


def partition(points):
    # Frozen sample so each new daily issue does not invalidate browser caches.
    popular = [ord(c) for c in ORDER.read_text(encoding="utf8") if not c.isspace()]
    hangul = {n for n in points if 0xAC00 <= n <= 0xD7A3}
    if len(set(popular)) != len(popular) or not set(popular) <= hangul:
        raise ValueError("Invalid Hangul sample")
    core = {n for n in points if n < 0x100 or 0x2000 <= n <= 0x206F
            or 0x2190 <= n <= 0x21FF or 0x3000 <= n <= 0x301F
            or n in {0x20A9, 0x2122, 0x2212, 0x25B6, 0x25BC, 0x2713}}
    primary = {n for n in core if n < 128 or n in FREQUENT}
    yield "core-v2", primary
    yield "signs-v2", core - primary
    yield "ko-common", set(popular[:440])
    yield "ko-news", set(popular[440:])
    for name, remaining in (("ko", hangul - set(popular)), ("ext", points - core - hangul)):
        codes = sorted(remaining)
        for i in range(0, len(codes), 640):
            yield f"{name}-{i // 640:02}", set(codes[i:i+640])


def ranges(points):
    spans = []
    for n in sorted(points):
        if not spans or n > spans[-1][1] + 1:
            spans.append([n, n])
        else:
            spans[-1][1] = n
    return ",".join(f"U+{a:X}" if a == b else f"U+{a:X}-{b:X}" for a, b in spans)


def write_face(path, points):
    font = TTFont(SOURCE, recalcTimestamp=False)
    opts = subset.Options()
    opts.name_IDs = ["*"]
    opts.name_languages = ["*"]
    opts.layout_features = ["*"]
    if path.stem in ("core-v2", "signs-v2"):
        # Preserve shaping, kerning and tabular numbers used by charts and filters.
        opts.layout_features = ["calt", "clig", "kern", "locl", "tnum", "case", "cpsp",
                                "liga", "ccmp", "rlig", "mark", "mkmk"]
    opts.notdef_outline = True
    cutter = subset.Subsetter(options=opts)
    cutter.populate(unicodes=points)
    cutter.subset(font)
    # Rename the derivative family and named instances. Retain attribution and OFL metadata.
    for record in font["name"].names:
        if record.nameID not in {7, 9}:
            old = record.toUnicode()
            renamed = old.replace("Pretendard Variable", "SecNews Sans").replace("PretendardVariable", "SecNewsSans")
            if old != renamed:
                record.string = renamed.encode(record.getEncoding())
    font.save(path)


def build(check):
    if sha256(SOURCE.read_bytes()).hexdigest() != "9599f12fd42fc0bce1cd50b47a0c022e108d7aa64dd0d1bb0ed44f3282d900b4":
        raise ValueError("Review the font version and license before updating")
    original = TTFont(SOURCE)
    chars = original.getBestCmap()
    remaining = set(chars)
    rules = ["/* SecNews Sans · variable subsets of Pretendard 1.3.9 · SIL OFL 1.1 · ../pretendard-LICENSE.txt */"]
    if not check:
        OUTPUT.mkdir(exist_ok=True)
    files = {LEGACY}
    for name, points in partition(set(chars)):
        path = OUTPUT / (name + ".woff2")
        files.add(path)
        if not check:
            write_face(path, points)
        part = TTFont(path)
        if name == "core-v2":
            for table, features in (("GSUB", {"tnum", "clig", "calt", "locl"}), ("GPOS", {"kern"})):
                if not features <= {r.FeatureTag for r in part[table].table.FeatureList.FeatureRecord}:
                    raise ValueError(f"Missing {table} features")
        cmap = part.getBestCmap()
        if set(cmap) != points or not points <= remaining or not points:
            raise ValueError(f"{name} coverage mismatch")
        remaining -= points
        if part["name"].getDebugName(1) != "SecNews Sans" or not part["name"].getDebugName(13):
            raise ValueError(f"{name} name or license mismatch")
        axis, = part["fvar"].axes
        if (axis.axisTag, axis.minValue, axis.maxValue) != ("wght", 45, 930) or "gvar" not in part:
            raise ValueError(f"{name} weight range changed")
        if any(part["hmtx"][cmap[c]][0] != original["hmtx"][chars[c]][0] for c in points):
            raise ValueError(f"{name} advance width changed")
        rules.append('@font-face{font-family:"SecNews Sans";src:url("' + path.name +
                     '") format("woff2");font-weight:45 920;font-display:swap;unicode-range:' + ranges(points) + '}')
        print(name, len(points), path.stat().st_size, flush=True)
    if remaining or files != set(OUTPUT.glob("*.woff2")):
        raise ValueError("Unexpected files or unmapped characters")
    sheet = OUTPUT / "v2.css"
    content = "\n".join(rules) + "\n"
    if not check:
        sheet.write_text(content, encoding="utf8", newline="\n")
    if sheet.read_text(encoding="utf8") != content:
        raise ValueError("Stale unicode ranges")
    print(f"Verified {len(chars)} characters in {len(files)} files")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify existing assets without writing files")
    build(parser.parse_args().check)
