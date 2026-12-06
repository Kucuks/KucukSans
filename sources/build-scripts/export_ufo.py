"""Export standalone editable UFO 3 masters, Designspace v5 documents, and gftools config.yaml for Kucuk Sans."""

from __future__ import annotations

import argparse
import shutil
from collections import defaultdict
from pathlib import Path
from typing import Any

from fontTools.designspaceLib import (
    AxisDescriptor,
    AxisLabelDescriptor,
    DesignSpaceDocument,
    InstanceDescriptor,
    SourceDescriptor,
)
from fontTools.misc.roundTools import otRound
from fontTools.ttLib import TTFont
from fontTools.ufoLib import UFOWriter
from fontTools.varLib.instancer import instantiateVariableFont

FAMILY = "Kucuk Sans"
POSTSCRIPT_FAMILY = "KucukSans"
REPO_URL = "https://github.com/Kucuks/KucukSans"

# User-space -> design-space avar mapping from Kucuk Sans `avar` table
WGHT_MAP: list[tuple[float, float]] = [
    (100.0, 100.0),
    (400.0, 400.0),
    (500.0, 490.0),
    (600.0, 580.0),
    (700.0, 670.0),
    (800.0, 780.0),
    (900.0, 900.0),
]

PRIMARY_MASTERS: list[tuple[str, float, float, int]] = [
    ("Thin", 14.0, 100.0, 100),
    ("Regular", 14.0, 400.0, 400),
    ("Black", 14.0, 900.0, 900),
    ("DisplayThin", 32.0, 100.0, 100),
    ("DisplayRegular", 32.0, 400.0, 400),
    ("DisplayBlack", 32.0, 900.0, 900),
]

# Sparse intermediate weight locations (user_wght, design_wght, layer_name)
SPARSE_WEIGHTS: list[tuple[float, float, str]] = [
    (200.0, 200.0, "wght200"),
    (300.0, 300.0, "wght300"),
    (500.0, 490.0, "wght500"),
    (600.0, 580.0, "wght600"),
    (700.0, 670.0, "wght700"),
    (800.0, 780.0, "wght800"),
]

INSTANCES: list[tuple[str, float, int]] = [
    ("Thin", 100.0, 100),
    ("ExtraLight", 200.0, 200),
    ("Light", 300.0, 300),
    ("Regular", 400.0, 400),
    ("Medium", 500.0, 500),
    ("SemiBold", 600.0, 600),
    ("Bold", 700.0, 700),
    ("ExtraBold", 800.0, 800),
    ("Black", 900.0, 900),
]


def _extract_sparse_glyphs(font: TTFont) -> set[str]:
    """Return glyphs that carry intermediate non-corner gvar variation tuples."""
    sparse: set[str] = set()
    corner_peaks = {-1.0, 0.0, 1.0}
    for gname, vars_list in font["gvar"].variations.items():
        for tv in vars_list:
            for _, (_, peak, _) in tv.axes.items():
                if round(peak, 4) not in corner_peaks:
                    sparse.add(gname)
                    break
            if gname in sparse:
                break
    return sparse


