"""Structural typographic transformations shared by Kucuk Sans 2 and Kucuk Sans 3."""

from __future__ import annotations

from array import array
from copy import deepcopy
from functools import partial
from math import radians, tan

from fontTools.misc.roundTools import otRound
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates

from geometry import append_cubic_as_quads, expand_iup, refit_outline

ITALIC_SHEAR = tan(radians(9.4))


def _scale_gpos_x(font, sx: float, pad_side: int = 0) -> None:
    """Scale GPOS horizontal kerning and anchor X coordinates cleanly to match global horizontal scaling."""
    if "GPOS" not in font:
        return
    gpos = font["GPOS"].table
    if not gpos.LookupList:
        return

    def scale_valrec(vr):
        if vr is None:
            return
        if getattr(vr, "XAdvance", None):
            vr.XAdvance = otRound(vr.XAdvance * sx)
        if getattr(vr, "XPlacement", None):
            vr.XPlacement = otRound(vr.XPlacement * sx)

    def scale_anchor(anchor, add_pad: bool = False):
        if anchor is None:
            return
        anchor.XCoordinate = otRound(anchor.XCoordinate * sx) + (pad_side if add_pad else 0)

    seen = set()
    for lk in gpos.LookupList.Lookup:
        for st in lk.SubTable:
            real_st = st.ExtSubTable if lk.LookupType == 9 else st
            if id(real_st) in seen:
                continue
            seen.add(id(real_st))
            ltype = st.ExtensionLookupType if lk.LookupType == 9 else lk.LookupType
            if ltype == 1:  # SinglePos
                if real_st.Format == 1:
                    scale_valrec(real_st.Value)
                elif real_st.Format == 2:
                    for vr in real_st.Value:
                        scale_valrec(vr)
            elif ltype == 2:  # PairPos
                if real_st.Format == 1:
                    for ps in real_st.PairSet:
                        for pvr in ps.PairValueRecord:
                            scale_valrec(pvr.Value1)
                            scale_valrec(pvr.Value2)
                elif real_st.Format == 2:
                    for c1 in real_st.Class1Record:
                        for c2 in c1.Class2Record:
                            scale_valrec(c2.Value1)
                            scale_valrec(c2.Value2)
            elif ltype == 4:  # MarkBasePos
                for mr in real_st.MarkArray.MarkRecord:
                    scale_anchor(mr.MarkAnchor, add_pad=True)
                for br in real_st.BaseArray.BaseRecord:
                    for anc in br.BaseAnchor:
                        scale_anchor(anc, add_pad=True)
            elif ltype == 5:  # MarkLigPos
                for mr in real_st.MarkArray.MarkRecord:
                    scale_anchor(mr.MarkAnchor, add_pad=True)
                for la in real_st.LigatureArray.LigatureAttach:
                    for cr in la.ComponentRecord:
                        for anc in cr.LigatureAnchor:
                            scale_anchor(anc, add_pad=True)
            elif ltype == 6:  # MarkMarkPos
                for mr in real_st.Mark1Array.MarkRecord:
                    scale_anchor(mr.MarkAnchor, add_pad=True)
                for m2 in real_st.Mark2Array.Mark2Record:
                    for anc in m2.Mark2Anchor:
                        scale_anchor(anc, add_pad=True)


def scale_horizontal_proportion(font, sx: float, pad_side: int = 0) -> None:
    """Scale horizontal proportions across glyf, composites, gvar, hmtx, HVAR, and GPOS.

    Optionally adds symmetric sidebearing padding (`pad_side` per side) on all spacing glyphs.
    """
    glyf = font["glyf"]
    hmtx = font["hmtx"].metrics
    gvar = font["gvar"].variations

    # 1. Scale coordinates, composite offsets, and gvar deltas
    for gname in font.getGlyphOrder():
        glyph = glyf[gname]
        adv, lsb = hmtx[gname]
        is_spacing = adv > 0

        # Expand IUP on simple glyphs BEFORE scaling so inferred deltas scale faithfully
        if gname in gvar and glyph.numberOfContours > 0:
            expand_iup(font, gname)

        if glyph.numberOfContours > 0:
            glyph.coordinates = GlyphCoordinates(
                (otRound(x * sx) + pad_side, y) for x, y in glyph.coordinates
            )
        elif glyph.isComposite():
            for comp in glyph.components:
                # Component base glyphs already shifted by +pad_side; only scale relative offset.
                if hasattr(comp, "x") and comp.x is not None:
                    comp.x = otRound(comp.x * sx)

        if gname in gvar:
            for var in gvar[gname]:
                var.coordinates = [
                    (otRound(dx * sx), dy) if coord is not None else None
                    for coord in var.coordinates
                    for dx, dy in ([coord] if coord is not None else [(0, 0)])
                ]

        new_adv = otRound(adv * sx) + (2 * pad_side if is_spacing else 0)
        new_lsb = otRound(lsb * sx) + (pad_side if is_spacing else 0)
        hmtx[gname] = (new_adv, new_lsb)

    # 2. Recalculate all bounding boxes and exact hmtx LSBs
    for gname in font.getGlyphOrder():
        glyph = glyf[gname]
        if glyph.numberOfContours != 0:
            glyph.recalcBounds(glyf)
            adv, _ = hmtx[gname]
            hmtx[gname] = (adv, glyph.xMin)

    # 3. Scale HVAR advance-width deltas (recompute short/byte packing in case >127 or <-128)
    if "HVAR" in font and font["HVAR"].table.VarStore:
        for vd in font["HVAR"].table.VarStore.VarData:
            vd.Item = [[otRound(v * sx) for v in row] for row in vd.Item]
            vd.calculateNumShorts()

    # 4. Scale GPOS kerning and mark anchors
    _scale_gpos_x(font, sx, pad_side=pad_side)


