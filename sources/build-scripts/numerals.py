"""Geometrically pure, low-point-count numerals (0-9) and OpenType numeral variants for Kucuk Sans."""

from __future__ import annotations

from array import array
from math import tan, radians

from fontTools.misc.roundTools import otRound
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates

from geometry import append_cubic_as_quads, redraw_with_controls, refit_outline

# Italic slant factor matching Inter / Lafla Sans Italic (-9.4 degrees)
ITALIC_SHEAR = tan(radians(9.4))

# ---------------------------------------------------------------------------
# Coordinate shifts on existing Inter / Lafla Sans 1.0 numeral outlines
# (verified 100% identical topology between Upright and Italic for these glyphs)
# ---------------------------------------------------------------------------

ZERO_SHIFTS = {
    2: (-13, 16), 3: (-13, -57), 4: (-13, 0), 5: (-13, 57), 6: (-13, -16),
    10: (13, -16), 11: (13, 57), 12: (13, 0), 13: (13, -57), 14: (13, 16),
    18: (11, 19), 19: (13, -40), 20: (13, 0), 21: (13, 40), 22: (11, -19),
    26: (-11, -19), 27: (-13, 40), 28: (-13, 0), 29: (-13, -40), 30: (-11, 19),
}

# Shorten flag slightly and curve smoothly into the stem (protected at heavy weights)
ONE_SHIFTS = {3: (0, 18), 4: (0, 18), 5: (48, 108), 6: (48, 90), 7: (10, 0)}
ONE_CURVES = {4: (0, -30), 6: (14, -30)}

NUMERAL_SHIFTS_SHARED = {
    "zero": ZERO_SHIFTS,
    "zero.slash": {index + 4: shift for index, shift in ZERO_SHIFTS.items()},
    "one": ONE_SHIFTS,
    "one.tf": {index + 4: shift for index, shift in ONE_SHIFTS.items()},
    "three": {17: (8, 0), 18: (33, 0), 19: (33, 0), 20: (8, 0)},
    "four": {8: (12, 0), 9: (12, 0)},
    "four.ss01": {6: (12, 0), 7: (12, 0)},
    "six": {
        11: (-4, 0), 12: (-8, 4), 13: (-14, 10), 14: (-18, 12),
        15: (-13, 12), 16: (-10, 9), 17: (-3, 2), 19: (8, -1),
        20: (10, 1), 21: (12, 0), 22: (10, 0), 23: (10, 0),
        29: (10, -2), 30: (13, -1), 31: (13, 0), 32: (13, 0),
        38: (13, 0), 39: (13, 0), 40: (13, -1),
    },
    # Subtle curved downstroke straightening toward the baseline
    "seven": {0: (136, 0), 3: (38, 0), 7: (136, 0)},
    "nine": {
        2: (9, -10), 3: (21, -36), 4: (22, -48), 5: (22, -48),
        6: (21, -36), 7: (10, -10), 10: (7, 0), 11: (11, 3), 12: (11, 0), 13: (11, 0),
        19: (-5, 0), 20: (-8, 0), 21: (-8, 0), 22: (-8, 0), 23: (-5, 0),
        46: (-5, 0), 47: (-8, 0), 48: (-8, 0), 49: (-8, 0),
    },
}

# Upright-only shifts (glyphs whose italic version has a different point count)
NUMERAL_SHIFTS_UPRIGHT_ONLY = {
    "zero.tf": ZERO_SHIFTS,
    "zero.tf.slash": {index + 4: shift for index, shift in ZERO_SHIFTS.items()},
    "eight": {
        8: (0, -2), 9: (0, 2), 10: (9, 0), 11: (15, 0), 12: (16, 0), 13: (16, 0), 14: (12, 0), 15: (6, 0),
        17: (-6, 0), 18: (-12, 0), 19: (-16, 0), 20: (-16, 0), 21: (-15, 0), 22: (-9, 0),
        23: (0, 2), 24: (0, -2),
        49: (-4, 0), 50: (-10, 0), 51: (-14, 0), 52: (-15, 0), 53: (-14, 0), 54: (-10, 0), 55: (-4, 0),
        57: (4, 0), 58: (10, 0), 59: (14, 0), 60: (15, 0), 61: (14, 0), 62: (10, 0), 63: (4, 0),
    },
}