def _extract_kerning_and_groups(inst: TTFont) -> tuple[dict[str, list[str]], dict[tuple[str, str], int]]:
    """Extract UFO groups and kerning pairs from an instantiated font's GPOS `kern` lookups."""
    groups: dict[str, list[str]] = {}
    kerning: dict[tuple[str, str], int] = {}
    if "GPOS" not in inst or not inst["GPOS"].table.LookupList:
        return groups, kerning

    gpos = inst["GPOS"].table
    kern_lookups: list[int] = []
    seen_lu: set[int] = set()
    for fr in gpos.FeatureList.FeatureRecord:
        if fr.FeatureTag == "kern":
            for idx in fr.Feature.LookupListIndex:
                if idx not in seen_lu:
                    seen_lu.add(idx)
                    kern_lookups.append(idx)

    # Collect Format 1 subtables and Format 2 subtables separately so we can assign
    # UFO `public.kern1.*` / `public.kern2.*` groups to the LARGEST Format 2 subtables first
    # (preventing explosion of flattened glyph-glyph pairs while staying 100% UFO-3-valid).
    pair_deltas: dict[tuple[str, str], int] = defaultdict(int)
    f2_subtables: list[Any] = []

    for idx in kern_lookups:
        lk = gpos.LookupList.Lookup[idx]
        for st in lk.SubTable:
            real = st.ExtSubTable if lk.LookupType == 9 else st
            lt = st.ExtensionLookupType if lk.LookupType == 9 else lk.LookupType
            if lt != 2:
                continue
            if real.Format == 1:
                for left, pset in zip(real.Coverage.glyphs, real.PairSet):
                    for pvr in pset.PairValueRecord:
                        val = getattr(pvr.Value1, "XAdvance", 0) if pvr.Value1 else 0
                        if val:
                            pair_deltas[(left, pvr.SecondGlyph)] += int(val)
            elif real.Format == 2:
                f2_subtables.append(real)

    # Largest Format 2 subtables get UFO kerning groups first
    f2_subtables.sort(key=lambda r: len(r.ClassDef1.classDefs) * len(r.ClassDef2.classDefs), reverse=True)

    used_kern1: set[str] = set()
    used_kern2: set[str] = set()
    for f2_counter, real in enumerate(f2_subtables, start=1):
        c1_map: dict[int, list[str]] = defaultdict(list)
        c2_map: dict[int, list[str]] = defaultdict(list)
        cov_set = set(real.Coverage.glyphs)
        for g, cid in real.ClassDef1.classDefs.items():
            if g in cov_set:
                c1_map[cid].append(g)
        for g, cid in real.ClassDef2.classDefs.items():
            c2_map[cid].append(g)

        c1_free: dict[int, str] = {}
        c1_overlap: dict[int, list[str]] = {}
        for cid, members in sorted(c1_map.items()):
            free = sorted(g for g in members if g not in used_kern1)
            ov = sorted(g for g in members if g in used_kern1)
            if free:
                gname = f"public.kern1.l{f2_counter}_c{cid}"
                groups[gname] = free
                used_kern1.update(free)
                c1_free[cid] = gname
            if ov:
                c1_overlap[cid] = ov

        c2_free: dict[int, str] = {}
        c2_overlap: dict[int, list[str]] = {}
        for cid, members in sorted(c2_map.items()):
            free = sorted(g for g in members if g not in used_kern2)
            ov = sorted(g for g in members if g in used_kern2)
            if free:
                gname = f"public.kern2.l{f2_counter}_c{cid}"
                groups[gname] = free
                used_kern2.update(free)
                c2_free[cid] = gname
            if ov:
                c2_overlap[cid] = ov

        for i, c1rec in enumerate(real.Class1Record):
            left_keys: list[str] = []
            if i in c1_free:
                left_keys.append(c1_free[i])
            if i in c1_overlap:
                left_keys.extend(c1_overlap[i])
            if not left_keys:
                continue
            for j, c2rec in enumerate(c1rec.Class2Record):
                val = getattr(c2rec.Value1, "XAdvance", 0) if c2rec.Value1 else 0
                if not val:
                    continue
                right_keys: list[str] = []
                if j in c2_free:
                    right_keys.append(c2_free[j])
                if j in c2_overlap:
                    right_keys.extend(c2_overlap[j])
                for lk_name in left_keys:
                    for rk_name in right_keys:
                        pair_deltas[(lk_name, rk_name)] += int(val)

    for pair, val in pair_deltas.items():
        if val != 0:
            kerning[pair] = val
    return groups, kerning


def _extract_anchors(inst: TTFont) -> dict[str, list[dict[str, Any]]]:
    """Extract base and mark anchors from GPOS MarkBasePos (lookup type 4) tables."""
    anchors: dict[str, list[dict[str, Any]]] = defaultdict(list)
    seen: dict[str, set[str]] = defaultdict(set)
    if "GPOS" not in inst or not inst["GPOS"].table.LookupList:
        return anchors

    gpos = inst["GPOS"].table
    class_idx = 0
    for lk in gpos.LookupList.Lookup:
        for st in lk.SubTable:
            real = st.ExtSubTable if lk.LookupType == 9 else st
            lt = st.ExtensionLookupType if lk.LookupType == 9 else lk.LookupType
            if lt != 4:
                continue
            class_idx += 1
            for gname, mrec in zip(real.MarkCoverage.glyphs, real.MarkArray.MarkRecord):
                if mrec.MarkAnchor is None:
                    continue
                aname = f"_anchor_{class_idx}_{mrec.Class}"
                if aname not in seen[gname]:
                    seen[gname].add(aname)
                    anchors[gname].append({
                        "x": otRound(mrec.MarkAnchor.XCoordinate),
                        "y": otRound(mrec.MarkAnchor.YCoordinate),
                        "name": aname,
                    })
            for gname, brec in zip(real.BaseCoverage.glyphs, real.BaseArray.BaseRecord):
                for cid, anch in enumerate(brec.BaseAnchor):
                    if anch is None:
                        continue
                    aname = f"anchor_{class_idx}_{cid}"
                    if aname not in seen[gname]:
                        seen[gname].add(aname)
                        anchors[gname].append({
                            "x": otRound(anch.XCoordinate),
                            "y": otRound(anch.YCoordinate),
                            "name": aname,
                        })
    return anchors


