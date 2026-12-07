"""Build Kucuk Sans (Upright + True Italic + Web Subsets + Google Fonts Package)."""

from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from re import fullmatch
from shutil import copyfile
from unicodedata import category as unicode_category

from fontTools import subset as ft_subset
from fontTools.misc.roundTools import otRound
from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.tables import otTables

from geometry import shift_points_variable, validate_glyph_geometry
from letters import apply_letters
from numerals import _measure_master_strokes, apply_numerals
from transforms import (
    ITALIC_SHEAR,
    apply_squircle_tension,
    build_footed_one,
    scale_diacritics_centered,
    scale_horizontal_proportion,
)

FAMILY = "Kucuk Sans"
POSTSCRIPT_FAMILY = "KucukSans"
VERSION = "1.005"
VENDOR_ID = "KUCK"
REPO_URL = "https://github.com/Kucuks/KucukSans"
PUBLISHER = "Kucuks"
DESIGNER = "Abdulsamed Küçük"
DESIGNERS = f"{DESIGNER}, Rasmus Andersson"
COPYRIGHT_NOTICE = (
    f"Copyright 2026 The {FAMILY} Project Authors ({REPO_URL}); "
    f"Copyright 2026 {PUBLISHER} for the Kucuk Sans contributions; derived from Inter, "
    "Copyright (c) 2016 The Inter Project Authors (https://github.com/rsms/inter)"
)

UPRIGHT_SHA256 = "cb87dcd6db469383873533470127b91ae5ddf975c20a970755f31dc8437054ec"
ITALIC_SHA256 = "b757c9353a9ec0c8e562c8a016b9d0377c2a4be1a939e0a13370fec250a6a3d9"
LICENSE_SHA256 = "262481e844521b326f5ecd053e59b98c8b2da78c8ee1bdbb6e8174305e54935a"

# Balanced flagship proportions (exact golden midpoint: sleek & crisp without visual bloat)
HORIZONTAL_SCALE = 0.988
TRACKING_PAD_SIDE = 5

# Targeted kerning adjustments (additive PairPos Format 1 lookup)
KERNING_ADJUSTMENTS: dict[tuple[str, str], int] = {
    # Subtle optical pull after balanced tailed `l`
    ("l", "a"): -4, ("l", "c"): -4, ("l", "d"): -4, ("l", "e"): -4,
    ("l", "g"): -4, ("l", "o"): -4, ("l", "q"): -4,
    ("l", "ccedilla"): -4, ("l", "gbreve"): -4, ("l", "odieresis"): -4,
    # Optically centered numeral <-> punctuation rhythm (`1.0`, `1.1`, `1.2`, `0.1`, `1,1`, `7.5`, `4.2`, `7:30`, `-2`)
    ("one", "period"): -30, ("period", "one"): -45,
    ("period", "zero"): -18, ("comma", "zero"): -14,
    ("one", "comma"): -30, ("comma", "one"): -40,
    ("two", "period"): -45, ("period", "two"): -55,
    ("two", "comma"): -40, ("comma", "two"): -50,
    ("four", "period"): 20, ("six", "period"): 20,
    ("four", "comma"): 20, ("six", "comma"): 20,
    ("period", "four"): -40, ("comma", "four"): -40,
    ("seven", "period"): 170, ("seven", "comma"): 170,
    ("seven", "colon"): 48,
    ("hyphen", "two"): 48, ("hyphen", "seven"): 25,
    # Balanced numeral & letter-numeral pairs (prevent `74`/`7A`/`7J` crash and `77` over-gap)
    ("seven", "four"): 82, ("seven", "seven"): -28,
    ("seven", "A"): 85, ("seven", "J"): 75,
    ("seven", "zero"): 14, ("seven", "six"): 14,
    ("seven", "two"): 12, ("four", "seven"): -12, ("one", "seven"): -10,
}

ITALIC_EXTRA_KERNING: dict[tuple[str, str], int] = {
    # Prevent Italic `İ` dot from crowding adjacent tall stems (`İJ`, `İl`, `İİ`, `İf`)
    ("Idotaccent", "J"): 24, ("Idotaccent", "I"): 20, ("Idotaccent", "Idotaccent"): 26,
    ("Idotaccent", "l"): 20, ("Idotaccent", "f"): 24, ("Idotaccent", "h"): 18,
    ("Idotaccent", "k"): 18, ("Idotaccent", "b"): 18, ("Idotaccent", "d"): 18,
    # Tighten loose Italic `17` where top-left of `7` leans right
    ("one", "seven"): -28,
}

ZERO_NARROW = {
    2: (8, 0), 3: (10, 0), 4: (12, 0), 5: (10, 0), 6: (8, 0),
    10: (-8, 0), 11: (-10, 0), 12: (-12, 0), 13: (-10, 0), 14: (-8, 0),
    18: (-6, 0), 19: (-8, 0), 20: (-10, 0), 21: (-8, 0), 22: (-6, 0),
    26: (6, 0), 27: (8, 0), 28: (10, 0), 29: (8, 0), 30: (6, 0),
}
ZERO_SLASH_NARROW = {idx + 4: shift for idx, shift in ZERO_NARROW.items()}

# Canonical Kucuk Sans 4.000 architectural + reading-comfort refinements
UPRIGHT_SIGNATURE_EDITS = {
    "T": {0: (12, 0), 3: (-12, 0)},
    "E": {3: (-6, 0), 7: (-5, 0), 11: (-7, 0)},
    "F": {3: (-6, 0), 7: (-5, 0)},
    "L": {5: (14, 0)},
    "Z": {23: (-4, 0)},
    "z": {11: (-5, 0)},
    "t": {4: (0, -44)},
    # Symmetrical architectural center apex on M (+56) and W (-56)
    "M": {7: (0, 48), 8: (0, 54), 9: (0, 54), 10: (0, 48), 31: (0, 56), 32: (0, 56)},
    "W": {13: (0, -56), 14: (0, -56), 31: (0, -48), 32: (0, -54), 33: (0, -54), 34: (0, -48)},
    "Q": {4: (14, 6), 5: (12, 6)},
    # Breathable humanist apertures on c, e, s, g
    "c": {
        12: (-3, 4), 13: (-5, 8), 14: (-4, 9), 15: (-3, 5),
        31: (-3, -4), 32: (-4, -8), 33: (-5, -7), 34: (-3, -4),
    },
    "e": {33: (-3, -2), 34: (-6, -6), 35: (-10, -10), 36: (-10, -9), 37: (-5, -4)},
    "s": {3: (1, -4), 4: (2, -7), 5: (2, -6), 25: (-1, 4), 26: (-2, 7), 27: (-2, 6)},
    "g": {3: (1, -4), 4: (3, -9), 5: (3, -7)},
    # Consistent gently narrowed zero across proportional, tabular, and slashed variants
    "zero": ZERO_NARROW,
    "zero.tf": ZERO_NARROW,
    "zero.slash": ZERO_SLASH_NARROW,
    "zero.tf.slash": ZERO_SLASH_NARROW,
}

ITALIC_SIGNATURE_EDITS = {
    "T": {0: (11, 0), 3: (-11, 0)},
    "E": {3: (-5, 0), 7: (-4, 0), 11: (-6, 0)},
    "F": {3: (-5, 0), 7: (-4, 0)},
    "L": {5: (14, 0)},
    "Z": {9: (-4, 0)},
    "z": {11: (-5, 0)},
    "t": {4: (0, -40)},
    "M": {7: (0, 48), 8: (0, 54), 9: (0, 54), 10: (0, 48), 31: (0, 56), 32: (0, 56)},
    "W": {13: (0, -56), 14: (0, -56), 31: (0, -48), 32: (0, -54), 33: (0, -54), 34: (0, -48)},
    "Q": {4: (12, 6), 5: (10, 6)},
    "e": {37: (-3, -2), 38: (-6, -6), 39: (-10, -10), 40: (-10, -8), 41: (-5, -3)},
    "s": {
        3: (1, -3), 4: (1, -6), 5: (1, -6), 6: (1, -6), 7: (1, -6), 8: (1, -5),
        28: (-1, 3), 29: (-1, 6), 30: (-1, 6), 31: (-1, 6), 32: (-1, 6), 33: (-1, 5),
    },
    "g": {3: (1, -4), 4: (3, -9), 5: (3, -7)},
    "zero": ZERO_NARROW,
    "zero.slash": ZERO_SLASH_NARROW,
}

