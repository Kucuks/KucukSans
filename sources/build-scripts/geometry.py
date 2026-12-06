"""Geometric primitives, variable-font refitting, and mathematical outline validation for Kucuk Sans."""

from __future__ import annotations

from array import array
from itertools import product
from math import cos, hypot, pi, sin

from fontTools.misc.fixedTools import floatToFixedToFloat
from fontTools.misc.roundTools import otRound
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates
from fontTools.ttLib.tables.TupleVariation import TupleVariation
from fontTools.varLib.models import VariationModel, supportScalar


def midpoint(a: tuple[float, float], b: tuple[float, float]) -> tuple[int, int]:
    return (otRound((a[0] + b[0]) / 2), otRound((a[1] + b[1]) / 2))


def lerp(a: tuple[float, float], b: tuple[float, float], t: float) -> tuple[float, float]:
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def split_cubic(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    t: float = 0.5,
) -> tuple[tuple[tuple[float, float], ...], tuple[tuple[float, float], ...]]:
    """De Casteljau split of a cubic Bezier at parameter t."""
    q0 = lerp(p0, p1, t)
    q1 = lerp(p1, p2, t)
    q2 = lerp(p2, p3, t)
    r0 = lerp(q0, q1, t)
    r1 = lerp(q1, q2, t)
    s = lerp(r0, r1, t)
    return (p0, q0, r0, s), (s, r1, q2, p3)


def append_cubic_as_quads(
    points: list[tuple[float, float]],
    flags: array,
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    splits: int = 1,
) -> None:
    """Convert a cubic Bezier into tangent- & midpoint-exact TrueType quadratic B-spline points.

    Assumes p0 is already the last on-curve point in `points`.
    Each cubic piece emits (off1, off2, ON_end) with exact endpoint tangents and exact t=0.5 midpoint.
    """
    pieces = [(p0, p1, p2, p3)]
    for _ in range(splits - 1):
        next_pieces = []
        for c in pieces:
            left, right = split_cubic(*c, 0.5)
            next_pieces.append(left)
            next_pieces.append(right)
        pieces = next_pieces

    for a, b, c, d in pieces:
        q1 = (0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1])
        q2 = (0.75 * c[0] + 0.25 * d[0], 0.75 * c[1] + 0.25 * d[1])
        points.extend((q1, q2, d))
        flags.extend((0, 0, 1))


def round_contour(points: GlyphCoordinates, start: int, controls: int) -> None:
    """Fit four tangent-aligned elliptical quadrants through the contour's 4 extrema."""
    step = controls + 1
    corners = [points[start + quadrant * step] for quadrant in range(4)]
    tangent_scale = 1 / cos(pi / (4 * controls))
    for quadrant, (a, b) in enumerate(zip(corners, corners[1:] + corners[:1], strict=True)):
        axis = quadrant % 2
        for index in range(controls):
            angle = (index + 0.5) * pi / (2 * controls)
            u = 1 if index == controls - 1 else sin(angle) * tangent_scale
            v = 0 if index == 0 else 1 - cos(angle) * tangent_scale
            fractions = (u, v) if axis == 0 else (v, u)
            points[start + quadrant * step + index + 1] = tuple(
                otRound(left + (right - left) * fraction)
                for left, right, fraction in zip(a, b, fractions, strict=True)
            )


def balance_oval(points: GlyphCoordinates, outer_start: int = 0, inner_start: int = 16) -> None:
    """Symmetrize and optically balance a 16+16 point upright oval (O, o, Q)."""
    left, right = points[outer_start + 4][0], points[outer_start + 12][0]
    bottom, top = points[outer_start + 0][1], points[outer_start + 8][1]
    center_x = otRound((left + right) / 2)
    center_y = otRound((bottom + top) / 2)
    inner_right, inner_left = points[inner_start + 4][0], points[inner_start + 12][0]
    inner_bottom, inner_top = points[inner_start + 0][1], points[inner_start + 8][1]
    horizontal_stroke = ((inner_bottom - bottom) + (top - inner_top)) / 2
    vertical_stroke = ((inner_left - left) + (right - inner_right)) / 2
    # Keep optically lighter horizontal strokes while opening very heavy counters.
    widen = max(0, otRound(0.30 * (vertical_stroke - 1.09 * horizontal_stroke)))
    inner_radius = otRound((inner_right - inner_left) / 2) + widen

    for offset, point in {
        outer_start + 0: (center_x, bottom),
        outer_start + 4: (left, center_y),
        outer_start + 8: (center_x, top),
        outer_start + 12: (right, center_y),
        inner_start + 0: (center_x, inner_bottom),
        inner_start + 4: (center_x + inner_radius, center_y),
        inner_start + 8: (center_x, inner_top),
        inner_start + 12: (center_x - inner_radius, center_y),
    }.items():
        points[offset] = point
    round_contour(points, outer_start, 3)
    round_contour(points, inner_start, 3)