# Matching subtle curved downstroke for superscript and denominator 7 (scaled to their 55%/48% height)
SEVEN_SMALL_SHIFTS = {
    "seven.sups": ({0: (76, 0), 3: (20, 0), 7: (76, 0)}, {0: (-112, 3), 6: (-112, 3)}),
    "seven.dnom": ({0: (64, 0), 3: (17, 0), 7: (64, 0)}, {0: (-96, 3), 6: (-96, 3)}),
}

NUMERAL_CONTROLS = {
    "one": ONE_CURVES,
    "one.tf": {index + 4: shift for index, shift in ONE_CURVES.items()},
    "seven": {0: (-192, 6), 6: (-192, 6)},
}


def _measure_master_strokes(font) -> dict[tuple[int, int], tuple[float, float]]:
    """Measure native vertical and horizontal numeral stroke widths from `zero` across masters."""
    strokes: dict[tuple[int, int], tuple[float, float]] = {}
    for optical in (14, 32):
        for weight in range(100, 901, 100):
            gs = font.getGlyphSet(location={"opsz": optical, "wght": weight})
            g0, _ = gs["zero"]._getGlyphAndOffset()
            c0 = g0.coordinates
            v_stroke = ((c0[28][0] - c0[4][0]) + (c0[12][0] - c0[20][0])) / 2.0
            h_stroke = ((c0[16][1] - c0[0][1]) + (c0[8][1] - c0[24][1])) / 2.0
            strokes[(optical, weight)] = (v_stroke, h_stroke)
    return strokes


def _shear_and_center(
    pts: list[tuple[float, float]],
    target_x_min: float,
    target_x_max: float,
    pivot_y: float = 745.0,
) -> list[tuple[float, float]]:
    """Shear an upright outline by Inter Italic's exact -9.4 deg slant and center in target bounds."""
    sheared = [(x + (y - pivot_y) * ITALIC_SHEAR, y) for x, y in pts]
    cur_min = min(x for x, _ in sheared)
    cur_max = max(x for x, _ in sheared)
    shift_x = ((target_x_min + target_x_max) - (cur_min + cur_max)) * 0.5
    return [(x + shift_x, y) for x, y in sheared]


# ---------------------------------------------------------------------------
# Clean 29-point TrueType Quadratic `two` (with heavy-weight optical thinning)
# ---------------------------------------------------------------------------