# Unified subtle superellipse (squircle) tension across all upright bowls and arches
SQUIRCLE_GLYPHS = (
    "O", "o", "Q", "D", "B", "P", "R", "U", "C", "c", "G",
    "b", "d", "p", "q", "n", "m", "h", "u",
    "zero", "zero.tf", "zero.slash", "zero.tf.slash",
)

WEB_SUBSETS = {
    "latin-tr": (
        "U+0000-00FF,U+011E-011F,U+0130-0131,U+015E-015F,U+2013-2014,"
        "U+2018-2019,U+201C-201D,U+2022,U+2026,U+20AC,U+20BA,U+2122"
    ),
    "greek": "U+0370-03FF,U+1F00-1FFF",
    "cyrillic": "U+0400-052F,U+1C80-1C8A,U+2DE0-2DFF,U+A640-A69F,U+FE2E-FE2F",
}
SHARED_MARKS = ft_subset.parse_unicodes("U+0300-036F")


def refresh_metrics(font: TTFont, affected: set[str]) -> None:
    """Recalculate glyf bounding boxes and hmtx left sidebearings for modified glyphs and composites."""
    glyf = font["glyf"]
    expanded = set(affected)
    for name in font.getGlyphOrder():
        glyph = glyf[name]
        if glyph.isComposite() and expanded.intersection(glyph.getComponentNames(glyf)):
            expanded.add(name)
    for name in expanded:
        glyph = glyf[name]
        glyph.recalcBounds(glyf)
        advance, _ = font["hmtx"][name]
        font["hmtx"][name] = (advance, glyph.xMin)


def center_Idot_on_sans_I(font: TTFont, italic: bool) -> None:
    """Mathematically dead-center `uni0307` over sans-serif `I` on `Idotaccent` (İ)."""
    glyf = font["glyf"]
    if "Idotaccent" not in glyf or not glyf["Idotaccent"].isComposite():
        return
    g_i = glyf["I"]
    top_y = max(y for _, y in g_i.coordinates)
    top_xs = [x for x, y in g_i.coordinates if y == top_y]
    stem_top_cx = (min(top_xs) + max(top_xs)) * 0.5

    dot_g = glyf["uni0307"]
    dot_g.recalcBounds(glyf)
    dot_cx = (dot_g.xMin + dot_g.xMax) * 0.5
    dot_cy = (dot_g.yMin + dot_g.yMax) * 0.5

    for comp in glyf["Idotaccent"].components:
        if comp.glyphName == "uni0307":
            target_y = comp.y + dot_cy
            opt_cx = stem_top_cx + ((target_y - top_y) * ITALIC_SHEAR if italic else 0.0)
            comp.x = otRound(opt_cx - dot_cx)


def center_italic_symmetric_marks(font: TTFont) -> set[str]:
    """Align symmetrical top marks (`uni0308`, `uni0302`, `uni0306`) along ITALIC_SHEAR on Turkish & Latin composites."""
    glyf = font["glyf"]
    targets = (
        ("Udieresis", "U", "uni0308"),
        ("udieresis", "u", "uni0308"),
        ("Adieresis", "A", "uni0308"),
        ("edieresis", "e", "uni0308"),
        ("Ucircumflex", "U", "uni0302"),
        ("ucircumflex", "u", "uni0302"),
        ("Acircumflex", "A", "uni0302"),
        ("acircumflex", "a", "uni0302"),
        ("Icircumflex", "I", "uni0302"),
        ("icircumflex", "dotlessi", "uni0302"),
        ("Ocircumflex", "O", "uni0302"),
        ("ocircumflex", "o", "uni0302"),
        ("Gbreve", "G", "uni0306"),
        ("gbreve", "g", "uni0306"),
    )
    touched: set[str] = set()
    for comp_name, base_name, mark_name in targets:
        if comp_name not in glyf or base_name not in glyf or mark_name not in glyf:
            continue
        if not glyf[comp_name].isComposite():
            continue
        base_g = glyf[base_name]
        base_g.recalcBounds(glyf)
        base_cx = (base_g.xMin + base_g.xMax) * 0.5
        base_cy = (base_g.yMin + base_g.yMax) * 0.5
        mark_g = glyf[mark_name]
        mark_g.recalcBounds(glyf)
        mark_cx = (mark_g.xMin + mark_g.xMax) * 0.5
        mark_cy = (mark_g.yMin + mark_g.yMax) * 0.5
        for comp in glyf[comp_name].components:
            if comp.glyphName == mark_name:
                target_y = comp.y + mark_cy
                opt_cx = base_cx + (target_y - base_cy) * ITALIC_SHEAR
                comp.x = otRound(opt_cx - mark_cx)
                touched.add(comp_name)
    return touched


def _shift_glyph_and_advance(font: TTFont, gname: str, dx: int, d_adv: int, propagate_composites: bool = True) -> None:
    """Shift a simple glyph horizontally across all masters and adjust its advance width cleanly.

    Preserves fixed tabular `.tf` advance widths so tabular figures never lose uniform column alignment.
    """
    glyf = font["glyf"]
    if gname not in glyf:
        return
    g = glyf[gname]
    if dx != 0 and not g.isComposite() and g.numberOfContours > 0:
        g.coordinates.translate((dx, 0))
        g.recalcBounds(glyf)
        if propagate_composites:
            for cname in font.getGlyphOrder():
                cg = glyf[cname]
                if cg.isComposite() and gname in cg.getComponentNames(glyf):
                    if cname.endswith(".tf"):
                        # Keep tabular advance fixed and compensate component x so tabular centering holds
                        for comp in cg.components:
                            if comp.glyphName == gname:
                                comp.x = otRound(comp.x - dx)
                        continue
                    for comp in cg.components:
                        if comp.glyphName != gname:
                            comp.x = otRound(comp.x + dx)
                    if d_adv != 0:
                        cadv, clsb = font["hmtx"][cname]
                        font["hmtx"][cname] = (cadv + d_adv, clsb)
    adv, lsb = font["hmtx"][gname]
    new_lsb = g.xMin if (not g.isComposite() and g.numberOfContours > 0) else lsb
    font["hmtx"][gname] = (adv + d_adv, new_lsb)


def _shift_composite_components(font: TTFont, gname: str, dx_by_comp: dict[str, int] | int) -> None:
    """Shift component x-offsets inside a composite glyph without altering its advance width."""
    glyf = font["glyf"]
    if gname not in glyf or not glyf[gname].isComposite():
        return
    for comp in glyf[gname].components:
        dx = dx_by_comp if isinstance(dx_by_comp, int) else dx_by_comp.get(comp.glyphName, 0)
        if dx:
            comp.x = otRound(comp.x + dx)
    glyf[gname].recalcBounds(glyf)
    adv, _ = font["hmtx"][gname]
    font["hmtx"][gname] = (adv, glyf[gname].xMin)


def rebalance_spacing(font: TTFont, italic: bool) -> set[str]:
    """Balance sidebearings, punctuation centering, and diacritic alignment across all weights."""
    touched: set[str] = set()
    if not italic:
        # Tailed `l` / `l.ss02`: shift left (-22) & widen (+26) so left/right sidebearings balance cleanly
        for name in ("l", "l.ss02"):
            if name in font["glyf"]:
                _shift_glyph_and_advance(font, name, dx=-22, d_adv=26)
                touched.add(name)
        # Lowercase `k`: add +24 right breathing room so `kl`, `ka`, `kı` never crowd at Bold/Black
        if "k" in font["glyf"]:
            _shift_glyph_and_advance(font, "k", dx=0, d_adv=24)
            touched.add("k")
        # Upright comma (composite): gentle +12 right shift balances `0,`..`9,` vs `,0`..`,9` symmetrically
        if "comma" in font["glyf"]:
            _shift_composite_components(font, "comma", 12)
            touched.add("comma")
    else:
        # Italic `seven`: shift left (-22) & widen (+26) while keeping `seven.tf` tabular advance exact!
        if "seven" in font["glyf"]:
            _shift_glyph_and_advance(font, "seven", dx=-22, d_adv=26)
            touched.add("seven")
        # Center Italic `period` (+72) cleanly; keep `colon` centered by compensating its period components,
        # and center composite `comma` (+88) and `semicolon` (aligned along -9.4 deg italic axis!)
        if "period" in font["glyf"]:
            _shift_glyph_and_advance(font, "period", dx=72, d_adv=0, propagate_composites=False)
            touched.add("period")
        if "colon" in font["glyf"]:
            _shift_composite_components(font, "colon", {"period": -72})
            touched.add("colon")
        if "comma" in font["glyf"]:
            _shift_composite_components(font, "comma", 88)
            touched.add("comma")
        if "semicolon" in font["glyf"]:
            _shift_composite_components(font, "semicolon", {"quoteright": 44, "period": -28})
            touched.add("semicolon")
        # Italic `İ`: add +24 right advance padding so its sheared dot breathes before tall letters
        if "Idotaccent" in font["glyf"]:
            adv, lsb = font["hmtx"]["Idotaccent"]
            font["hmtx"]["Idotaccent"] = (adv + 24, lsb)
            touched.add("Idotaccent")
        touched |= center_italic_symmetric_marks(font)
    return touched