def ease_terminal(
    points: GlyphCoordinates,
    tip: int,
    handle: int,
    neighbor: int,
    x_direction: int,
    y_direction: int,
) -> None:
    """Prevent an adjacent off-curve handle from folding back across a terminal cut."""
    x, y = points[tip]
    handle_x, handle_y = points[handle]
    neighbor_x, neighbor_y = points[neighbor]
    x_run = max(0, x_direction * (neighbor_x - x))
    y_run = max(0, y_direction * (neighbor_y - y))
    dx = min(x_run, max(0, x_direction * (handle_x - x)))
    dy = min(y_run, max(otRound(0.26 * y_run), y_direction * (handle_y - y)))
    points[handle] = (x + x_direction * dx, y + y_direction * dy)


def expand_iup(font, name: str):
    """Expand IUP deltas on a glyph's gvar variations in-place."""
    glyf = font["glyf"]
    coords, controls = glyf._getCoordinatesAndControls(name, font["hmtx"].metrics)
    variations = font["gvar"].variations[name]
    for variation in variations:
        variation.calcInferredDeltas(coords, controls.endPts)
        variation.coordinates = [(otRound(x), otRound(y)) for x, y in variation.coordinates]
    return coords, controls, variations


def shift_points_variable(font, name: str, shifts: dict[int, tuple[int, int]], text_strength: float = 0.72) -> None:
    """Shift selected points with optical-size scaling (text_strength at opsz=14, 1.0 at opsz=32)."""
    glyf = font["glyf"]
    glyph = glyf[name]
    _, _, variations = expand_iup(font, name)
    display_vars = [v for v in variations if set(v.axes) == {"opsz"}]
    display = display_vars[0] if display_vars else None

    for index, (dx, dy) in shifts.items():
        tx, ty = otRound(dx * text_strength), otRound(dy * text_strength)
        x, y = glyph.coordinates[index]
        glyph.coordinates[index] = (x + tx, y + ty)
        if display is not None:
            vx, vy = display.coordinates[index]
            display.coordinates[index] = (vx + dx - tx, vy + dy - ty)


def redraw_with_controls(
    font,
    name: str,
    moves: dict[int, tuple[int, int]],
    controls: dict[int, tuple[int, int]] | None = None,
    text_strength: float = 1.0,
) -> None:
    """Shift points and optionally insert off-curve quadratic control points between straight endpoints."""
    glyf = font["glyf"]
    glyph = glyf[name]
    _, _, variations = expand_iup(font, name)
    display_vars = [v for v in variations if set(v.axes) == {"opsz"}]
    display = display_vars[0] if display_vars else None

    points = list(glyph.coordinates)
    for index, (dx, dy) in moves.items():
        tx, ty = otRound(dx * text_strength), otRound(dy * text_strength)
        x, y = points[index]
        points[index] = (x + tx, y + ty)
        if display is not None and text_strength != 1.0:
            vx, vy = display.coordinates[index]
            display.coordinates[index] = (vx + dx - tx, vy + dy - ty)

    if not controls:
        glyph.coordinates = GlyphCoordinates(points)
        return

    outline: list[tuple[int, int]] = []
    flags = array("B")
    contour_ends: list[int] = []
    variation_points: list[list[tuple[int, int]]] = [[] for _ in variations]

    for index, point in enumerate(points):
        outline.append(point)
        flags.append(glyph.flags[index])
        for destination, variation in zip(variation_points, variations, strict=True):
            destination.append(variation.coordinates[index])
        if index in controls:
            assert index not in glyph.endPtsOfContours, f"{name}: cannot insert after contour end {index}"
            dx, dy = controls[index]
            tx, ty = otRound(dx * text_strength), otRound(dy * text_strength)
            mx, my = midpoint(point, points[index + 1])
            outline.append((mx + tx, my + ty))
            flags.append(0)
            for destination, variation in zip(variation_points, variations, strict=True):
                mvx, mvy = midpoint(variation.coordinates[index], variation.coordinates[index + 1])
                if variation is display and text_strength != 1.0:
                    mvx += dx - tx
                    mvy += dy - ty
                destination.append((mvx, mvy))
        if index in glyph.endPtsOfContours:
            contour_ends.append(len(outline) - 1)

    glyph.coordinates = GlyphCoordinates(outline)
    glyph.flags = flags
    glyph.endPtsOfContours = contour_ends
    for destination, variation in zip(variation_points, variations, strict=True):
        variation.coordinates = destination + variation.coordinates[-4:]