def build_two_outline(
    source: GlyphCoordinates,
    optical: int,
    weight: int,
    strokes: dict[tuple[int, int], tuple[float, float]],
    italic: bool = False,
) -> tuple[GlyphCoordinates, array, list[int]]:
    """Build a crisp, low-point-count quadratic `two` with native stroke contrast and join thinning."""
    body = list(source[:-4])
    src_xmin = min(p[0] for p in body)
    src_xmax = max(p[0] for p in body)
    cap_top = max(p[1] for p in body)  # ~1510 (overshoot)

    # For italic, compute in upright bounding box width, then shear and recenter cleanly.
    if italic:
        upright_pts = [(x - (y - 745.0) * ITALIC_SHEAR, y) for x, y in body]
        left_x = min(p[0] for p in upright_pts) + 6.0
        right_x = max(p[0] for p in upright_pts) - 6.0
    else:
        left_x = src_xmin + 4.0
        right_x = src_xmax - 2.0

    v_stroke, h_stroke = strokes[(optical, weight)]
    w_norm = (weight - 100.0) / 800.0  # 0.0 at Thin, 1.0 at Black

    # Optical horizontal-vs-vertical contrast + balanced diagonal thickness
    arch_v = v_stroke * (0.99 - 0.03 * w_norm)
    arch_h = h_stroke * (0.97 - 0.02 * w_norm)
    foot_h = h_stroke * (1.02 - 0.02 * w_norm)
    # Keep diagonal optically full at regular/light while thinning subtly only at Black (800-900)
    heavy = max(0.0, (weight - 400.0) / 500.0)
    diag_thick = v_stroke * (1.05 - 0.06 * heavy)

    width = right_x - left_x
    top_x = left_x + width * (0.505 + 0.012 * w_norm)
    right_y = cap_top * (0.710 + 0.008 * w_norm)

    # Left mouth of the upper arch (open, level with 3)
    mouth_x_out = left_x + width * (0.028 + 0.008 * w_norm)
    mouth_y_out = cap_top * (0.712 - 0.010 * w_norm)
    mouth_x_in = mouth_x_out + arch_v * 0.96
    mouth_y_in = mouth_y_out

    top_in_y = cap_top - arch_h
    right_in_x = right_x - arch_v
    right_in_y = right_y - 0.03 * arch_h

    # Foot geometry: crisp left corner with steady height across all weights
    foot_left_x = left_x
    foot_right_x = right_x + 4.0
    foot_left_y = foot_h * (0.94 - 0.06 * heavy)

    # Outer diagonal meets top of horizontal foot; uniform optical thickness along full sweep
    join_x = foot_left_x + diag_thick * (1.16 + 0.06 * heavy)
    join_x = min(join_x, foot_right_x - max(210.0, 0.62 * v_stroke))

    # Build clockwise outer contour using exact cubic-to-quadratic B-spline conversion
    pts: list[tuple[float, float]] = [(mouth_x_out, mouth_y_out)]
    flgs = array("B", [1])

    # 1. Outer left arch: mouth_out -> top_out (vertical start -> horizontal top)
    p0 = (mouth_x_out, mouth_y_out)
    p3 = (top_x, cap_top)
    p1 = (mouth_x_out, mouth_y_out + 0.58 * (cap_top - mouth_y_out))
    p2 = (top_x - 0.57 * (top_x - mouth_x_out), cap_top)
    append_cubic_as_quads(pts, flgs, p0, p1, p2, p3, splits=1)

    # 2. Outer right arch: top_out -> right_out (horizontal top -> vertical right)
    p0 = p3
    p3 = (right_x, right_y)
    p1 = (top_x + 0.57 * (right_x - top_x), cap_top)
    p2 = (right_x, right_y + 0.56 * (cap_top - right_y))
    append_cubic_as_quads(pts, flgs, p0, p1, p2, p3, splits=1)

    # 3. Outer descending S-curve: right_out -> foot join (splits=2 for silky uniform stroke)
    p0 = p3
    p3 = (join_x, foot_h)
    drop_y = right_y - foot_h
    p1 = (right_x, right_y - 0.38 * drop_y)
    p2 = (join_x + 0.24 * (right_x - join_x), foot_h + 0.34 * drop_y)
    append_cubic_as_quads(pts, flgs, p0, p1, p2, p3, splits=2)

    # 4. Flat horizontal foot + crisp baseline corners
    pts.extend([
        (foot_right_x, foot_h),
        (foot_right_x, 0.0),
        (foot_left_x, 0.0),
        (foot_left_x, foot_left_y),
    ])
    flgs.extend([1, 1, 1, 1])

    # 5. Inner ascending diagonal: foot_left_top -> right_in (splits=2, parallel optical thickness)
    p0 = (foot_left_x, foot_left_y)
    p3 = (right_in_x, right_in_y)
    rise_y = right_in_y - foot_left_y
    p1 = (foot_left_x + 0.16 * (right_in_x - foot_left_x), foot_left_y + 0.34 * rise_y)
    p2 = (right_in_x, right_in_y - 0.38 * rise_y)
    append_cubic_as_quads(pts, flgs, p0, p1, p2, p3, splits=2)

    # 6. Inner right arch: right_in -> top_in
    p0 = p3
    p3 = (top_x, top_in_y)
    p1 = (right_in_x, right_in_y + 0.55 * (top_in_y - right_in_y))
    p2 = (top_x + 0.55 * (right_in_x - top_x), top_in_y)
    append_cubic_as_quads(pts, flgs, p0, p1, p2, p3, splits=1)

    # 7. Inner left arch: top_in -> mouth_in
    p0 = p3
    p3 = (mouth_x_in, mouth_y_in)
    p1 = (top_x - 0.55 * (top_x - mouth_x_in), top_in_y)
    p2 = (mouth_x_in, mouth_y_in + 0.56 * (top_in_y - mouth_y_in))
    append_cubic_as_quads(pts, flgs, p0, p1, p2, p3, splits=1)

    if italic:
        pts = _shear_and_center(pts, src_xmin, src_xmax)

    coords = GlyphCoordinates((otRound(x), otRound(y)) for x, y in pts)
    return coords, flgs, [len(coords) - 1]