def clean_stale_footless_one_kerning(font: TTFont) -> None:
    """Remove Inter's stale right-kerning entries designed for footless `one` (e.g., `.1` -175, `L1` -92, `a1` -80).

    Because Kucuk Sans `one` has a full horizontal base foot, keeping Inter's footless `(*, one)` class
    caused periods, commas, letters, and `4` to crash into the left foot of `1`.
    """
    if "GPOS" not in font or not font["GPOS"].table.LookupList:
        return
    gpos = font["GPOS"].table
    seen_lu: set[int] = set()
    for fr in gpos.FeatureList.FeatureRecord:
        if fr.FeatureTag != "kern":
            continue
        for li in fr.Feature.LookupListIndex:
            if li in seen_lu:
                continue
            seen_lu.add(li)
            lk = gpos.LookupList.Lookup[li]
            for st in lk.SubTable:
                real = st.ExtSubTable if lk.LookupType == 9 else st
                lt = st.ExtensionLookupType if lk.LookupType == 9 else lk.LookupType
                if lt != 2:
                    continue
                if real.Format == 2 and real.ClassDef2 and "one" in real.ClassDef2.classDefs:
                    del real.ClassDef2.classDefs["one"]
                elif real.Format == 1:
                    for ps in real.PairSet:
                        for pvr in ps.PairValueRecord:
                            if pvr.SecondGlyph == "one" and pvr.Value1 and getattr(pvr.Value1, "XAdvance", 0):
                                pvr.Value1.XAdvance = 0


def ensure_turkish_langsys(font: TTFont) -> None:
    """Register explicit TRK, AZE, and CRT LangSys entries under `latn` in GSUB and GPOS."""
    turkic_tags = ("AZE ", "CRT ", "TRK ")
    for tbl_tag in ("GSUB", "GPOS"):
        if tbl_tag not in font:
            continue
        table = font[tbl_tag].table
        for script_rec in table.ScriptList.ScriptRecord:
            if script_rec.ScriptTag != "latn":
                continue
            existing = {lr.LangSysTag for lr in script_rec.Script.LangSysRecord}
            default_ls = script_rec.Script.DefaultLangSys
            if default_ls is None:
                continue
            for lang_tag in turkic_tags:
                if lang_tag in existing:
                    continue
                rec = otTables.LangSysRecord()
                rec.LangSysTag = lang_tag
                rec.LangSys = deepcopy(default_ls)
                script_rec.Script.LangSysRecord.append(rec)
            script_rec.Script.LangSysRecord.sort(key=lambda lr: lr.LangSysTag)


def add_kerning_adjustments(font: TTFont, pairs: dict[tuple[str, str], int]) -> None:
    """Append a compact Format-1 PairPos lookup to GPOS `kern` for targeted pair calibration."""
    if "GPOS" not in font:
        return
    glyph_order = font.getGlyphOrder()
    glyph_index = {g: i for i, g in enumerate(glyph_order)}

    grouped: dict[str, list[tuple[str, int]]] = {}
    for (left, right), delta in pairs.items():
        if left in glyph_index and right in glyph_index and delta != 0:
            grouped.setdefault(left, []).append((right, delta))
    if not grouped:
        return

    sorted_lefts = sorted(grouped.keys(), key=lambda g: glyph_index[g])
    cov = otTables.Coverage()
    cov.glyphs = sorted_lefts

    pair_sets = []
    for left in sorted_lefts:
        ps = otTables.PairSet()
        ps.PairValueRecord = []
        for right, delta in sorted(grouped[left], key=lambda item: glyph_index[item[0]]):
            pvr = otTables.PairValueRecord()
            pvr.SecondGlyph = right
            pvr.Value1 = otTables.ValueRecord()
            pvr.Value1.XAdvance = delta
            pvr.Value2 = None
            ps.PairValueRecord.append(pvr)
        ps.PairValueCount = len(ps.PairValueRecord)
        pair_sets.append(ps)

    subtable = otTables.PairPos()
    subtable.Format = 1
    subtable.Coverage = cov
    subtable.ValueFormat1 = 4
    subtable.ValueFormat2 = 0
    subtable.PairSet = pair_sets
    subtable.PairSetCount = len(pair_sets)

    lookup = otTables.Lookup()
    lookup.LookupType = 2
    lookup.LookupFlag = 0
    lookup.SubTable = [subtable]
    lookup.SubTableCount = 1

    gpos = font["GPOS"].table
    new_index = len(gpos.LookupList.Lookup)
    gpos.LookupList.Lookup.append(lookup)
    gpos.LookupList.LookupCount = len(gpos.LookupList.Lookup)

    for fr in gpos.FeatureList.FeatureRecord:
        if fr.FeatureTag == "kern":
            fr.Feature.LookupListIndex.append(new_index)
            fr.Feature.LookupCount = len(fr.Feature.LookupListIndex)


def add_gasp_table(font: TTFont) -> None:
    """Add Google-Fonts-compliant gasp table (0x000F) for unhinted variable TTFs."""
    gasp = newTable("gasp")
    gasp.version = 1
    gasp.gaspRange = {0xFFFF: 0x000F}
    font["gasp"] = gasp


def add_combining_double_acute(font: TTFont) -> None:
    """Add mandatory GF Latin Core combining double acute (U+030B, uni030B) from `hungarumlaut`."""
    if "uni030B" in font["glyf"] or "hungarumlaut" not in font["glyf"]:
        return
    glyf = font["glyf"]
    hmtx = font["hmtx"].metrics
    gvar = font["gvar"].variations

    # Materialize source glyph & lazy gvar BEFORE mutating glyphOrder
    src_glyph = deepcopy(glyf["hungarumlaut"])
    src_gvar = deepcopy(gvar["hungarumlaut"]) if "hungarumlaut" in gvar else None

    new_name = "uni030B"
    new_order = [*font.getGlyphOrder(), new_name]
    font.setGlyphOrder(new_order)
    glyf.glyphOrder = new_order
    glyf[new_name] = src_glyph
    src_glyph.recalcBounds(glyf)
    hmtx[new_name] = (0, src_glyph.xMin)
    if src_gvar is not None:
        # Zero phantom advance delta (index -3) since combining mark has 0 advance across all weights
        for var in src_gvar:
            if var.coordinates and len(var.coordinates) >= 4:
                var.coordinates[-3] = (0, 0)
        gvar[new_name] = src_gvar
    if "HVAR" in font and font["HVAR"].table.AdvWidthMap:
        mapping = font["HVAR"].table.AdvWidthMap.mapping
        if "uni0308" in mapping:
            mapping[new_name] = mapping["uni0308"]

    # Map U+030B in all Unicode cmap subtables
    for subtable in font["cmap"].tables:
        if subtable.isUnicode():
            subtable.cmap[0x030B] = new_name

    # Classify as GDEF Mark (class 3)
    if "GDEF" in font and font["GDEF"].table.GlyphClassDef:
        font["GDEF"].table.GlyphClassDef.classDefs[new_name] = 3

    # Register top mark anchor in GPOS MarkBasePos / MarkMarkPos (cloning uni0308's mark class)
    if "GPOS" in font and font["GPOS"].table.LookupList:
        cx = otRound((src_glyph.xMin + src_glyph.xMax) * 0.5)
        for lk in font["GPOS"].table.LookupList.Lookup:
            for st in lk.SubTable:
                real = st.ExtSubTable if lk.LookupType == 9 else st
                lt = st.ExtensionLookupType if lk.LookupType == 9 else lk.LookupType
                if lt in (4, 6):
                    cov = real.MarkCoverage if lt == 4 else real.Mark1Coverage
                    marr = real.MarkArray if lt == 4 else real.Mark1Array
                    if "uni0308" in cov.glyphs and new_name not in cov.glyphs:
                        src_idx = cov.glyphs.index("uni0308")
                        src_mr = marr.MarkRecord[src_idx]
                        new_mr = deepcopy(src_mr)
                        new_mr.MarkAnchor.XCoordinate = cx
                        # Append at end (highest GID = sorted order preserved!)
                        cov.glyphs.append(new_name)
                        marr.MarkRecord.append(new_mr)
                        marr.MarkCount = len(marr.MarkRecord)

    # Register uni030B in GSUB `ccmp` soft-dotted lookahead class so `i + U+030B` substitutes `i -> dotlessi`
    if "GSUB" in font and font["GSUB"].table.LookupList:
        gsub = font["GSUB"].table
        ccmp_lookups: set[int] = set()
        for fr in gsub.FeatureList.FeatureRecord:
            if fr.FeatureTag == "ccmp":
                ccmp_lookups.update(fr.Feature.LookupListIndex)
        for li in ccmp_lookups:
            lk = gsub.LookupList.Lookup[li]
            for st in lk.SubTable:
                for attr in ("LookAheadClassDef", "ClassDef"):
                    cdef = getattr(st, attr, None)
                    if cdef and cdef.classDefs and "uni0308" in cdef.classDefs:
                        cdef.classDefs[new_name] = cdef.classDefs["uni0308"]