def apply_squircle_tension(font, glyph_names: list[str] | tuple[str, ...], factor: float = 0.055) -> set[str]:
    """Apply unified superelliptical (squircle) curve tension to 3-off-curve 90-degree quadrants.

    Detects clean axis-aligned quadrants `(ON_a, off1, off2, off3, ON_b)` where tangents at ON_a and ON_b
    are orthogonal (horizontal/vertical) and gently pulls the 3 off-curve controls toward the quadrant
    corner by `factor`, giving all bowls and arches cohesive sculptural tension across every weight.
    """
    affected: set[str] = set()
    glyf = font["glyf"]

    def _squircle_glyph(source: GlyphCoordinates, optical: int, weight: int, flags, ends):
        pts = [list(p) for p in source[:-4]]
        # Slightly gentler factor at Black (900) so inner counters never pinch
        heavy = max(0.0, (weight - 400.0) / 500.0)
        f_eff = factor * (1.0 - 0.25 * heavy)
        start = 0
        for end in ends:
            n = end - start + 1
            if n < 6:
                start = end + 1
                continue
            for local in range(n):
                idx0 = start + local
                if not (flags[idx0] & 1):
                    continue
                idx1 = start + (local + 1) % n
                idx2 = start + (local + 2) % n
                idx3 = start + (local + 3) % n
                idx4 = start + (local + 4) % n
                if (
                    not (flags[idx1] & 1)
                    and not (flags[idx2] & 1)
                    and not (flags[idx3] & 1)
                    and (flags[idx4] & 1)
                ):
                    p0, p1, p2, p3, p4 = pts[idx0], pts[idx1], pts[idx2], pts[idx3], pts[idx4]
                    dx0, dy0 = abs(p1[0] - p0[0]), abs(p1[1] - p0[1])
                    dx4, dy4 = abs(p3[0] - p4[0]), abs(p3[1] - p4[1])
                    # Case A: p0 has horizontal tangent (dy0 small), p4 has vertical tangent (dx4 small)
                    if dy0 <= 4 and dx4 <= 4 and dx0 > 12 and dy4 > 12:
                        cx, cy = p4[0], p0[1]
                    # Case B: p0 has vertical tangent (dx0 small), p4 has horizontal tangent (dy4 small)
                    elif dx0 <= 4 and dy4 <= 4 and dy0 > 12 and dx4 > 12:
                        cx, cy = p0[0], p4[1]
                    else:
                        continue
                    # Move off-curve handles subtly toward quadrant corner (superellipse tension)
                    for idx, mult in ((idx1, 0.90), (idx2, 1.15), (idx3, 0.90)):
                        px, py = pts[idx]
                        pts[idx] = [
                            otRound(px + (cx - px) * f_eff * mult),
                            otRound(py + (cy - py) * f_eff * mult),
                        ]
            start = end + 1
        return GlyphCoordinates((p[0], p[1]) for p in pts), flags, ends

    for name in glyph_names:
        if name not in glyf or glyf[name].isComposite():
            continue
        g = glyf[name]
        refit_outline(font, name, partial(_squircle_glyph, flags=g.flags, ends=g.endPtsOfContours))
        affected.add(name)
    return affected