def _build_features_fea(inst: TTFont) -> str:
    """Generate clean OpenType feature source (`features.fea`) capturing LangSys, GDEF, and key GSUB rules."""
    lines: list[str] = [
        "# Kucuk Sans 1.000 — OpenType Layout Features",
        "languagesystem DFLT dflt;",
        "languagesystem latn dflt;",
        "languagesystem latn TRK;",
        "languagesystem latn AZE;",
        "languagesystem latn CRT;",
        "languagesystem grek dflt;",
        "languagesystem cyrl dflt;",
        "",
    ]

    # Emit GDEF GlyphClassDef
    if "GDEF" in inst and inst["GDEF"].table.GlyphClassDef:
        cdefs = inst["GDEF"].table.GlyphClassDef.classDefs
        cls_groups: dict[int, list[str]] = {1: [], 2: [], 3: [], 4: []}
        for g in inst.getGlyphOrder():
            cid = cdefs.get(g)
            if cid in cls_groups:
                cls_groups[cid].append(g)
        lines.append("table GDEF {")
        lines.append("  GlyphClassDef")
        for cid in (1, 2, 3, 4):
            sep = ";" if cid == 4 else ","
            members = " ".join(cls_groups[cid])
            lines.append(f"    [{members}]{sep}")
        lines.append("} GDEF;")
        lines.append("")

    # Emit single-substitution GSUB features cleanly (zero, tnum, pnum, case, ss01-ss08, cv01-cv14, sups, subs, numr, dnom)
    if "GSUB" in inst and inst["GSUB"].table.FeatureList:
        gsub = inst["GSUB"].table
        emitted_tags: set[str] = set()
        for fr in gsub.FeatureList.FeatureRecord:
            tag = fr.FeatureTag
            if tag in emitted_tags or tag in {"aalt", "calt", "ccmp", "locl", "frac", "ordn", "salt", "dlig"}:
                continue
            rules: list[str] = []
            seen_lhs: set[str] = set()
            for li in fr.Feature.LookupListIndex:
                lk = gsub.LookupList.Lookup[li]
                if lk.LookupType != 1:
                    continue
                for st in lk.SubTable:
                    for src, dst in sorted(st.mapping.items()):
                        if src not in seen_lhs:
                            seen_lhs.add(src)
                            rules.append(f"  sub {src} by {dst};")
            if rules:
                emitted_tags.add(tag)
                lines.append(f"feature {tag} {{")
                lines.extend(rules)
                lines.append(f"}} {tag};")
                lines.append("")

    return "\n".join(lines)


class _GlyphInfoAdapter:
    """Minimal UFO 3 glyph info object consumed by UFOWriter's GlyphSet.writeGlyph."""

    def __init__(self, width: int, unicodes: list[int], anchors: list[dict[str, Any]]) -> None:
        self.width = width
        self.unicodes = unicodes
        self.anchors = anchors