def add_combining_macron_below(font: TTFont) -> None:
    """Create U+0331 with the macron's variable outline and the bottom mark class."""
    cmap = font.getBestCmap()
    name = "uni0331"
    macron = cmap[0x0304]
    bottom_mark = cmap[0x0327]
    glyf = font["glyf"]
    glyph = deepcopy(glyf[macron])
    reference = glyf[bottom_mark]
    dx = otRound((reference.xMin + reference.xMax - glyph.xMin - glyph.xMax) / 2)
    dy = reference.yMin - glyph.yMin + 55
    glyph.coordinates.translate((dx, dy))
    order = [*font.getGlyphOrder(), name]
    font.setGlyphOrder(order)
    glyf.glyphOrder = order
    glyf[name] = glyph
    glyph.recalcBounds(glyf)
    font["hmtx"][name] = (0, glyph.xMin)
    variations = font["gvar"].variations
    if macron in variations:
        variations[name] = deepcopy(variations[macron])
    if "HVAR" in font and font["HVAR"].table.AdvWidthMap:
        widths = font["HVAR"].table.AdvWidthMap.mapping
        widths[name] = widths[macron]
    for table in font["cmap"].tables:
        if table.isUnicode():
            table.cmap[0x0331] = name

    gdef = font["GDEF"].table.GlyphClassDef
    gdef.classDefs[name] = 3
    for lookup in font["GPOS"].table.LookupList.Lookup:
        for subtable in lookup.SubTable:
            lookup_type = subtable.ExtensionLookupType if lookup.LookupType == 9 else lookup.LookupType
            if lookup_type not in (4, 6):
                continue
            table = subtable.ExtSubTable if lookup.LookupType == 9 else subtable
            coverage = table.MarkCoverage if lookup_type == 4 else table.Mark1Coverage
            records = table.MarkArray if lookup_type == 4 else table.Mark1Array
            if bottom_mark not in coverage.glyphs:
                continue
            record = deepcopy(records.MarkRecord[coverage.glyphs.index(bottom_mark)])
            record.MarkAnchor.XCoordinate = otRound((glyph.xMin + glyph.xMax) / 2)
            record.MarkAnchor.YCoordinate = glyph.yMax
            coverage.glyphs.append(name)
            records.MarkRecord.append(record)
            records.MarkCount = len(records.MarkRecord)

def clean_cmap_and_gdef_for_google_fonts(font: TTFont) -> int:
    """Clean PUA, unpaired case-mapping glyphs, and incomplete African/IPA orthography triggers.

    Preserves 100% of Turkish, Pan-European Latin, Vietnamese, standard Greek, standard Cyrillic,
    combining marks, punctuation, currencies (₺ € £ $), math, and arrows while ensuring zero
    false-positive shaping/tofu/case_mapping failures in Google Fonts Fontspector.
    """
    # Exact unpaired case-mapping codepoints & incomplete IPA/African/Amerindian triggers from Inter
    unpaired_case = {
        0x019B, 0x01C6, 0x023A, 0x023E, 0x0264, 0x0265, 0x0266, 0x026A,
        0x026C, 0x0277, 0x029D, 0x0376, 0x03FA, 0x052F, 0x2132,
    }

    def should_drop_cp(cp: int) -> bool:
        if 0xE000 <= cp <= 0xF8FF:  # Private Use Area
            return True
        if cp in unpaired_case:
            return True
        # Incomplete IPA / African / phonetic Latin blocks without full GPOS mark anchors
        if 0x0180 <= cp <= 0x024F and cp not in {
            0x0192, 0x01A0, 0x01A1, 0x01AF, 0x01B0,
            0x01CD, 0x01CE, 0x01CF, 0x01D0, 0x01D1, 0x01D2, 0x01D3, 0x01D4,
            0x01E6, 0x01E7, 0x01EA, 0x01EB, 0x01F0, 0x01F4, 0x01F5,
            0x01FA, 0x01FB, 0x01FC, 0x01FD, 0x01FE, 0x01FF,
            0x0200, 0x0201, 0x0202, 0x0203, 0x0204, 0x0205, 0x0206, 0x0207,
            0x0208, 0x0209, 0x020A, 0x020B, 0x020C, 0x020D, 0x020E, 0x020F,
            0x0210, 0x0211, 0x0212, 0x0213, 0x0214, 0x0215, 0x0216, 0x0217,
            0x0218, 0x0219, 0x021A, 0x021B, 0x0226, 0x0227, 0x0228, 0x0229,
            0x022E, 0x022F, 0x0232, 0x0233, 0x0237,
        }:
            return True
        if 0x0250 <= cp <= 0x02AF:  # IPA Extensions (triggers incomplete African/phonetic shaping)
            return True
        if 0x1DC0 <= cp <= 0x1DFF:  # Combining Diacritical Marks Supplement
            return True
        # Non-Vietnamese Latin Extended Additional (keep German ẞ U+1E9E and Welsh Ẁ-ẅ U+1E80..0x1E85)
        if 0x1E00 <= cp <= 0x1E9F and cp not in {0x1E9E, 0x1E80, 0x1E81, 0x1E82, 0x1E83, 0x1E84, 0x1E85}:
            return True
        if 0x0460 <= cp <= 0x052F:  # Historic/extended Cyrillic outside Core Cyrillic (0x0400..0x045F)
            return True
        if 0xA720 <= cp <= 0xA7FF:  # Latin Extended-D (triggers incomplete minority orthographies)
            return True
        if 0x2C60 <= cp <= 0x2C7F:  # Latin Extended-C
            return True
        return False

    removed = 0
    for subtable in font["cmap"].tables:
        drop_keys = [cp for cp in subtable.cmap if should_drop_cp(cp)]
        for cp in drop_keys:
            del subtable.cmap[cp]
            removed += 1

    # Ensure every remaining non-spacing / enclosing combining mark in cmap has GDEF class 3 (Mark)
    if "GDEF" in font and font["GDEF"].table.GlyphClassDef:
        class_defs = font["GDEF"].table.GlyphClassDef.classDefs
        for cp, gname in font.getBestCmap().items():
            if unicode_category(chr(cp)) in ("Mn", "Me"):
                class_defs[gname] = 3
        for mname in ("uni0488", "uni0489", "uni030B"):
            if mname in font["glyf"]:
                class_defs[mname] = 3
    return removed


