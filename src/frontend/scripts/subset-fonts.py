"""Subset the 間 (ma) page's fonts to the glyphs it actually shows.

Re-run whenever text in src/ma changes (a new kanji, kana or Latin character in any .tsx, .ts
or .css file there), otherwise the new character falls back to a system font:

    pnpm fonts
    # = uvx --from fonttools --with brotli python scripts/subset-fonts.py

Inputs are the Fontsource packages in node_modules (keep them in package.json); outputs are
src/ma/fonts/*.woff2 and src/ma/fonts/fonts.css, both committed. The run is idempotent: it
deletes the previous woff2 files and rewrites everything from scratch.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
MA = ROOT / "src" / "ma"
OUT = MA / "fonts"
FONTSOURCE = ROOT / "node_modules" / "@fontsource"

LAYOUT_FEATURES = ["kern", "liga", "vert", "vrt2", "palt"]

ASCII_PRINTABLE = {chr(c) for c in range(0x20, 0x7F)}
MACRONS = set("āīūēōĀĪŪĒŌ")
BASELINE = (
    ASCII_PRINTABLE
    | set("間音静白墨流し枯山水縦書き障子桜水琴窟月落款")
    | set("、。「」・ー〜")
    | set("0123456789")
    | MACRONS
)
LATIN_1 = {chr(c) for c in range(0xA0, 0x100)}

STRING_RE = re.compile(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'|`(?:[^`\\]|\\.)*`', re.S)
JSX_TEXT_RE = re.compile(r">([^<>{}]+)<")


@dataclass(frozen=True)
class Face:
    family: str
    package: str
    weight: int
    style: str
    slug: str
    latin_only: bool


FACES = [
    Face("Shippori Mincho", "shippori-mincho", 400, "normal", "shippori-mincho-400", False),
    Face(
        "Zen Kaku Gothic New",
        "zen-kaku-gothic-new",
        300,
        "normal",
        "zen-kaku-gothic-new-300",
        False,
    ),
    Face("Cormorant Garamond", "cormorant-garamond", 400, "normal", "cormorant-garamond-400", True),
    Face(
        "Cormorant Garamond",
        "cormorant-garamond",
        400,
        "italic",
        "cormorant-garamond-400-italic",
        True,
    ),
]


def source_files() -> list[Path]:
    files = []
    for pattern in ("**/*.tsx", "**/*.ts", "**/*.css"):
        files += [p for p in MA.glob(pattern) if OUT not in p.parents]
    return sorted(set(files))


def scan() -> set[str]:
    chars: set[str] = set()
    for path in source_files():
        text = path.read_text(encoding="utf-8")
        chars |= {c for c in text if ord(c) > 0x7F}
        literals = [m.group(0)[1:-1] for m in STRING_RE.finditer(text)]
        literals += JSX_TEXT_RE.findall(text) if path.suffix == ".tsx" else []
        for lit in literals:
            chars |= {c for c in lit if c in ASCII_PRINTABLE}
    return {c for c in chars if c.isprintable() or c == " "}


def is_latin_side(c: str) -> bool:
    cp = ord(c)
    return cp < 0x2E80 and not 0x2000 <= cp <= 0x200F


def candidates(face: Face) -> list[Path]:
    files = FONTSOURCE / face.package / "files"
    return sorted(files.glob(f"{face.package}-*-{face.weight}-{face.style}.woff2"))


def cover(face: Face, wanted: set[int]) -> tuple[list[tuple[Path, set[int]]], set[int]]:
    cmaps = {}
    for path in candidates(face):
        with TTFont(path, lazy=True) as font:
            cmaps[path] = set(font.getBestCmap()) & wanted
    picked: list[tuple[Path, set[int]]] = []
    left = set(wanted)
    while left:
        best = max(cmaps, key=lambda p: (len(cmaps[p] & left), -p.stat().st_size), default=None)
        if best is None or not cmaps[best] & left:
            break
        picked.append((best, cmaps[best] & left))
        left -= cmaps[best]
    return picked, left


def subset_to(src: Path, dst: Path, unicodes: set[int]) -> None:
    options = subset.Options()
    options.layout_features = LAYOUT_FEATURES
    options.flavor = "woff2"
    options.hinting = False
    options.desubroutinize = True
    font = subset.load_font(str(src), options)
    subsetter = subset.Subsetter(options)
    subsetter.populate(unicodes=unicodes)
    subsetter.subset(font)
    subset.save_font(font, str(dst), options)
    font.close()


def unicode_range(cps: set[int]) -> str:
    runs: list[list[int]] = []
    for cp in sorted(cps):
        if runs and cp == runs[-1][1] + 1:
            runs[-1][1] = cp
        else:
            runs.append([cp, cp])
    return ", ".join(f"U+{a:X}" if a == b else f"U+{a:X}-{b:X}" for a, b in runs)


def gsub_tags(path: Path) -> list[str]:
    with TTFont(path) as font:
        if "GSUB" not in font:
            return []
        return sorted({r.FeatureTag for r in font["GSUB"].table.FeatureList.FeatureRecord})


def main() -> int:
    if not FONTSOURCE.is_dir():
        print(f"missing {FONTSOURCE}; run pnpm install first", file=sys.stderr)
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.woff2"):
        old.unlink()

    scanned = scan()
    jp_chars = scanned | BASELINE
    latin_chars = {c for c in scanned if is_latin_side(c)} | ASCII_PRINTABLE | LATIN_1 | MACRONS
    print(
        f"scanned {len(source_files())} files: {len(scanned)} characters, "
        f"{len({c for c in scanned if not is_latin_side(c)})} of them CJK"
    )

    rules: list[str] = []
    rows: list[tuple[str, int, int]] = []
    for face in FACES:
        wanted = {ord(c) for c in (latin_chars if face.latin_only else jp_chars)}
        picked, missing = cover(face, wanted)
        if missing:
            shown = "".join(chr(cp) for cp in sorted(missing))
            print(f"  {face.slug}: {len(missing)} glyphs not in source, skipped: {shown}")
        for i, (src, cps) in enumerate(picked):
            name = f"{face.slug}.woff2" if i == 0 else f"{face.slug}-{i}.woff2"
            subset_to(src, OUT / name, cps)
            rows.append((name, (OUT / name).stat().st_size, len(cps)))
            lines = [
                "@font-face {",
                f'  font-family: "{face.family}";',
                f"  font-style: {face.style};",
                f"  font-weight: {face.weight};",
                "  font-display: swap;",
                f'  src: url("./{name}") format("woff2");',
            ]
            if len(picked) > 1:
                lines.append(f"  unicode-range: {unicode_range(cps)};")
            rules.append("\n".join([*lines, "}"]))

    header = "/* Generated by scripts/subset-fonts.py (pnpm fonts). Do not edit. */\n\n"
    (OUT / "fonts.css").write_text(header + "\n\n".join(rules) + "\n", encoding="utf-8")

    print(f"\n{'file':<40}{'glyphs':>8}{'bytes':>10}")
    for name, size, count in rows:
        print(f"{name:<40}{count:>8}{size:>10,}")
    total = sum(size for _, size, _ in rows)
    print(f"{'total':<40}{'':>8}{total:>10,}")

    for name, *_ in rows:
        print(f"GSUB {name}: {' '.join(gsub_tags(OUT / name)) or '(none)'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