def _write_ufo_master(
    inst: TTFont,
    ufo_path: Path,
    style_name: str,
    weight_class: int,
    italic: bool,
    sparse_layers: list[tuple[str, TTFont, set[str]]] | None = None,
) -> None:
    """Write a complete, schema-validated UFO 3 directory from an instantiated TTFont."""
    if ufo_path.exists():
        shutil.rmtree(ufo_path)

    os2 = inst["OS/2"]
    hhea = inst["hhea"]
    head = inst["head"]
    post = inst["post"]
    names = inst["name"]

    glyph_order = inst.getGlyphOrder()
    cmap_rev: dict[str, list[int]] = defaultdict(list)
    for cp, gname in sorted(inst.getBestCmap().items()):
        cmap_rev[gname].append(cp)

    anchors_map = _extract_anchors(inst)
    groups, kerning = _extract_kerning_and_groups(inst)
    features_text = _build_features_fea(inst)

    fontinfo: dict[str, Any] = {
        "familyName": FAMILY,
        "styleName": style_name,
        "styleMapFamilyName": FAMILY,
        "styleMapStyleName": "italic" if italic else "regular",
        "versionMajor": 1,
        "versionMinor": 0,
        "copyright": names.getDebugName(0) or f"Copyright 2026 The {FAMILY} Project Authors ({REPO_URL})",
        "unitsPerEm": int(head.unitsPerEm),
        "descender": int(os2.sTypoDescender),
        "xHeight": int(getattr(os2, "sxHeight", 1118)),
        "capHeight": int(getattr(os2, "sCapHeight", 1490)),
        "ascender": int(os2.sTypoAscender),
        "italicAngle": float(post.italicAngle),
        "openTypeHeadCreated": "2026/12/06 00:00:00",
        "openTypeHheaAscender": int(hhea.ascent),
        "openTypeHheaDescender": int(hhea.descent),
        "openTypeHheaLineGap": int(hhea.lineGap),
        "openTypeNameDesigner": names.getDebugName(9) or "Samed Kucuk, Rasmus Andersson",
        "openTypeNameManufacturer": FAMILY,
        "openTypeNameManufacturerURL": REPO_URL,
        "openTypeNameLicense": names.getDebugName(13) or "SIL Open Font License 1.1",
        "openTypeNameLicenseURL": "https://openfontlicense.org",
        "openTypeNameVersion": "Version 1.000",
        "openTypeNameDescription": names.getDebugName(10) or f"{FAMILY} variable sans-serif.",
        "openTypeOS2WidthClass": int(os2.usWidthClass),
        "openTypeOS2WeightClass": int(weight_class),
        "openTypeOS2Selection": [7, 8],
        "openTypeOS2VendorID": "KUCK",
        "openTypeOS2Type": [],
        "openTypeOS2TypoAscender": int(os2.sTypoAscender),
        "openTypeOS2TypoDescender": int(os2.sTypoDescender),
        "openTypeOS2TypoLineGap": int(os2.sTypoLineGap),
        "openTypeOS2WinAscent": int(os2.usWinAscent),
        "openTypeOS2WinDescent": int(os2.usWinDescent),
        "openTypeGaspRangeRecords": [
            {"rangeMaxPPEM": 65535, "rangeGaspBehavior": [0, 1, 2, 3]}
        ],
        "postscriptUnderlinePosition": int(post.underlinePosition),
        "postscriptUnderlineThickness": int(post.underlineThickness),
    }

    with UFOWriter(str(ufo_path), formatVersion=3, validate=True) as writer:
        writer.writeInfo(_InfoObj(fontinfo))
        writer.writeGroups(groups)
        writer.writeKerning(kerning)
        writer.writeFeatures(features_text)
        writer.writeLib({
            "public.glyphOrder": glyph_order,
            "com.github.googlei18n.ufo2ft.useProductionNames": False,
        })

        # Default layer (all glyphs)
        glyph_set = writer.getGlyphSet(layerName=None, defaultLayer=True, validateWrite=True)
        tt_gset = inst.getGlyphSet()
        hmtx = inst["hmtx"].metrics
        for gname in glyph_order:
            adv, _ = hmtx[gname]
            gobj = _GlyphInfoAdapter(
                width=int(adv),
                unicodes=cmap_rev.get(gname, []),
                anchors=anchors_map.get(gname, []),
            )
            tt_glyph = tt_gset[gname]
            glyph_set.writeGlyph(gname, glyphObject=gobj, drawPointsFunc=tt_glyph.drawPoints)
        glyph_set.writeContents()

        # Optional sparse intermediate layers (only glyphs with intermediate gvar deltas)
        layer_names = [("public.default", "glyphs")]
        if sparse_layers:
            for layer_name, layer_inst, sparse_glyphs in sparse_layers:
                l_dir = f"glyphs.{layer_name}"
                l_gset = writer.getGlyphSet(layerName=layer_name, defaultLayer=False, validateWrite=True)
                l_tt_gset = layer_inst.getGlyphSet()
                l_hmtx = layer_inst["hmtx"].metrics
                for gname in glyph_order:
                    if gname not in sparse_glyphs:
                        continue
                    adv, _ = l_hmtx[gname]
                    gobj = _GlyphInfoAdapter(width=int(adv), unicodes=[], anchors=[])
                    l_gset.writeGlyph(gname, glyphObject=gobj, drawPointsFunc=l_tt_gset[gname].drawPoints)
                l_gset.writeContents()
                layer_names.append((layer_name, l_dir))
        writer.writeLayerContents()