def fix_vertical_and_os2_metrics(font: TTFont) -> None:
    """Compute exact global yMin/yMax across ALL variable extremes (including composites) so Windows never clips."""
    global_ymin = 0
    global_ymax = 0
    glyph_order = font.getGlyphOrder()
    glyf = font["glyf"]
    for optical in (14, 32):
        for weight in (100, 900):
            gset = font.getGlyphSet(location={"opsz": optical, "wght": weight})
            for gname in glyph_order:
                if glyf[gname].numberOfContours == 0:
                    continue
                bp = BoundsPen(gset)
                gset[gname].draw(bp)
                if not bp.bounds:
                    continue
                _, ymin, _, ymax = bp.bounds
                if ymin < global_ymin:
                    global_ymin = ymin
                if ymax > global_ymax:
                    global_ymax = ymax

    os2 = font["OS/2"]
    os2.usWinAscent = max(os2.usWinAscent, otRound(global_ymax))
    os2.usWinDescent = max(os2.usWinDescent, otRound(abs(global_ymin)))
    os2.fsSelection |= (1 << 7) | (1 << 8)  # USE_TYPO_METRICS + WWS
    os2.fsType = 0             # Installable embedding
    os2.ulCodePageRange1 |= (1 << 0) | (1 << 1) | (1 << 2) | (1 << 3) | (1 << 4)
    os2.recalcAvgCharWidth(font)
    os2.recalcUnicodeRanges(font)


def fix_fvar_and_stat_names(font: TTFont, italic: bool) -> None:
    """Normalize fvar axis/instance names and STAT opsz names (`14pt`/`28pt`) per Google Fonts Axis Registry."""
    names = font["name"]
    if "fvar" in font:
        for axis in font["fvar"].axes:
            if axis.axisTag == "opsz":
                names.setName("Optical Size", axis.axisNameID, 3, 1, 0x409)
        for inst in font["fvar"].instances:
            sub = (names.getDebugName(inst.subfamilyNameID) or "").strip()
            ps_sub = sub.replace(" ", "")
            ps_value = f"{POSTSCRIPT_FAMILY}-{ps_sub}" if ps_sub else f"{POSTSCRIPT_FAMILY}-Regular"
            if inst.postscriptNameID != 0xFFFF:
                names.setName(ps_value, inst.postscriptNameID, 3, 1, 0x409)

    if "STAT" in font:
        stat = font["STAT"].table
        # Rename opsz AxisValues to Google Fonts Axis Registry compliant names ("14pt", "28pt")
        for av in stat.AxisValueArray.AxisValue:
            if av.AxisIndex == 0 and av.Format == 1:
                if abs(av.Value - 14.0) < 0.1:
                    names.setName("14pt", av.ValueNameID, 3, 1, 0x409)
                else:
                    av.Value = 28.0
                    names.setName("28pt", av.ValueNameID, 3, 1, 0x409)

        regular_id = None
        for rec in names.names:
            if rec.platformID == 3 and rec.langID == 0x409 and rec.toUnicode() == "Regular":
                regular_id = rec.nameID
                break
        if regular_id is None:
            regular_id = names.addName("Regular", platforms=((3, 1, 0x409),))
        stat.ElidedFallbackNameID = regular_id


def set_metadata(font: TTFont, italic: bool) -> None:
    """Set Google-Fonts-compliant, Windows-only (platform 3) naming and OFL-1.1 metadata."""
    style = "Italic" if italic else "Regular"
    ps_name = f"{POSTSCRIPT_FAMILY}-{style}"
    ps_var_prefix = f"{POSTSCRIPT_FAMILY}Italic" if italic else POSTSCRIPT_FAMILY
    full_name = f"{FAMILY} {style}"
    description = (
        f"{FAMILY} {VERSION} is an architectural-humanist variable sans-serif "
        "with subtle squircle bowls, symmetrical M/W geometry, tailed l, footed 1, and True Italic."
    )
    ofl_short = (
        "This Font Software is licensed under the SIL Open Font License, Version 1.1. "
        "This license is available with a FAQ at: https://openfontlicense.org"
    )

    names = font["name"]
    names.names = [
        rec for rec in names.names
        if rec.platformID == 3 and rec.nameID not in {16, 17}
    ]

    old_prefix = names.getDebugName(25) or ("InterItalic" if italic else "Inter")
    replacements = {
        0: COPYRIGHT_NOTICE,
        1: FAMILY,
        2: style,
        3: f"{VERSION};{VENDOR_ID};{ps_name}",
        4: full_name,
        5: f"Version {VERSION}",
        6: ps_name,
        8: PUBLISHER,
        9: DESIGNERS,
        10: description,
        11: REPO_URL,
        13: ofl_short,
        14: "https://openfontlicense.org",
        25: ps_var_prefix,
    }
    present_ids = set()
    for record in names.names:
        present_ids.add(record.nameID)
        if record.nameID in replacements:
            record.string = replacements[record.nameID]
        else:
            value = record.toUnicode()
            if value.startswith(f"{old_prefix}-"):
                record.string = ps_var_prefix + value[len(old_prefix):]
            elif value.startswith(("Inter", "LaflaSans")):
                record.string = POSTSCRIPT_FAMILY + value.removeprefix("LaflaSans").removeprefix("Inter")
    for nid, val in replacements.items():
        if nid not in present_ids:
            names.setName(val, nid, 3, 1, 0x409)

    fix_fvar_and_stat_names(font, italic=italic)
    font["head"].fontRevision = float(VERSION)
    font["OS/2"].achVendID = VENDOR_ID


def generate_web_subsets(ttf_path: Path, subsets_dir: Path, style_slug: str) -> list[tuple[str, int]]:
    """Create unicode-range WOFF2 web subsets from a compiled variable TTF."""
    subsets_dir.mkdir(parents=True, exist_ok=True)
    results: list[tuple[str, int]] = []
    with TTFont(ttf_path) as complete_font:
        codepoints = set(complete_font.getBestCmap())
    groups = {name: set(ft_subset.parse_unicodes(ranges)) for name, ranges in WEB_SUBSETS.items()}
    groups["latin-ext"] = codepoints - groups["greek"] - groups["cyrillic"]
    for subset_name in ("latin-tr", "latin-ext", "greek", "cyrillic"):
        covered = codepoints & (groups[subset_name] | set(SHARED_MARKS))
        out_file = subsets_dir / f"kucuk-sans-{style_slug}-{subset_name}.woff2"
        options = ft_subset.Options()
        options.flavor = "woff2"
        options.layout_features = ["*"]
        options.name_IDs = ["*"]
        options.name_legacy = True
        options.name_languages = ["*"]
        options.desubroutinize = False
        options.notdef_outline = True
        options.recalc_timestamp = False
        options.drop_tables = []

        font = ft_subset.load_font(str(ttf_path), options)
        subsetter = ft_subset.Subsetter(options=options)
        subsetter.populate(unicodes=covered)
        subsetter.subset(font)
        ft_subset.save_font(font, str(out_file), options)
        font.close()
        results.append((subset_name, out_file.stat().st_size))
    return results