def refit_outline(font, name: str, make_outline, weights=(100, 200, 300, 400, 500, 600, 700, 800, 900)) -> None:
    """Refit a glyph across the (opsz, wght) grid and store minimal VariationModel deltas."""
    glyf = font["glyf"]
    glyph = glyf[name]
    original, controls = glyf._getCoordinatesAndControls(name, font["hmtx"].metrics)
    variations = font["gvar"].variations[name]
    for variation in variations:
        variation.calcInferredDeltas(original, controls.endPts)

    locations = []
    outlines = []
    final_flags = None
    final_ends = None
    for optical, weight in product((14, 32), weights):
        location = font.normalizeLocation({"opsz": optical, "wght": weight})
        source = GlyphCoordinates(original)
        for variation in variations:
            scalar = supportScalar(location, variation.axes)
            if scalar:
                source += GlyphCoordinates(variation.coordinates) * scalar
        outline, flags, ends = make_outline(source, optical, weight)
        outline.extend(source[-4:])
        locations.append({axis: floatToFixedToFloat(value, 14) for axis, value in location.items()})
        outlines.append(outline)
        final_flags = flags
        final_ends = ends

    model = VariationModel(locations, axisOrder=["opsz", "wght"])
    deltas = model.getDeltas(
        outlines,
        round=lambda pts: GlyphCoordinates((otRound(x), otRound(y)) for x, y in pts),
    )
    glyph.coordinates = GlyphCoordinates(deltas[0][:-4])
    glyph.flags = final_flags
    glyph.endPtsOfContours = final_ends
    glyph.numberOfContours = len(final_ends)
    font["gvar"].variations[name] = [
        TupleVariation(support, list(delta))
        for support, delta in zip(model.supports[1:], deltas[1:], strict=True)
    ]


# ---------------------------------------------------------------------------
# Mathematical Geometry Validator
# ---------------------------------------------------------------------------

def _expand_truetype_contour(pts: list[tuple[float, float]], flgs: list[int]) -> list[tuple]:
    """Expand a TrueType contour into explicit line ('L', p0, p1) and quad ('Q', p0, c, p1) segments."""
    n = len(pts)
    if n < 2:
        return []
    # Find first on-curve point; if none, start at midpoint of last and first
    on_indices = [i for i, f in enumerate(flgs) if f & 1]
    if not on_indices:
        start = ((pts[-1][0] + pts[0][0]) / 2, (pts[-1][1] + pts[0][1]) / 2)
        seq = [(pts[i], False) for i in range(n)]
    else:
        k = on_indices[0]
        start = pts[k]
        seq = [(pts[(k + i) % n], bool(flgs[(k + i) % n] & 1)) for i in range(1, n)]
        seq.append((start, True))

    segs = []
    cur = start
    i = 0
    while i < len(seq):
        p, is_on = seq[i]
        if is_on:
            segs.append(("L", cur, p))
            cur = p
            i += 1
        else:
            if i + 1 < len(seq):
                nxt, nxt_on = seq[i + 1]
                if nxt_on:
                    segs.append(("Q", cur, p, nxt))
                    cur = nxt
                    i += 2
                else:
                    mid = ((p[0] + nxt[0]) / 2, (p[1] + nxt[1]) / 2)
                    segs.append(("Q", cur, p, mid))
                    cur = mid
                    i += 1
            else:
                segs.append(("Q", cur, p, start))
                cur = start
                i += 1
    return segs


def _sample_contour(segs: list[tuple], steps: int = 8) -> list[tuple[float, float]]:
    poly: list[tuple[float, float]] = []
    for seg in segs:
        if seg[0] == "L":
            _, p0, p1 = seg
            if not poly or hypot(p0[0] - poly[-1][0], p0[1] - poly[-1][1]) > 1e-6:
                poly.append(p0)
            if hypot(p1[0] - p0[0], p1[1] - p0[1]) > 1e-6:
                poly.append(p1)
        else:
            _, p0, c, p1 = seg
            if not poly or hypot(p0[0] - poly[-1][0], p0[1] - poly[-1][1]) > 1e-6:
                poly.append(p0)
            for s in range(1, steps + 1):
                t = s / steps
                u = 1 - t
                x = u * u * p0[0] + 2 * u * t * c[0] + t * t * p1[0]
                y = u * u * p0[1] + 2 * u * t * c[1] + t * t * p1[1]
                if hypot(x - poly[-1][0], y - poly[-1][1]) > 1e-6:
                    poly.append((x, y))
    if len(poly) > 1 and hypot(poly[0][0] - poly[-1][0], poly[0][1] - poly[-1][1]) < 1e-6:
        poly.pop()
    return poly