class _InfoObj:
    """Attribute wrapper for UFOWriter.writeInfo."""

    def __init__(self, data: dict[str, Any]) -> None:
        for k, v in data.items():
            setattr(self, k, v)


def export_style(ttf_path: Path, out_sources: Path, italic: bool) -> Path:
    """Export all UFO 3 masters, sparse intermediate layers, and Designspace v5 for Upright or Italic."""
    style_prefix = "Italic" if italic else ""
    ds_name = f"{POSTSCRIPT_FAMILY}-Italic.designspace" if italic else f"{POSTSCRIPT_FAMILY}.designspace"

    with TTFont(ttf_path) as vf:
        sparse_glyphs = _extract_sparse_glyphs(vf)
        print(f"[{'Italic' if italic else 'Upright'}] Sparse intermediate glyphs: {len(sparse_glyphs)}")

        doc = DesignSpaceDocument()
        opsz_axis = AxisDescriptor(
            tag="opsz",
            name="Optical Size",
            minimum=14.0,
            default=14.0,
            maximum=32.0,
            axisLabels=[
                AxisLabelDescriptor(name="14pt", userValue=14.0, elidable=True),
                AxisLabelDescriptor(name="28pt", userValue=28.0),
            ],
        )
        wght_axis = AxisDescriptor(
            tag="wght",
            name="Weight",
            minimum=100.0,
            default=400.0,
            maximum=900.0,
            map=list(WGHT_MAP),
            axisLabels=[
                AxisLabelDescriptor(name="Thin", userValue=100.0),
                AxisLabelDescriptor(name="ExtraLight", userValue=200.0),
                AxisLabelDescriptor(name="Light", userValue=300.0),
                AxisLabelDescriptor(name="Regular", userValue=400.0, linkedUserValue=700.0, elidable=True),
                AxisLabelDescriptor(name="Medium", userValue=500.0),
                AxisLabelDescriptor(name="SemiBold", userValue=600.0),
                AxisLabelDescriptor(name="Bold", userValue=700.0),
                AxisLabelDescriptor(name="ExtraBold", userValue=800.0),
                AxisLabelDescriptor(name="Black", userValue=900.0),
            ],
        )
        doc.addAxis(opsz_axis)
        doc.addAxis(wght_axis)

        for label, opsz, wght, wclass in PRIMARY_MASTERS:
            ufo_filename = f"{POSTSCRIPT_FAMILY}-{style_prefix}{label}.ufo"
            ufo_path = out_sources / ufo_filename
            inst = instantiateVariableFont(vf, {"opsz": opsz, "wght": wght}, inplace=False)

            sparse_layers: list[tuple[str, TTFont, set[str]]] | None = None
            if wght == 400.0:
                sparse_layers = []
                for s_user_w, _, layer_name in SPARSE_WEIGHTS:
                    s_inst = instantiateVariableFont(vf, {"opsz": opsz, "wght": s_user_w}, inplace=False)
                    sparse_layers.append((layer_name, s_inst, sparse_glyphs))

            display_style = f"{label} Italic" if italic and label != "Regular" else ("Italic" if italic else label)
            _write_ufo_master(
                inst=inst,
                ufo_path=ufo_path,
                style_name=display_style,
                weight_class=wclass,
                italic=italic,
                sparse_layers=sparse_layers,
            )

            is_default = (opsz == 14.0 and wght == 400.0)
            src = SourceDescriptor(
                filename=ufo_filename,
                name=f"{POSTSCRIPT_FAMILY} {style_prefix}{label}",
                familyName=FAMILY,
                styleName=display_style,
                location={"Optical Size": opsz, "Weight": wght},
                copyLib=is_default,
                copyInfo=is_default,
                copyGroups=is_default,
                copyFeatures=is_default,
            )
            doc.addSource(src)

            if sparse_layers:
                for s_user_w, s_design_w, layer_name in SPARSE_WEIGHTS:
                    sp_src = SourceDescriptor(
                        filename=ufo_filename,
                        name=f"{POSTSCRIPT_FAMILY} {style_prefix}{label} {layer_name}",
                        familyName=FAMILY,
                        styleName=f"{display_style} {layer_name}",
                        layerName=layer_name,
                        location={"Optical Size": opsz, "Weight": s_design_w},
                    )
                    doc.addSource(sp_src)

            print(f"  Wrote {ufo_filename}" + (f" (+{len(sparse_layers)} sparse layers)" if sparse_layers else ""))

        for inst_name, wght, _ in INSTANCES:
            full_style = ("Italic" if inst_name == "Regular" else f"{inst_name} Italic") if italic else inst_name
            ps_sub = full_style.replace(" ", "")
            doc.addInstance(InstanceDescriptor(
                name=f"{FAMILY} {full_style}",
                familyName=FAMILY,
                styleName=full_style,
                postScriptFontName=f"{POSTSCRIPT_FAMILY}-{ps_sub}",
                designLocation={"Optical Size": 14.0, "Weight": dict(WGHT_MAP).get(wght, wght)},
                location={"Optical Size": 14.0, "Weight": dict(WGHT_MAP).get(wght, wght)},
            ))

        ds_path = out_sources / ds_name
        doc.write(ds_path)
        print(f"  Wrote {ds_path.name} ({len(doc.sources)} sources, {len(doc.instances)} instances)")
        return ds_path