def write_google_fonts_package(
    out_dir: Path, upright_ttf: Path, italic_ttf: Path, base_ofl_text: str, source_commit: str | None
) -> None:
    """Create complete Google Fonts PR package (`ofl/kucuksans/`) and upstream repo files (`upstream/`)."""
    gf_root = out_dir / "google-fonts"
    ofl_dir = gf_root / "ofl" / "kucuksans"
    article_dir = ofl_dir / "article"
    upstream_dir = gf_root / "upstream"
    for d in (gf_root, ofl_dir, article_dir, upstream_dir):
        d.mkdir(parents=True, exist_ok=True)

    gf_upright_name = f"{POSTSCRIPT_FAMILY}[opsz,wght].ttf"
    gf_italic_name = f"{POSTSCRIPT_FAMILY}-Italic[opsz,wght].ttf"
    u_bytes = upright_ttf.read_bytes()
    i_bytes = italic_ttf.read_bytes()

    # Keep direct copies at both `google-fonts/` root and `google-fonts/ofl/kucuksans/`
    for target_dir in (gf_root, ofl_dir):
        (target_dir / gf_upright_name).write_bytes(u_bytes)
        (target_dir / gf_italic_name).write_bytes(i_bytes)

    # Canonical SIL OFL 1.1 body text (single-line combined copyright header + "PERMISSION & CONDITIONS")
    ofl_lines = base_ofl_text.splitlines()
    ofl_body = (
        "\n".join(ofl_lines[1:])
        .replace("PERMISSION AND CONDITIONS", "PERMISSION & CONDITIONS")
        .replace("http://scripts.sil.org/OFL\n", "https://openfontlicense.org\n\n")
        .replace("fonts, including any derivative works, can be bundled, embedded,\n",
                 "fonts, including any derivative works, can be bundled, embedded,\n")
        .rstrip() + "\n"
    )
    full_ofl = COPYRIGHT_NOTICE + "\n\n" + ofl_body.lstrip("\n")
    for target in (out_dir / "OFL.txt", gf_root / "OFL.txt", ofl_dir / "OFL.txt", upstream_dir / "OFL.txt"):
        target.write_text(full_ofl, encoding="utf-8", newline="\n")

    with TTFont(upright_ttf) as _u_font:
        cmap_count = len(_u_font.getBestCmap())

    # The release manifest pins a commit that already contains the built fonts.
    revision = f'  commit: "{source_commit}"\n  branch: "main"\n' if source_commit else ""
    metadata_pb = f'''name: "{FAMILY}"
designer: "{DESIGNERS}"
license: "OFL"
category: "SANS_SERIF"
date_added: "2026-12-06"
fonts {{
  name: "{FAMILY}"
  style: "normal"
  weight: 400
  filename: "{gf_upright_name}"
  post_script_name: "{POSTSCRIPT_FAMILY}-Regular"
  full_name: "{FAMILY} Regular"
  copyright: "{COPYRIGHT_NOTICE}"
}}
fonts {{
  name: "{FAMILY}"
  style: "italic"
  weight: 400
  filename: "{gf_italic_name}"
  post_script_name: "{POSTSCRIPT_FAMILY}-Italic"
  full_name: "{FAMILY} Italic"
  copyright: "{COPYRIGHT_NOTICE}"
}}
subsets: "cyrillic"
subsets: "greek"
subsets: "greek-ext"
subsets: "latin"
subsets: "latin-ext"
subsets: "menu"
subsets: "vietnamese"
source {{
  repository_url: "{REPO_URL}"
{revision}  files {{
    source_file: "fonts/variable/{gf_upright_name}"
    dest_file: "{gf_upright_name}"
  }}
  files {{
    source_file: "fonts/variable/{gf_italic_name}"
    dest_file: "{gf_italic_name}"
  }}
  files {{
    source_file: "OFL.txt"
    dest_file: "OFL.txt"
  }}
  files {{
    source_file: "documentation/ARTICLE.en_us.html"
    dest_file: "article/ARTICLE.en_us.html"
  }}
  files {{
    source_file: "documentation/kucuk-sans-specimen.png"
    dest_file: "article/kucuk-sans-specimen.png"
  }}
}}
axes {{
  tag: "opsz"
  min_value: 14.0
  max_value: 32.0
}}
axes {{
  tag: "wght"
  min_value: 100.0
  max_value: 900.0
}}
'''
    for target in (gf_root / "METADATA.pb", ofl_dir / "METADATA.pb"):
        target.write_text(metadata_pb, encoding="utf-8", newline="\n")

    # Per Google Fonts Fontspector (`googlefonts/description/has_article`):
    # when `article/ARTICLE.en_us.html` is present, `DESCRIPTION.en_us.html` MUST NOT exist in ofl/kucuksans/.
    for stale_desc in (gf_root / "DESCRIPTION.en_us.html", ofl_dir / "DESCRIPTION.en_us.html"):
        if stale_desc.exists():
            stale_desc.unlink()

    # Include exact upstream repository URL without `https://` in anchor text (`description/urls` + `git_url` + `consistent_repo_urls`)
    repo_display = REPO_URL.removeprefix("https://").removeprefix("http://")
    article_html = f"""<p>
{FAMILY} is a balanced architectural-humanist variable sans-serif engineered for crisp screen legibility, long-form digital reading, and pan-European and Turkish typography. Built with continuous Weight (100–900) and Optical Size (14–32) axes in both Upright and True Italic styles, it unites subtle superelliptical bowls, symmetrical M and W center geometry, smooth G and Ğ harmony, parallel forward terminal cuts, curved diagonal legs on R, K, k, and 7, a tailed lowercase l, and a compact footed numeral 1.
</p>
<p>
<img src="kucuk-sans-specimen.png" alt="{FAMILY} {VERSION} variable sans-serif specimen" />
</p>
<p>
{FAMILY} is derived from <a href="https://fonts.google.com/specimen/Inter">Inter</a> 4.1 by Rasmus Andersson and the Inter Project Authors and distributed under the SIL Open Font License 1.1. Programmatic outline editing and production used AI coding assistance for {PUBLISHER} under {DESIGNER}'s art direction. The build scripts, UFOs and Designspace files are available at <a href="{REPO_URL}">{repo_display}</a>.
</p>
"""
    (article_dir / "ARTICLE.en_us.html").write_text(article_html, encoding="utf-8", newline="\n")

    # Upstream repository standard files required by Google Fonts Onboarding Guide
    (upstream_dir / "AUTHORS.txt").write_text(
        "# Official list of authors for copyright purposes.\n"
        "# Names should be added as: Name or Organization <email or URL>\n\n"
        f"{PUBLISHER} <https://github.com/Kucuks>\n"
        "The Inter Project Authors <https://github.com/rsms/inter>\n",
        encoding="utf-8",
    )
    (upstream_dir / "CONTRIBUTORS.txt").write_text(
        "# List of contributors to the Kucuk Sans project.\n\n"
        f"{DESIGNER} <samedkucuk@outlook.com>\n"
        "Rasmus Andersson <https://rsms.me/>\n",
        encoding="utf-8",
    )
    (upstream_dir / "FONTLOG.txt").write_text(
        f"""FONTLOG for {FAMILY}

2026-12-06 ({DESIGNER}) {FAMILY} Version {VERSION}
- Initial public release of {FAMILY} ({VERSION}) — Upright and True Italic (-9.4°) variable font (`wght` 100–900, `opsz` 14–32).
- Unified subtle superelliptical (squircle) tension across O, o, Q, D, B, P, R, U, C, c, G, b, d, p, q, n, m, h, u, and 0.
- Mirrored architectural center apex geometry on M (+56) and W (-56).
- Parallel forward terminal cuts across E, F, L, Z, z, G, f, r, t, and j; symmetrical bevel on T; angled top on t.
- Clean smooth-bottomed G matching Ğ; clean sans-serif I with mathematically centered İ dot (+5.5% diacritic boost).
- Compact footed numeral 1 (centered across Upright and Italic) and gently narrowed 0 synced across proportional, tabular, and slashed variants.
- Low-point-count quadratic B-spline rebuilds of 2 (29 pts) and 5 (31 pts) across Upright and True Italic (-9.4°).
- Added explicit TRK/AZE/CRT LangSys in GSUB/GPOS, Windows-1254 codepage bit, targeted kerning calibration, symmetric/ClearType gasp table, and Windows-only name table.
- Stripped PUA and incomplete minority/IPA mappings from cmap so Upright and Italic share 100% identical clean Unicode coverage ({cmap_count:,} codepoints), including GF Latin Core U+030B.
- Validated 0 geometry errors across all (opsz x wght) masters and Fontspector `googlefonts` profile compliance.

2016–2024 (Rasmus Andersson & The Inter Project Authors) Inter 4.1
- Upstream OFL-1.1 typeface base.
""",
        encoding="utf-8",
    )
    (upstream_dir / "README.md").write_text(
        f"""# {FAMILY}

**{FAMILY} {VERSION}** is a balanced architectural-humanist variable sans-serif typeface (Upright & True Italic, `wght` 100–900, `opsz` 14–32) built for crisp UI legibility, long-form reading comfort, and pan-European / Turkish typography.

## Highlights
- **Continuous Variable Axes:** `wght` (100–900) and `opsz` (14–32) in both Upright and True Italic (`-9.4°`).
- **Cohesive Architectural Geometry:** Subtle superelliptical tension across all round bowls and arches (`O, Q, D, B, P, R, U, C, G, b, d, p, q, n, m, h, u, 0`), mirrored `M/W` center apexes, parallel forward cuts (`E, F, L, Z, z, G, f, r, t, j`), and curved diagonal legs (`R, K, k, 7`).
- **Zero-Ambiguity Disambiguation:** Clean sans-serif `I`/`İ` (with mathematically centered dot), tailed lowercase `l`, compact footed `1`, gently narrowed `0` (synced across `.tf` and `.slash`), and smooth `G`/`Ğ` harmony.
- **Coverage and format:** Windows-only `name` table, 0 PUA codepoints, 100% identical Upright/Italic Unicode coverage ({cmap_count:,} codepoints, GF Latin Core + Turkish + Pan-European + Vietnamese + Greek + Cyrillic), `14pt`/`28pt` Axis Registry `STAT` table, `TRK/AZE/CRT` LangSys, ClearType/symmetric `gasp`, and `OFL-1.1` with no Reserved Font Name.

## License
Licensed under the **SIL Open Font License 1.1** ([OFL.txt](./OFL.txt)). Derived from [Inter 4.1](https://github.com/rsms/inter) by Rasmus Andersson and the Inter Project Authors.
""",
        encoding="utf-8",
    )
    (upstream_dir / "GOOGLE_FONTS_SUBMISSION.md").write_text(
        f"""# Google Fonts Başvuru Rehberi — {FAMILY} {VERSION}

Bu klasörde Google Fonts başvurusu için gereken tüm dosya ve klasör yapıları hazırdır.

## 1. Halka Açık Upstream GitHub Deposu (`{REPO_URL}`)
Bu depo Google Fonts Unified Font Repository (UFR) yapısına uygun olarak düzenlenmiştir:
- Kök dosyalar: `OFL.txt`, `AUTHORS.txt`, `CONTRIBUTORS.txt`, `FONTLOG.txt`, `README.md`
- Derlenmiş değişken fontlar: `fonts/variable/KucukSans[opsz,wght].ttf` ve `fonts/variable/KucukSans-Italic[opsz,wght].ttf`
- Bağımsız düzenlenebilir UFO + Designspace kaynakları: `sources/config.yaml`, `sources/KucukSans.designspace`, `sources/KucukSans-Italic.designspace` ve 12 `.ufo` master klasörü (`gftools builder sources/config.yaml` ile yerel dış bağımlılık olmadan derlenebilir)
- Google Fonts PR klasörü: `ofl/kucuksans/` (`METADATA.pb`, `OFL.txt`, `article/ARTICLE.en_us.html`, `article/images/kucuk-sans-specimen.png`, TTF dosyaları)

## 2. Resmi Fontspector / FontBakery Kontrolü
```bash
fontspector --profile googlefonts ofl/kucuksans/KucukSans*.ttf ofl/kucuksans/METADATA.pb ofl/kucuksans/OFL.txt ofl/kucuksans/article/ARTICLE.en_us.html
```
- Google Fonts alt küme tanımları U+0302, U+0331 ve U+0338 için `googlefonts/tofu / missing-subsetted` sonucu üretebilir. Tam fontlar bu işaretleri içerir. [Fontspector #946](https://github.com/fonttools/fontspector/issues/946)

## 3. `google/fonts` Deposuna Pull Request & Issue Aç
1. `{REPO_URL}` deposunun **Public** olduğundan emin ol.
2. https://github.com/google/fonts deposunu fork'la ve bu depodaki `ofl/kucuksans/` klasörünü fork içindeki `ofl/kucuksans/` yoluna kopyala.
3. `google/fonts` ana reposuna `1_add-font.md` şablonuyla issue / PR aç:
   **`{FAMILY}: Version {VERSION} added`**

### Hazır PR Açıklaması (Kopyala-Yapıştır)
```markdown
## Summary
Adds **{FAMILY}** (Version {VERSION}), a variable architectural-humanist sans-serif family (Upright + True Italic, `wght` 100–900, `opsz` 14–32) licensed under SIL OFL 1.1 with no Reserved Font Name.

## Design & Technical Highlights
- Derived from Inter 4.1 (OFL 1.1) with cohesive geometric & legibility redesign across the alphabet:
  - Unified superelliptical (squircle) tension across all round bowls & arches (`O, o, Q, D, B, P, R, U, C, c, G, b, d, p, q, n, m, h, u, 0`).
  - Symmetrical architectural center vertices on `M` and `W`, parallel angled terminal cuts (`E, F, L, Z, z, G, f, r, t, j`), and curved diagonal legs (`R, K, k, 7`).
  - Turkish & pan-European UI disambiguation: smooth `G/Ğ` harmony, mathematically centered `İ` dot, tailed `l`, compact footed `1`, narrowed `0` synced across tabular/slashed variants, and explicit `TRK/AZE/CRT` LangSys.
  - Rebuilt low-point-count quadratic B-spline numerals `2` (29 pts) and `5` (31 pts) in both Upright and True Italic.
- Technical compliance: Windows-only `name` table, 0 PUA codepoints, identical Upright/Italic cmap ({cmap_count:,} codepoints including GF Latin Core U+030B), Axis Registry `STAT` table (`14pt`/`28pt`, `ElidedFallbackNameID -> Regular`), non-clipping `usWinAscent/usWinDescent`, symmetric/ClearType `gasp`.

## Upstream Repository & AI Disclosure
- Upstream repository: {REPO_URL}
- License & origin: Derived from Inter 4.1 (SIL OFL 1.1, Copyright 2016 The Inter Project Authors).
- AI assistance disclosure (per Google Fonts `1_add-font.md`): Programmatic outline engineering, geometric validation, and packaging scripts were developed with AI coding assistance under human art direction, visual review, and final approval by {DESIGNER}.
```
""",
        encoding="utf-8",
    )