def promote_feature_alternates(font, feature_tag: str, plain_base_keep: str | None = None) -> set[str]:
    """Promote all SingleSubst pairs of a GSUB feature (e.g., cv08 `I.1`, cv10 `G.1`) to default."""
    gsub = font["GSUB"].table
    mapping: dict[str, str] = {}
    for fr in gsub.FeatureList.FeatureRecord:
        if fr.FeatureTag != feature_tag:
            continue
        for li in fr.Feature.LookupListIndex:
            lk = gsub.LookupList.Lookup[li]
            for st in lk.SubTable:
                if hasattr(st, "mapping"):
                    mapping.update(st.mapping)

    if not mapping:
        return set()

    glyf = font["glyf"]
    hmtx = font["hmtx"].metrics
    gvar = font["gvar"].variations
    hvar_map = font["HVAR"].table.AdvWidthMap.mapping if "HVAR" in font else {}

    # Swap base <-> alt so glyph count/order stays unchanged, and turning on cv08/cv10 toggles back!
    # Re-point non-Latin composites (e.g. Cyrillic/symbols) to `alt` (which now holds the plain form).
    if plain_base_keep and plain_base_keep in mapping:
        plain_holder = mapping[plain_base_keep]
        for gname in font.getGlyphOrder():
            if gname in mapping or gname in mapping.values():
                continue
            g = glyf[gname]
            if g.isComposite():
                for comp in g.components:
                    if comp.glyphName == plain_base_keep:
                        comp.glyphName = plain_holder

    # Build reverse map so swapped composites (e.g. Idotaccent <-> Idotaccent.1) also swap
    # their internal base component reference (I.1 -> I, I -> I.1) and stay 100% aligned!
    swap_ref = {}
    for base, alt in mapping.items():
        swap_ref[base] = alt
        swap_ref[alt] = base

    affected: set[str] = set()
    for base, alt in mapping.items():
        if base not in glyf or alt not in glyf:
            continue
        # Materialize lazy gvar entries BEFORE swapping glyf (point counts differ between base & alt!)
        gv_base = deepcopy(gvar[base]) if base in gvar else None
        gv_alt = deepcopy(gvar[alt]) if alt in gvar else None
        g_b = deepcopy(glyf[alt])
        g_a = deepcopy(glyf[base])
        for g_obj in (g_b, g_a):
            if g_obj.isComposite():
                for comp in g_obj.components:
                    if comp.glyphName in swap_ref:
                        comp.glyphName = swap_ref[comp.glyphName]
        glyf[base], glyf[alt] = g_b, g_a
        hmtx[base], hmtx[alt] = hmtx[alt], hmtx[base]
        if gv_base is not None and gv_alt is not None:
            gvar[base], gvar[alt] = gv_alt, gv_base
        if base in hvar_map and alt in hvar_map:
            hvar_map[base], hvar_map[alt] = hvar_map[alt], hvar_map[base]
        affected.add(base)
    return affected


def scale_diacritics_centered(
    font,
    glyph_names: list[str] | tuple[str, ...],
    scale: float = 1.11,
    dy: int = 10,
) -> set[str]:
    """Scale diacritic glyphs uniformly around their geometric centers across all masters."""
    affected: set[str] = set()
    glyf = font["glyf"]

    def _scale_mark(source: GlyphCoordinates, optical: int, weight: int, flags, ends):
        body = list(source[:-4])
        xs = [p[0] for p in body]
        ys = [p[1] for p in body]
        cx = (min(xs) + max(xs)) * 0.5
        cy = (min(ys) + max(ys)) * 0.5
        scaled = [
            (otRound(cx + (x - cx) * scale), otRound(cy + (y - cy) * scale + dy))
            for x, y in body
        ]
        return GlyphCoordinates(scaled), flags, ends

    for name in glyph_names:
        if name not in glyf or glyf[name].isComposite():
            continue
        g = glyf[name]
        refit_outline(font, name, partial(_scale_mark, flags=g.flags, ends=g.endPtsOfContours))
        affected.add(name)
    return affected


