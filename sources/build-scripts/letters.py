"""Cohesive, subtle letterform & punctuation refinements for Kucuk Sans (Upright & Italic)."""

from __future__ import annotations

from copy import deepcopy
from functools import partial

from fontTools.misc.roundTools import otRound
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates

from geometry import (
    balance_oval,
    ease_terminal,
    redraw_with_controls,
    refit_outline,
    round_contour,
    shift_points_variable,
)

# ---------------------------------------------------------------------------
# Pillar 1: Architectural forward terminal cuts (harmonizing E, F, Z, z, G, j with L, f, r, t)
# Values are maximum shifts at Display (opsz=32); scaled by text_strength at Text (opsz=14).
# ---------------------------------------------------------------------------

UPRIGHT_TERMINAL_SHIFTS = {
    # Match L's forward cut across open right-facing horizontal arms (restrained on multi-bar E/F)
    "E": {3: (-34, 0), 7: (-32, 0), 11: (-36, 0)},
    "F": {3: (-34, 0), 7: (-32, 0)},
    "Z": {23: (-44, 0)},
    "z": {11: (-34, 0)},
    # Parallel forward angle on left-facing bar tip of G and hook tip of j (uni0237)
    "G": {34: (26, 0)},
    "uni0237": {8: (20, 0)},
    # Gentle aperture breathing on s and g, echoing c and e
    "s": {3: (2, -9), 4: (4, -18), 5: (4, -16), 6: (2, -6), 25: (-2, 9), 26: (-4, 18), 27: (-4, 16), 28: (-2, 6)},
    "g": {3: (2, -10), 4: (8, -24), 5: (6, -20), 6: (2, -8)},
}

ITALIC_TERMINAL_SHIFTS = {
    "E": {3: (-32, 0), 7: (-30, 0), 11: (-34, 0)},
    "F": {3: (-32, 0), 7: (-30, 0)},
    "Z": {9: (-40, 0)},
    "z": {11: (-32, 0)},
    "G": {35: (24, 0)},
    "uni0237": {8: (18, 0)},
    # Uniform shift across clustered terminal points (4..7 and 29..32) prevents inversion at 900 Black
    "s": {
        3: (1, -8), 4: (2, -16), 5: (2, -16), 6: (2, -16), 7: (2, -16), 8: (2, -15),
        28: (-1, 8), 29: (-2, 16), 30: (-2, 16), 31: (-2, 16), 32: (-2, 16), 33: (-2, 15),
    },
    "g": {3: (2, -10), 4: (8, -24), 5: (6, -20), 6: (2, -8)},
    # Fix upstream Lafla Sans 1.0 micro-bowtie on Italic `l` tail at Thin/Display (32/100)
    "l": {11: (-4, -5), 12: (-10, -14), 13: (24, 2), 14: (12, 0)},
}

# ---------------------------------------------------------------------------
# Pillar 2: Subtle warm curved-leg DNA on R, K, k (echoing 7, 1, and tailed l)
# Equal off-curve control shifts on inner & outer leg edges preserve exact stroke thickness.
# ---------------------------------------------------------------------------

UPRIGHT_CURVED_LEGS = {
    # Contour 1 of R: 24(bot-in)->25(top-in), 26(top-out)->27(bot-out)
    "R": ({24: (-10, 0), 27: (-10, 0)}, {24: (34, 21), 26: (34, 21)}),
    # Contour 2 of K: 17(bot-in)->18(top-in), 19(top-out)->20(bot-out)
    "K": ({17: (-6, 0), 20: (-6, 0)}, {17: (20, 12), 19: (20, 12)}),
    # Contour 2 of k: 11(bot-in)->12(top-in), 13(top-out)->14(bot-out)
    "k": ({11: (-5, 0), 14: (-5, 0)}, {11: (16, 10), 13: (16, 10)}),
}

ITALIC_CURVED_LEGS = {
    # Contour 1 of Italic R: 23(bot-in)->24(top-in), 25(top-out)->26(bot-out)
    "R": ({23: (-10, 0), 26: (-10, 0)}, {23: (32, 19), 25: (32, 19)}),
    "K": ({17: (-6, 0), 20: (-6, 0)}, {17: (19, 11), 19: (19, 11)}),
    "k": ({11: (-5, 0), 14: (-5, 0)}, {11: (15, 9), 13: (15, 9)}),
}

# ---------------------------------------------------------------------------
# Pillar 3: Mathematically pure ovals, terminals, and circular dots (Upright)
# ---------------------------------------------------------------------------

UPRIGHT_REFINED_LETTERS = (
    "O", "o", "Q",
    "C", "c", "a", "e", "r",
    "uni0307", "uni0308", "period", "exclam", "question",
)