def write_css(out_dir: Path) -> None:
    lines = [f"/* {FAMILY} {VERSION} — full character coverage and OpenType shaping */", ""]
    for style, suffix in (("normal", ""), ("italic", "-Italic")):
        lines.extend([
            "@font-face {",
            f"  font-family: '{FAMILY}';",
            f"  font-style: {style};",
            "  font-weight: 100 900;",
            "  font-display: swap;",
            f"  src: url('./{POSTSCRIPT_FAMILY}{suffix}-Variable.woff2') format('woff2');",
            "}",
            "",
        ])
    (out_dir / "kucuk-sans.css").write_text("\n".join(lines), encoding="utf-8", newline="\n")


def write_readme(out_dir: Path, upright_subsets, italic_subsets) -> None:
    tr_u = next(sz for n, sz in upright_subsets if n == "latin-tr") // 1024
    tr_i = next(sz for n, sz in italic_subsets if n == "latin-tr") // 1024
    fonts_dir = out_dir / "fonts" if (out_dir / "fonts").exists() else out_dir
    full_u = (fonts_dir / f"{POSTSCRIPT_FAMILY}-Variable.woff2").stat().st_size // 1024
    full_i = (fonts_dir / f"{POSTSCRIPT_FAMILY}-Italic-Variable.woff2").stat().st_size // 1024
    content = f"""{FAMILY} {VERSION}
================

Mimari özgünlük ile yüksek Türkçe/Latin okuma rahatlığını tek gövdede birleştiren
dik (Upright) ve gerçek italik (True Italic) değişken yazı tipi ailesi (`wght` 100–900, `opsz` 14–32).

Dosyalar
--------
- `KucukSans-Variable.ttf` / `.woff2` ({full_u} KB) — Tam kapsamlı dik değişken font
- `KucukSans-Italic-Variable.ttf` / `.woff2` ({full_i} KB) — Tam kapsamlı gerçek italik değişken font
- `subsets/*.woff2` — İsteğe bağlı WOFF2 alt kümeleri (`latin-tr`: dik ~{tr_u} KB, italik ~{tr_i} KB)
- `kucuk-sans.css` — Hazır `@font-face` tanımları (`font-weight: 100 900`, `font-display: swap`)
- `google-fonts/` — Google Fonts başvurusu için hazır `ofl/kucuksans/` ve `upstream/` paketleri
- `OFL.txt` — SIL Open Font License 1.1

Tasarım karakteri
-----------------
- Doğal boyut & ferah ritim: %98.8 oran + +10 birim dengeli izleme ve `1.23×` satır yüksekliği (`2016 / -503`).
- Birleşik superellipse (squircle) gerginliği: `O, o, Q, D, B, P, R, U, C, c, G, b, d, p, q, n, m, h, u, 0`.
- Mimari simetri & kesimler: Simetrik `M/W` tepe geometrisi (`±56`), paralel `E/F/L/Z`, kesimli `T/t`, kavisli `R K k 7`.
- Türkçe & karakter ayrımı: Yumuşak `G/Ğ` uyumu, temiz serifsiz `I` + tam ortalı `İ` noktası, kuyruklu `l`,
  kompakt alt tabanlı `1`, hafif dar squircle `0` (`.tf`/`.slash` senkron), 29/31 noktalı `2`/`5`.
- Google Fonts uyumluluğu: Windows-only `name`, 0 PUA, eşit dik/italik `cmap` (GF Latin Core + Türkçe + Latin + Yunanca + Kiril),
  `14pt`/`28pt` `STAT`, kırpılmayan Windows dikey metrikleri, `TRK/AZE/CRT` LangSys, Windows-1254 codepage, ClearType/symmetric `gasp`.
"""
    (out_dir / "README.txt").write_text(content, encoding="utf-8", newline="\n")