# ---------------------------------------------------------------------------
# Clean 34-point TrueType Quadratic `five` (with neck-join optical thinning)
# ---------------------------------------------------------------------------

def build_five_outline(
    source: GlyphCoordinates,
    optical: int,
    weight: int,
    strokes: dict[tuple[int, int], tuple[float, float]],
    italic: bool = False,
) -> tuple[GlyphCoordinates, array, list[int]]:
    """Build a crisp, low-point-count quadratic `five` with open bowl and heavy-weight neck thinning."""
    body = list(source[:-4])
    src_xmin = min(p[0] for p in body)
    src_xmax = max(p[0] for p in body)
    cap = max(p[1] for p in body)        # 1490
    bot_y = min(p[1] for p in body)      # -20 (overshoot)

    if italic:
        upright_pts = [(x - (y - 745.0) * ITALIC_SHEAR, y) for x, y in body]
        left_x = min(p[0] for p in upright_pts) + 6.0
        right_x = max(p[0] for p in upright_pts) - 6.0
    else:
        left_x = src_xmin + 8.0
        right_x = src_xmax - 12.0

    v_stroke, h_stroke = strokes[(optical, weight)]
    w_norm = (weight - 100.0) / 800.0
    heavy = max(0.0, (weight - 400.0) / 500.0)

    # Stroke proportions matching Inter / Kucuk Sans 3, 6, 8, 9
    bar_h = h_stroke * (1.00 - 0.03 * w_norm)
    stem_v = v_stroke * (0.94 - 0.04 * w_norm)
    bowl_v = v_stroke * (0.99 - 0.02 * w_norm)
    bowl_h_top = h_stroke * (0.94 - 0.06 * heavy)
    bowl_h_bot = h_stroke * (0.98 - 0.03 * heavy)

    width = right_x - left_x
    # Bowl vertical span (generous open bowl, clean headroom under top bar even at 900 Black)
    bowl_top_y = cap * (0.635 + 0.024 * w_norm)
    bowl_mid_y = (bowl_top_y + bot_y) * 0.5 - 6.0
    bowl_top_x = left_x + width * (0.515 + 0.010 * w_norm)
    bowl_bot_x = left_x + width * (0.485 + 0.010 * w_norm)

    # Inner bowl extrema
    in_right_x = right_x - bowl_v
    in_top_y = bowl_top_y - bowl_h_top
    in_bot_y = bot_y + bowl_h_bot
    in_mid_y = (in_top_y + in_bot_y) * 0.5 - 3.0

    # Top bar and gently tapered left vertical stem (clean ~3.5 deg slope)
    stem_top_x = left_x + width * (0.105 - 0.012 * w_norm)
    stem_bot_x = left_x + width * (0.055 - 0.008 * w_norm)
    stem_in_top_x = stem_top_x + stem_v * 0.96
    bar_bot_y = cap - bar_h
    bar_end_x = right_x - (44.0 + 0.14 * v_stroke)

    # Smooth neck join: stem flows cleanly into the bowl with zero horizontal ledge
    neck_out_y = bowl_top_y - bowl_h_top * (0.54 - 0.14 * heavy)
    neck_out_x = stem_in_top_x - 0.060 * (bar_bot_y - neck_out_y)
    # Inner neck point connects cleanly to the bottom of the left stem with a slight upward bevel
    neck_in_x = stem_bot_x + stem_v * (0.96 - 0.06 * heavy)
    neck_in_y = in_top_y - bowl_h_top * (0.52 - 0.10 * heavy)
    stem_foot_y = neck_in_y + 0.08 * h_stroke

    # Open lower-left tail terminal (clean level/slightly-angled cut matching 3 and 6)
    tail_out_x = left_x
    tail_out_y = bot_y + cap * (0.215 + 0.012 * w_norm)
    tail_in_x = tail_out_x + bowl_v * (0.95 - 0.03 * heavy)
    tail_in_y = tail_out_y + h_stroke * 0.03

    # Build clockwise outer contour
    pts: list[tuple[float, float]] = [
        (stem_top_x, cap),
        (bar_end_x, cap),
        (bar_end_x, bar_bot_y),
        (stem_in_top_x, bar_bot_y),
        (neck_out_x, neck_out_y),
    ]
    flgs = array("B", [1, 1, 1, 1, 1])

    # 1. Outer bowl shoulder: smooth natural arch out of the stem
    p0 = (neck_out_x, neck_out_y)
    p3 = (bowl_top_x, bowl_top_y)
    dx = bowl_top_x - neck_out_x
    dy = bowl_top_y - neck_out_y
    p1 = (neck_out_x + 0.34 * dx, neck_out_y + 0.62 * dy)
    p2 = (bowl_top_x - 0.46 * dx, bowl_top_y)
    append_cubic_as_quads(pts, flgs, p0, p1, p2, p3, splits=1)

    # 2. Outer upper-right bowl: bowl_top_out -> bowl_right_out
    p0 = p3
    p3 = (right_x, bowl_mid_y)
    p1 = (bowl_top_x + 0.58 * (right_x - bowl_top_x), bowl_top_y)
    p2 = (right_x, bowl_mid_y + 0.56 * (bowl_top_y - bowl_mid_y))
    append_cubic_as_quads(pts, flgs, p0, p1, p2, p3, splits=1)

    # 3. Outer lower-right bowl: bowl_right_out -> bowl_bot_out
    p0 = p3
    p3 = (bowl_bot_x, bot_y)
    p1 = (right_x, bowl_mid_y - 0.58 * (bowl_mid_y - bot_y))
    p2 = (bowl_bot_x + 0.56 * (right_x - bowl_bot_x), bot_y)
    append_cubic_as_quads(pts, flgs, p0, p1, p2, p3, splits=1)

    # 4. Outer lower-left tail: bowl_bot_out -> tail_out
    p0 = p3
    p3 = (tail_out_x, tail_out_y)
    dx = bowl_bot_x - tail_out_x
    dy = tail_out_y - bot_y
    p1 = (bowl_bot_x - 0.54 * dx, bot_y)
    p2 = (tail_out_x + 0.12 * dx, tail_out_y - 0.58 * dy)
    append_cubic_as_quads(pts, flgs, p0, p1, p2, p3, splits=1)

    # 5. Terminal cut: tail_out -> tail_in (clean, crisp)
    pts.append((tail_in_x, tail_in_y))
    flgs.append(1)

    # 6. Inner lower-left tail: tail_in -> bowl_bot_in
    p0 = (tail_in_x, tail_in_y)
    p3 = (bowl_bot_x, in_bot_y)
    dx = bowl_bot_x - tail_in_x
    dy = max(10.0, tail_in_y - in_bot_y)
    p1 = (tail_in_x + 0.16 * dx, in_bot_y + 0.36 * dy)
    p2 = (bowl_bot_x - 0.48 * dx, in_bot_y)
    append_cubic_as_quads(pts, flgs, p0, p1, p2, p3, splits=1)

    # 7. Inner lower-right bowl: bowl_bot_in -> bowl_right_in
    p0 = p3
    p3 = (in_right_x, in_mid_y)
    p1 = (bowl_bot_x + 0.54 * (in_right_x - bowl_bot_x), in_bot_y)
    p2 = (in_right_x, in_mid_y - 0.56 * (in_mid_y - in_bot_y))
    append_cubic_as_quads(pts, flgs, p0, p1, p2, p3, splits=1)

    # 8. Inner upper-right bowl: bowl_right_in -> bowl_top_in
    p0 = p3
    p3 = (bowl_top_x, in_top_y)
    p1 = (in_right_x, in_mid_y + 0.55 * (in_top_y - in_mid_y))
    p2 = (bowl_top_x + 0.54 * (in_right_x - bowl_top_x), in_top_y)
    append_cubic_as_quads(pts, flgs, p0, p1, p2, p3, splits=1)

    # 9. Inner bowl shoulder: gentle curve flowing right into the bottom of the stem
    p0 = p3
    p3 = (neck_in_x, neck_in_y)
    dx = bowl_top_x - neck_in_x
    dy = in_top_y - neck_in_y
    p1 = (bowl_top_x - 0.52 * dx, in_top_y)
    p2 = (neck_in_x + 0.28 * dx, neck_in_y + 0.62 * dy)
    append_cubic_as_quads(pts, flgs, p0, p1, p2, p3, splits=1)

    # 10. Stem bottom-left corner back to top-left (closed implicitly)
    pts.append((stem_bot_x, stem_foot_y))
    flgs.append(1)

    if italic:
        pts = _shear_and_center(pts, src_xmin, src_xmax)

    coords = GlyphCoordinates((otRound(x), otRound(y)) for x, y in pts)
    return coords, flgs, [len(coords) - 1]