def build_footed_one(
    font,
    strokes: dict[tuple[int, int], tuple[float, float]],
    italic: bool = False,
    compact: bool = False,
) -> set[str]:
    """Rebuild `one` and `one.tf` with BOTH a curved upper beak and a crisp horizontal base foot.

    When `compact=True` (Kucuk Sans 4), uses a slightly trimmer, sleeker base foot and tighter advance.
    """
    affected: set[str] = set()
    foot_scale = 0.72 if compact else 1.0
    prop_target_adv = 748 if compact else 980

    def _make_one(source: GlyphCoordinates, optical: int, weight: int, is_tf: bool):
        body = list(source[:-4])
        src_xmin = min(p[0] for p in body)
        src_xmax = max(p[0] for p in body)
        cap = max(p[1] for p in body)  # 1490
        v_stroke, h_stroke = strokes[(optical, weight)]
        w_norm = (weight - 100.0) / 800.0
        heavy = max(0.0, (weight - 400.0) / 500.0)

        stem_w = v_stroke * (1.00 - 0.02 * w_norm)
        foot_h = h_stroke * (0.94 - 0.04 * heavy)
        beak_h = h_stroke * (0.94 - 0.04 * heavy)

        # Horizontal layout centered cleanly in advance width
        adv = source[-3][0] - source[-4][0] if len(source) >= 4 else (1328 if is_tf else prop_target_adv)
        if not is_tf:
            adv = prop_target_adv
        elif adv <= 0:
            adv = 1328
        center_x = adv * 0.5 + 10.0
        stem_l = center_x - stem_w * 0.5
        stem_r = center_x + stem_w * 0.5

        # Crisp balanced horizontal base foot (prevents any confusion with I or l)
        foot_ext_l = max(100.0 * foot_scale, 0.90 * foot_scale * v_stroke * (1.0 - 0.30 * heavy))
        foot_ext_r = max(94.0 * foot_scale, 0.84 * foot_scale * v_stroke * (1.0 - 0.30 * heavy))
        foot_l = max(72.0, stem_l - foot_ext_l)
        foot_r = min(adv - 72.0, stem_r + foot_ext_r)

        # Curved upper beak (friendly humanist entry)
        beak_l = max(foot_l - 8.0, stem_l - max(156.0, 1.06 * v_stroke * (1.0 - 0.32 * heavy)))
        beak_top_y = cap * (0.835 + 0.012 * w_norm)
        beak_bot_y = beak_top_y - beak_h
        join_in_y = cap - beak_h * 1.15

        # Clockwise outer contour (14 clean points!)
        pts: list[tuple[float, float]] = [
            (stem_r, cap),
            (stem_r, foot_h),
            (foot_r, foot_h),
            (foot_r, 0.0),
            (foot_l, 0.0),
            (foot_l, foot_h),
            (stem_l, foot_h),
            (stem_l, join_in_y),
        ]
        flgs = array("B", [1] * len(pts))

        # Underside curve of beak: (stem_l, join_in_y) -> (beak_l, beak_bot_y)
        p0 = (stem_l, join_in_y)
        p3 = (beak_l, beak_bot_y)
        dx = stem_l - beak_l
        dy = join_in_y - beak_bot_y
        p1 = (stem_l - 0.30 * dx, join_in_y - 0.52 * dy)
        p2 = (beak_l + 0.42 * dx, beak_bot_y + 0.05 * dy)
        append_cubic_as_quads(pts, flgs, p0, p1, p2, p3, splits=1)

        # Vertical left edge of beak tip
        pts.append((beak_l, beak_top_y))
        flgs.append(1)

        # Upper curve of beak: (beak_l, beak_top_y) -> (stem_l + 0.08*stem_w, cap)
        p0 = (beak_l, beak_top_y)
        p3 = (stem_l + 0.08 * stem_w, cap)
        dx = p3[0] - beak_l
        dy = cap - beak_top_y
        p1 = (beak_l + 0.48 * dx, beak_top_y + 0.14 * dy)
        p2 = (p3[0] - 0.24 * dx, cap - 0.36 * dy)
        append_cubic_as_quads(pts, flgs, p0, p1, p2, p3, splits=1)

        if italic:
            sheared = [(x + (y - 745.0) * ITALIC_SHEAR, y) for x, y in pts]
            smin, smax = min(x for x, _ in sheared), max(x for x, _ in sheared)
            # Center cleanly inside the actual target advance width (not Inter's old right-biased bbox!)
            target_cx = (adv * 0.5 + 14.0) if not is_tf else ((src_xmin + src_xmax) * 0.5)
            shift = target_cx - (smin + smax) * 0.5
            pts = [(x + shift, y) for x, y in sheared]

        coords = GlyphCoordinates((otRound(x), otRound(y)) for x, y in pts)
        return coords, flgs, [len(coords) - 1]

    # Set proportional `one` advance width cleanly so sidebearings match 0, 2, 5, 7
    for gname, is_tf in (("one", False), ("one.tf", True)):
        if gname not in font["glyf"]:
            continue
        if not is_tf:
            _, lsb = font["hmtx"][gname]
            font["hmtx"][gname] = (prop_target_adv, lsb)
        refit_outline(font, gname, partial(_make_one, is_tf=is_tf))
        affected.add(gname)
    return affected