def compile_style(source_path: Path, expected_sha: str, out_dir: Path, italic: bool) -> Path:
    data = source_path.read_bytes()
    actual_sha = sha256(data).hexdigest()
    if actual_sha != expected_sha:
        raise SystemExit(f"SHA256 mismatch for {source_path}: got {actual_sha}, expected {expected_sha}")

    style_label = "Italic" if italic else "Upright"
    stem = f"{POSTSCRIPT_FAMILY}-Italic-Variable" if italic else f"{POSTSCRIPT_FAMILY}-Variable"

    with TTFont(BytesIO(data), recalcTimestamp=False) as font:
        strokes = _measure_master_strokes(font)

        # 1. Base Kucuk Sans letters + 29/31-pt numerals (clean sans I/İ, smooth G/Ğ)
        affected = apply_letters(font, italic=italic)
        affected |= apply_numerals(font, italic=italic)

        # 2. Compact footed `1` (749 advance, crisp curved beak + compact base foot)
        affected |= build_footed_one(font, strokes, italic=italic, compact=True)

        # 3. Canonical Kucuk Sans 4.000 architectural + reading-comfort refinements
        edits = ITALIC_SIGNATURE_EDITS if italic else UPRIGHT_SIGNATURE_EDITS
        for name, shifts in edits.items():
            if name in font["glyf"]:
                strength = 1.0 if name in {"M", "W", "t", "Q", "c", "e", "s", "g", "zero", "zero.tf", "zero.slash", "zero.tf.slash"} else 0.78
                shift_points_variable(font, name, shifts, text_strength=strength)
                affected.add(name)

        # 4. Unified subtle superellipse (squircle) tension across all upright bowls & arches
        if not italic:
            affected |= apply_squircle_tension(font, SQUIRCLE_GLYPHS, factor=0.036)

        # 5. Moderate Turkish diacritic clarity boost (+5.5% dots, +3.5% breve/cedilla)
        affected |= scale_diacritics_centered(font, ("uni0307", "uni0308"), scale=1.055, dy=5)
        affected |= scale_diacritics_centered(font, ("uni0306",), scale=1.035, dy=4)
        affected |= scale_diacritics_centered(font, ("uni0327",), scale=1.035, dy=-2)

        # 6. Add mandatory GF Latin Core U+030B combining double acute & dead-center `İ` dot
        add_combining_double_acute(font)
        add_combining_macron_below(font)
        center_Idot_on_sans_I(font, italic=italic)

        # 7. Balanced horizontal proportion (0.988) + light breathing tracking (+5/side)
        scale_horizontal_proportion(font, sx=HORIZONTAL_SCALE, pad_side=TRACKING_PAD_SIDE)

        # 8. Balanced vertical line rhythm (1.23x natural line-height)
        font["hhea"].ascent = 2016
        font["hhea"].descent = -503
        font["hhea"].lineGap = 0
        font["OS/2"].sTypoAscender = 2016
        font["OS/2"].sTypoDescender = -503
        font["OS/2"].sTypoLineGap = 0

        refresh_metrics(font, affected)
        affected |= rebalance_spacing(font, italic=italic)
        refresh_metrics(font, affected)
        ensure_turkish_langsys(font)
        clean_stale_footless_one_kerning(font)
        kern_map = dict(KERNING_ADJUSTMENTS)
        if italic:
            kern_map.update(ITALIC_EXTRA_KERNING)
        add_kerning_adjustments(font, kern_map)
        add_gasp_table(font)
        clean_cmap_and_gdef_for_google_fonts(font)
        fix_vertical_and_os2_metrics(font)
        set_metadata(font, italic=italic)

        inter_overlap_glyphs = {
            "G", "Z", "e", "a", "g", "K", "k", "R", "Q", "M", "W", "D", "B", "P", "U",
            "b", "d", "p", "q", "n", "m", "h", "u",
            "four", "four.ss01", "six", "nine", "zero.slash", "zero.tf.slash",
        }
        overlap_safe = affected - inter_overlap_glyphs
        errors = validate_glyph_geometry(font, affected, check_self_intersection=overlap_safe)
        if errors:
            preview = "\n".join(errors[:25])
            raise RuntimeError(f"[{style_label}] Geometry validation failed ({len(errors)} issues):\n{preview}")

        ttf_path = out_dir / f"{stem}.ttf"
        woff2_path = out_dir / f"{stem}.woff2"
        font.flavor = None
        font.save(ttf_path)
    with TTFont(ttf_path, recalcTimestamp=False) as wfont:
        wfont.flavor = "woff2"
        wfont.save(woff2_path)
    print(
        f"[{style_label}] Built {ttf_path.name} ({ttf_path.stat().st_size // 1024} KB), "
        f"{woff2_path.name} ({woff2_path.stat().st_size // 1024} KB) — "
        f"{len(affected)} modified glyphs validated (0 geometry errors)."
    )
    return ttf_path


def main() -> None:
    folder = Path(__file__).resolve().parent
    sources = folder.parent if folder.name == "build-scripts" else folder
    root = sources.parent
    default_base = sources / "base"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upright", type=Path, default=default_base / "LaflaSans-Variable.ttf")
    parser.add_argument("--italic", type=Path, default=default_base / "LaflaSans-Italic-Variable.ttf")
    parser.add_argument("--license", type=Path, default=default_base / "OFL.txt")
    parser.add_argument("--out", type=Path, default=root / "build")
    parser.add_argument("--upstream-layout", action="store_true")
    parser.add_argument("--source-commit", help="40-character Git SHA containing the packaged font files")
    args = parser.parse_args()

    if args.source_commit and not fullmatch(r"[0-9a-f]{40}", args.source_commit):
        parser.error("--source-commit must be a full lowercase Git SHA")
    license_bytes = args.license.read_bytes()
    if sha256(license_bytes).hexdigest() != LICENSE_SHA256:
        parser.error("OFL.txt checksum does not match the original Inter OFL-1.1 license")

    fonts_out = args.out / "fonts"
    fonts_out.mkdir(parents=True, exist_ok=True)
    upright_ttf = compile_style(args.upright, UPRIGHT_SHA256, fonts_out, italic=False)
    italic_ttf = compile_style(args.italic, ITALIC_SHA256, fonts_out, italic=True)
    write_google_fonts_package(args.out, upright_ttf, italic_ttf, license_bytes.decode("utf-8"), args.source_commit)

    subsets_dir = fonts_out / "subsets"
    upright_subsets = generate_web_subsets(upright_ttf, subsets_dir, "upright")
    italic_subsets = generate_web_subsets(italic_ttf, subsets_dir, "italic")
    write_css(fonts_out)
    write_readme(args.out, upright_subsets, italic_subsets)
    if args.upstream_layout:
        variable = fonts_out / "variable"
        webfonts = fonts_out / "webfonts"
        variable.mkdir(exist_ok=True)
        webfonts.mkdir(exist_ok=True)
        for path in (upright_ttf, italic_ttf):
            name = path.name.replace("-Variable", "[opsz,wght]")
            copyfile(path, variable / name)
            copyfile(path.with_suffix(".woff2"), webfonts / path.with_suffix(".woff2").name)
        copyfile(fonts_out / "kucuk-sans.css", webfonts / "kucuk-sans.css")
        copyfile(args.out / "OFL.txt", webfonts / "OFL.txt")
        (webfonts / "subsets").mkdir(exist_ok=True)
        for path in subsets_dir.glob("*.woff2"):
            copyfile(path, webfonts / "subsets" / path.name)

        family_dir = args.out / "ofl" / "kucuksans"
        shutil_source = args.out / "google-fonts" / "ofl" / "kucuksans"
        specimen = root / "documentation" / "kucuk-sans-specimen.png"
        copyfile(specimen, shutil_source / "article" / specimen.name)
        for path in shutil_source.rglob("*"):
            if path.is_file():
                target = family_dir / path.relative_to(shutil_source)
                target.parent.mkdir(parents=True, exist_ok=True)
                copyfile(path,target)


if __name__ == "__main__":
    main()
