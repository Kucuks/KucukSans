# Google Fonts Başvuru Rehberi — Kucuk Sans 1.000

Bu klasörde Google Fonts başvurusu için gereken tüm dosya ve klasör yapıları hazırdır.

## 1. Halka Açık Upstream GitHub Deposu (`https://github.com/Kucuks/KucukSans`)
Bu depo Google Fonts Unified Font Repository (UFR) yapısına uygun olarak düzenlenmiştir:
- Kök dosyalar: `OFL.txt`, `AUTHORS.txt`, `CONTRIBUTORS.txt`, `FONTLOG.txt`, `README.md`
- Derlenmiş değişken fontlar: `fonts/variable/KucukSans[opsz,wght].ttf` ve `fonts/variable/KucukSans-Italic[opsz,wght].ttf`
- Bağımsız düzenlenebilir UFO + Designspace kaynakları: `sources/config.yaml`, `sources/KucukSans.designspace`, `sources/KucukSans-Italic.designspace` ve 12 `.ufo` master klasörü (`gftools builder sources/config.yaml` ile yerel dış bağımlılık olmadan derlenebilir)
- Google Fonts PR klasörü: `ofl/kucuksans/` (`METADATA.pb`, `OFL.txt`, `article/ARTICLE.en_us.html`, `article/images/kucuk-sans-specimen.png`, TTF dosyaları)

## 2. Resmi Fontspector / FontBakery Kontrolü
```bash
fontspector --profile googlefonts ofl/kucuksans/KucukSans*.ttf ofl/kucuksans/METADATA.pb ofl/kucuksans/OFL.txt ofl/kucuksans/article/ARTICLE.en_us.html
```
- Beklenen: İki TTF dosyasında `0 FAIL`, depo herkese açık (`Public`) yapıldığında `broken_links` kontrolü `PASS`.

## 3. `google/fonts` Deposuna Pull Request & Issue Aç
1. `https://github.com/Kucuks/KucukSans` deposunun **Public** olduğundan emin ol.
2. https://github.com/google/fonts deposunu fork'la ve bu depodaki `ofl/kucuksans/` klasörünü fork içindeki `ofl/kucuksans/` yoluna kopyala.
3. `google/fonts` ana reposuna `1_add-font.md` şablonuyla issue / PR aç:
   **`Kucuk Sans: Version 1.000 added`**

### Hazır PR Açıklaması (Kopyala-Yapıştır)
```markdown
## Summary
Adds **Kucuk Sans** (Version 1.000), a variable architectural-humanist sans-serif family (Upright + True Italic, `wght` 100–900, `opsz` 14–32) licensed under SIL OFL 1.1 with no Reserved Font Name.

## Design & Technical Highlights
- Derived from Inter 4.1 (OFL 1.1) with cohesive geometric & legibility redesign across the alphabet:
  - Unified superelliptical (squircle) tension across all round bowls & arches (`O, o, Q, D, B, P, R, U, C, c, G, b, d, p, q, n, m, h, u, 0`).
  - Symmetrical architectural center vertices on `M` and `W`, parallel angled terminal cuts (`E, F, L, Z, z, G, f, r, t, j`), and curved diagonal legs (`R, K, k, 7`).
  - Turkish & pan-European UI disambiguation: smooth `G/Ğ` harmony, mathematically centered `İ` dot, tailed `l`, compact footed `1`, narrowed `0` synced across tabular/slashed variants, and explicit `TRK/AZE/CRT` LangSys.
  - Rebuilt low-point-count quadratic B-spline numerals `2` (29 pts) and `5` (31 pts) in both Upright and True Italic.
- Technical compliance: Windows-only `name` table, 0 PUA codepoints, identical Upright/Italic cmap (1,505 codepoints including GF Latin Core U+030B), Axis Registry `STAT` table (`14pt`/`28pt`, `ElidedFallbackNameID -> Regular`), non-clipping `usWinAscent/usWinDescent`, symmetric/ClearType `gasp`.

## Upstream Repository & AI Disclosure
- Upstream repository: https://github.com/Kucuks/KucukSans
- License & origin: Derived from Inter 4.1 (SIL OFL 1.1, Copyright 2016 The Inter Project Authors).
- AI assistance disclosure (per Google Fonts `1_add-font.md`): Programmatic outline engineering, geometric validation, and packaging scripts were developed with AI coding assistance under human art direction, visual review, and final approval by Samed Kucuk.
```