def write_gftools_config(out_sources: Path) -> Path:
    """Write official gftools builder `config.yaml` referencing only local UFO/Designspace sources."""
    config_yaml = f"""# Google Fonts gftools-builder configuration for {FAMILY} 1.000
sources:
  - {POSTSCRIPT_FAMILY}.designspace
  - {POSTSCRIPT_FAMILY}-Italic.designspace
familyName: "{FAMILY}"
axisOrder:
  - opsz
  - wght
buildVariable: true
buildStatic: false
buildTTF: false
buildOTF: false
buildWebfont: true
autohintTTF: false
flattenComponents: false
decomposeTransformedComponents: false
cleanUp: true
stat:
  {POSTSCRIPT_FAMILY}[opsz,wght].ttf:
    - name: Optical Size
      tag: opsz
      values:
        - name: 14pt
          value: 14
          flags: 2
        - name: 28pt
          value: 28
    - name: Weight
      tag: wght
      values:
        - name: Thin
          value: 100
        - name: ExtraLight
          value: 200
        - name: Light
          value: 300
        - name: Regular
          value: 400
          linkedValue: 700
          flags: 2
        - name: Medium
          value: 500
        - name: SemiBold
          value: 600
        - name: Bold
          value: 700
        - name: ExtraBold
          value: 800
        - name: Black
          value: 900
    - name: Italic
      tag: ital
      values:
        - name: Roman
          value: 0
          linkedValue: 1
          flags: 2
  {POSTSCRIPT_FAMILY}-Italic[opsz,wght].ttf:
    - name: Optical Size
      tag: opsz
      values:
        - name: 14pt
          value: 14
          flags: 2
        - name: 28pt
          value: 28
    - name: Weight
      tag: wght
      values:
        - name: Thin
          value: 100
        - name: ExtraLight
          value: 200
        - name: Light
          value: 300
        - name: Regular
          value: 400
          linkedValue: 700
          flags: 2
        - name: Medium
          value: 500
        - name: SemiBold
          value: 600
        - name: Bold
          value: 700
        - name: ExtraBold
          value: 800
        - name: Black
          value: 900
    - name: Italic
      tag: ital
      values:
        - name: Italic
          value: 1
"""
    cfg_path = out_sources / "config.yaml"
    cfg_path.write_text(config_yaml, encoding="utf-8")
    print(f"  Wrote {cfg_path.name}")
    return cfg_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upright", type=Path, required=True)
    parser.add_argument("--italic", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    export_style(args.upright, args.out, italic=False)
    export_style(args.italic, args.out, italic=True)
    write_gftools_config(args.out)


if __name__ == "__main__":
    main()