def apply_numerals(font, italic: bool = False) -> set[str]:
    """Apply all numeral refinements and rebuilds to an Upright or Italic variable font."""
    strokes = _measure_master_strokes(font)
    affected: set[str] = set()

    # 1. Shared coordinate refinements + control insertions (0, 0.slash, 1, 1.tf, 3, 4, 4.ss01, 6, 7, 9)
    for name, moves in NUMERAL_SHIFTS_SHARED.items():
        if name not in font["glyf"]:
            continue
        redraw_with_controls(font, name, moves, NUMERAL_CONTROLS.get(name))
        affected.add(name)

    # 2. Upright-only index-specific refinements (zero.tf, zero.tf.slash, eight)
    if not italic:
        for name, moves in NUMERAL_SHIFTS_UPRIGHT_ONLY.items():
            if name not in font["glyf"]:
                continue
            redraw_with_controls(font, name, moves, None)
            affected.add(name)

    # 3. Harmonize superscript and denominator 7
    for name, (moves, ctrls) in SEVEN_SMALL_SHIFTS.items():
        if name in font["glyf"]:
            redraw_with_controls(font, name, moves, ctrls)
            affected.add(name)

    # 4. Rebuild `two` and `five` as clean, low-point-count quadratic splines
    refit_outline(
        font,
        "two",
        lambda src, opt, wgt: build_two_outline(src, opt, wgt, strokes, italic=italic),
    )
    refit_outline(
        font,
        "five",
        lambda src, opt, wgt: build_five_outline(src, opt, wgt, strokes, italic=italic),
    )
    affected.update({"two", "five"})

    return affected