def _signed_area(poly: list[tuple[float, float]]) -> float:
    area = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        area += x1 * y2 - x2 * y1
    return 0.5 * area


def _segments_intersect(a1, a2, b1, b2) -> bool:
    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    # Bounding-box reject
    if (
        max(a1[0], a2[0]) <= min(b1[0], b2[0]) + 1e-3
        or max(b1[0], b2[0]) <= min(a1[0], a2[0]) + 1e-3
        or max(a1[1], a2[1]) <= min(b1[1], b2[1]) + 1e-3
        or max(b1[1], b2[1]) <= min(a1[1], a2[1]) + 1e-3
    ):
        return False
    d1 = cross(a1, a2, b1)
    d2 = cross(a1, a2, b2)
    d3 = cross(b1, b2, a1)
    d4 = cross(b1, b2, a2)
    return (d1 * d2 < -1e-2) and (d3 * d4 < -1e-2)


def validate_glyph_geometry(
    font,
    glyph_names: list[str] | set[str],
    check_self_intersection: set[str] | None = None,
) -> list[str]:
    """Validate modified glyphs across (opsz, wght) grid for winding, spikes, degeneracy, and intersections.

    Returns a list of error strings (empty means geometrically clean).
    """
    errors: list[str] = []
    glyf = font["glyf"]
    intersect_targets = check_self_intersection if check_self_intersection is not None else set(glyph_names)

    for optical in (14, 24, 32):
        for weight in (100, 200, 300, 400, 500, 600, 700, 800, 900):
            gset = font.getGlyphSet(location={"opsz": optical, "wght": weight})
            for name in sorted(glyph_names):
                if name not in glyf or glyf[name].isComposite():
                    continue
                ttglyph = gset[name]
                g, _ = ttglyph._getGlyphAndOffset()
                if g.isComposite() or not g.endPtsOfContours:
                    continue
                coords = list(g.coordinates)
                flgs = list(g.flags)
                start = 0
                contour_areas = []
                for ci, end in enumerate(g.endPtsOfContours):
                    cpts = coords[start : end + 1]
                    cflgs = flgs[start : end + 1]
                    start = end + 1
                    segs = _expand_truetype_contour(cpts, cflgs)
                    poly = _sample_contour(segs, steps=6)
                    if len(poly) < 3:
                        errors.append(f"{name} ({optical}/{weight}) c{ci}: degenerate contour (<3 pts)")
                        continue
                    area = _signed_area(poly)
                    if abs(area) < 50:
                        errors.append(f"{name} ({optical}/{weight}) c{ci}: near-zero area {area:.1f}")
                    contour_areas.append(area)

                    # Check extreme control-point spikes
                    for seg in segs:
                        if seg[0] == "Q":
                            _, p0, ctrl, p1 = seg
                            chord = hypot(p1[0] - p0[0], p1[1] - p0[1])
                            d0 = hypot(ctrl[0] - p0[0], ctrl[1] - p0[1])
                            d1 = hypot(ctrl[0] - p1[0], ctrl[1] - p1[1])
                            if chord > 4 and (d0 + d1) > 2.6 * chord + 35:
                                errors.append(
                                    f"{name} ({optical}/{weight}) c{ci}: handle spike chord={chord:.1f} legs={d0+d1:.1f}"
                                )

                    # Check intra-contour self-intersection on newly drawn contours
                    if name in intersect_targets:
                        m = len(poly)
                        for a in range(m):
                            a1, a2 = poly[a], poly[(a + 1) % m]
                            for b in range(a + 2, m):
                                if a == 0 and b == m - 1:
                                    continue
                                b1, b2 = poly[b], poly[(b + 1) % m]
                                if _segments_intersect(a1, a2, b1, b2):
                                    errors.append(
                                        f"{name} ({optical}/{weight}) c{ci}: self-intersection near {a1} / {b1}"
                                    )
                                    break
                            else:
                                continue
                            break

                # Outer contour (largest |area|) must be clockwise (area < 0) in TrueType
                if contour_areas:
                    outer = max(contour_areas, key=abs)
                    if outer > 0:
                        errors.append(f"{name} ({optical}/{weight}): outer contour has CCW winding ({outer:.0f})")

    return errors