def _refine_upright_letter(name: str, source: GlyphCoordinates, optical: int, weight: int, flags, ends):
    points = GlyphCoordinates(source[:-4])
    if name in {"O", "o"}:
        balance_oval(points, outer_start=0, inner_start=16)
    elif name == "Q":
        # Q contour 0 is the 8-pt tail; contours 1 & 2 (indices 8..39) are the exact 16+16 oval of O
        balance_oval(points, outer_start=8, inner_start=24)
    elif name in {"C", "c"}:
        for tip, handle, neighbor, y_direction in (
            (13, 12, 11, 1), (14, 15, 16, 1),
            (32, 31, 30, -1), (33, 34, 35, -1),
        ):
            ease_terminal(points, tip, handle, neighbor, -1, y_direction)
    elif name == "a":
        for tip, handle, neighbor in ((22, 21, 20), (23, 24, 25)):
            ease_terminal(points, tip, handle, neighbor, 1, 1)
    elif name == "e":
        for tip, handle, neighbor in ((35, 34, 33), (36, 37, 38)):
            ease_terminal(points, tip, handle, neighbor, -1, -1)
    elif name == "r":
        tip_x, tip_y = points[11]
        shoulder_x, shoulder_y = points[14]
        stem_x, _ = points[18]
        shoulder_x = min(shoulder_x, tip_x - min(18, otRound(0.15 * (tip_x - stem_x))))
        shoulder_y = min(shoulder_y, tip_y)
        run = tip_x - shoulder_x
        points[12] = (tip_x - otRound(0.28 * run), tip_y)
        points[13] = (shoulder_x + otRound(0.40 * run), shoulder_y)
        points[14] = (shoulder_x, shoulder_y)
        points[15] = (points[15][0], shoulder_y)
    elif name in {"uni0307", "uni0308", "period"}:
        for start in range(0, len(points), 12):
            round_contour(points, start, 2)
    elif name == "exclam":
        # Contour 0 (0..3) is stem; contour 1 (4..15) is the 12-pt dot
        round_contour(points, 4, 2)
    elif name == "question":
        # Contour 0 (0..33) is hook; contour 1 (34..45) is the 12-pt dot
        round_contour(points, 34, 2)
    return points, flags, ends


def _sync_l_alternates(font) -> set[str]:
    """Ensure l.ss02 matches Kucuk Sans's default tailed `l` so cv05/ss02 stays consistent."""
    affected: set[str] = set()
    glyf = font["glyf"]
    hmtx = font["hmtx"].metrics
    gvar = font["gvar"].variations
    hvar_map = font["HVAR"].table.AdvWidthMap.mapping
    if "l" in glyf and "l.ss02" in glyf:
        glyf["l.ss02"] = deepcopy(glyf["l"])
        hmtx["l.ss02"] = hmtx["l"]
        gvar["l.ss02"] = deepcopy(gvar["l"])
        if "l" in hvar_map:
            hvar_map["l.ss02"] = hvar_map["l"]
        affected.add("l.ss02")
    return affected


def apply_letters(font, italic: bool = False) -> set[str]:
    """Apply all cohesive letter and punctuation refinements to an Upright or Italic variable font."""
    affected: set[str] = set()

    # 1. Unified forward terminal cuts + aperture breathing
    terminal_map = ITALIC_TERMINAL_SHIFTS if italic else UPRIGHT_TERMINAL_SHIFTS
    for name, shifts in terminal_map.items():
        if name not in font["glyf"]:
            continue
        strength = 0.85 if name in {"s", "g"} else 0.72
        shift_points_variable(font, name, shifts, text_strength=strength)
        affected.add(name)

    # 2. Subtle warm curved legs on R, K, k
    leg_map = ITALIC_CURVED_LEGS if italic else UPRIGHT_CURVED_LEGS
    for name, (moves, ctrls) in leg_map.items():
        if name not in font["glyf"]:
            continue
        redraw_with_controls(font, name, moves, ctrls, text_strength=0.82)
        affected.add(name)

    # 3. Mathematical oval/dot/terminal refinement on Upright
    if not italic:
        for name in UPRIGHT_REFINED_LETTERS:
            if name not in font["glyf"]:
                continue
            glyph = font["glyf"][name]
            refit_outline(
                font,
                name,
                partial(_refine_upright_letter, name, flags=glyph.flags, ends=glyph.endPtsOfContours),
            )
            affected.add(name)

    # 4. Keep l.ss02 consistent with default tailed l
    affected.update(_sync_l_alternates(font))

    return affected
