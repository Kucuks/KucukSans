"""Export editable paths from each weight of Kucuk Sans."""

import argparse
from html import escape
from pathlib import Path
from unicodedata import category, name as unicode_name
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

try:
    import pathops
    from fontTools.ttLib.removeOverlaps import skPathFromGlyph
except ImportError:
    pathops = None
    skPathFromGlyph = None

from build_font import FAMILY


UPPER = "ABCÇDEFGĞHIİJKLMNOÖPRSŞTUÜVYZQWX"
LOWER = "abcçdefgğhıijklmnoöprsştuüvyzqwx"
NUMBERS = "0123456789"
WEIGHTS = range(100, 901, 100)
INK, MUTED, PAPER = "#202831", "#55636c", "#f5f6f3"


def simplify_outline(source):
    try:
        return pathops.simplify(source, clockwise=True, keep_starting_points=False)
    except pathops.PathOpsError:
        for precision in (32, 8, 1):
            snapped = pathops.Path()
            for verb, points in source:
                snapped.add(verb, *((round(x * precision) / precision, round(y * precision) / precision)
                                    for x, y in points))
            try:
                return pathops.simplify(snapped, clockwise=True, keep_starting_points=False)
            except pathops.PathOpsError:
                continue
        raise


class ProofFace:
    def __init__(self, font, weight):
        self.glyphset = font.getGlyphSet(location={"opsz": 32, "wght": weight})
        self.cmap = font.getBestCmap()
        self.em = font["head"].unitsPerEm
        self.outlines = {}

    def outline(self, glyph):
        if glyph not in self.outlines:
            pen = SVGPathPen(self.glyphset, ntos=lambda number: f"{number:.3f}".rstrip("0").rstrip("."))
            if pathops is not None and skPathFromGlyph is not None:
                source = skPathFromGlyph(glyph, self.glyphset)
                if source:
                    outline = simplify_outline(source)
                    for contour in outline.contours:
                        # Boolean rounding can leave a microscopic closed sliver.
                        if abs(contour.area) > self.em * self.em * 0.000001:
                            contour.draw(pen)
                    left, _, right, _ = outline.bounds
                    self.outlines[glyph] = pen.getCommands(), (left + right) / 2
                else:
                    self.outlines[glyph] = "", 0
            else:
                self.glyphset[glyph].draw(pen)
                bpen = BoundsPen(self.glyphset)
                self.glyphset[glyph].draw(bpen)
                if bpen.bounds:
                    left, _, right, _ = bpen.bounds
                    self.outlines[glyph] = pen.getCommands(), (left + right) / 2
                else:
                    self.outlines[glyph] = "", 0
        return self.outlines[glyph]

    def letter(self, char, x, baseline, size, key):
        path, center = self.outline(self.cmap[ord(char)])
        scale = size / self.em
        return (f'<path id="{key}" fill="{INK}" d="{escape(path)}" '
                f'transform="translate({x - center * scale:.5f} {baseline}) scale({scale:.8f} {-scale:.8f})"/>')


def label(value, x, y, size, color=INK, weight=400, anchor="start"):
    return (f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{escape(value)}</text>')


def rect(x, y, width, height, color, radius=0):
    return f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{radius}" fill="{color}"/>'


def sheet(width, height, title, description):
    return [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="title description" '
            'font-family="system-ui, sans-serif" fill-rule="nonzero">',
            f'<title id="title">{escape(title)}</title>', f'<desc id="description">{escape(description)}</desc>',
            rect(0, 0, width, height, PAPER)]


def svg_string(lines):
    return "\n".join((*lines, "</svg>")) + "\n"


def groups(font):
    repertoire = {group: [] for group in ("Türkçe ve temel Latin", "Genişletilmiş Latin", "Yunanca", "Kiril", "Diğer harfler", "Rakamlar")}
    core = {char for char in UPPER + LOWER}
    repertoire["Türkçe ve temel Latin"] = [char for pair in zip(UPPER, LOWER, strict=True) for char in pair]
    for codepoint in sorted(font.getBestCmap()):
        char = chr(codepoint)
        if char in core or not category(char).startswith("L"):
            continue
        script = unicode_name(char).split()[0]
        group = {"LATIN": "Genişletilmiş Latin", "GREEK": "Yunanca", "CYRILLIC": "Kiril"}.get(script, "Diğer harfler")
        repertoire[group].append(char)
    repertoire["Rakamlar"] = list(NUMBERS)
    return repertoire


def atlas(font, weight):
    columns, pitch, row_height = 18, 65, 74
    width = 48 + columns * pitch
    repertoire = groups(font)
    height = 105 + sum(36 + ((len(chars) + columns - 1) // columns) * row_height for chars in repertoire.values())
    family = font["name"].getDebugName(1)
    version = font["name"].getDebugName(5).removeprefix("Version ")
    letter_count = sum(len(chars) for chars in repertoire.values()) - len(NUMBERS)
    lines = sheet(width, height, f"{family} {version} · {weight} ağırlık", "Her glif kendi düzenlenebilir SVG yolu ve Unicode koduyla gösterilir.")
    lines.extend((label(f"{family} · Harfler ve rakamlar", 24, 42, 26, weight=650),
                  label(version, width - 24, 42, 13, MUTED, anchor="end"),
                  label(f"{letter_count:,} harf · {weight} ağırlık · 33 px".replace(",", "."), 24, 71, 14, MUTED)))
    face, y = ProofFace(font, weight), 93
    for title, chars in repertoire.items():
        lines.append(label(f"{title} · {len(chars)}", 24, y + 21, 16, weight=650))
        y += 36
        for index, char in enumerate(chars):
            row, col = divmod(index, columns)
            left, top = 24 + col * pitch, y + row * row_height
            lines.append(f'<g id="U-{ord(char):04X}"><title>{escape(unicode_name(char))}</title>')
            lines.append(rect(left, top, pitch - 4, row_height - 4, "#fff", 5))
            lines.append(face.letter(char, left + 30.5, top + 43, 33, f"harf-{ord(char):04X}"))
            lines.append(label(f"U+{ord(char):04X}", left + 30.5, top + 65, 9, MUTED, anchor="middle"))
            lines.append("</g>")
        y += ((len(chars) + columns - 1) // columns) * row_height
    return svg_string(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("font", type=Path)
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with TTFont(args.font) as font:
        if font["name"].getDebugName(1) != FAMILY:
            parser.error(f"the input family must be {FAMILY}")
        with ZipFile(args.out / "kucuk-sans-svg-100-900.zip", "w", compression=ZIP_DEFLATED) as bundle:
            for weight in WEIGHTS:
                specimen = atlas(font, weight)
                entry = ZipInfo(f"kucuk-sans-{weight}.svg")
                entry.compress_type = ZIP_DEFLATED
                bundle.writestr(entry, specimen.encode())
                if weight == 400:
                    (args.out / "kucuk-sans-tum-harfler.svg").write_text(specimen, encoding="utf-8")


if __name__ == "__main__":
    main()
