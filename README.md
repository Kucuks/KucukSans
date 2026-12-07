# Kucuk Sans

<img src="documentation/kucuk-sans-logo.svg" width="72" height="83" alt="Kucuk Sans logo">

**A variable sans serif for reading on screens.** Kucuk Sans pairs compact letterforms with open counters, a true italic, and Turkish letters designed to sit naturally in the alphabet.

[Get the fonts](#get-the-fonts) · [Build from source](#build-from-source) · [OFL 1.1 license](OFL.txt)

[![Kucuk Sans 1.005 specimen showing nine weights, the Turkish alphabet, numerals, and upright and italic text](documentation/kucuk-sans-specimen.png)](documentation/kucuk-sans-specimen.png)

## Get the fonts

| Use | Files |
| :--- | :--- |
| Desktop and design tools | [Upright variable TTF](fonts/variable/KucukSans%5Bopsz%2Cwght%5D.ttf) · [Italic variable TTF](fonts/variable/KucukSans-Italic%5Bopsz%2Cwght%5D.ttf) |
| Websites | [WOFF2 fonts and CSS](fonts/webfonts) |
| Typeface development | [Editable UFO and Designspace sources](sources) |

For the web, copy the contents of `fonts/webfonts`, including its OFL license, to your public `/fonts/kucuk-sans/` directory.

```html
<link rel="stylesheet"
      href="/fonts/kucuk-sans/kucuk-sans.css">
```

```css
body {
  font-family: "Kucuk Sans",
    system-ui, sans-serif;
  font-optical-sizing: auto;
}
```

## The typeface

| Axis | Range | Default |
| :--- | :--- | :--- |
| Weight · `wght` | 100–900 | 400 |
| Optical size · `opsz` | 14–32 | 14 |

A tailed **l**, a footed **1** and a narrow **0** help distinguish commonly confused characters. The Turkish set includes **Ç Ğ İ Ö Ş Ü** and **ç ğ ı ö ş ü**, along with the **₺** sign. Both styles support Latin, Greek, Cyrillic and Vietnamese text.

> Pijamalı hasta yağız şoföre çabucak güvendi.

## Build from source

With Python 3.12 in a virtual environment, install the pinned dependencies and run the build.

```sh
pip install -r requirements.txt
bash sources/build.sh
```

On Windows with PowerShell, use `py -3.12 sources/build-scripts/build_font.py --upstream-layout`. Find the TTFs in `build/fonts/variable` and the WOFF2 package in `build/fonts/webfonts`.

<details>
<summary>Editable sources and Google Fonts packaging</summary>

- The [production scripts](sources/build-scripts) use [checksum-verified OFL inputs](sources/base) packaged with the repository.
- The [UFOs and Designspace files](sources) are editable exports. `gftools builder sources/config.yaml` checks that these sources compile.
- The [Google Fonts package](ofl/kucuksans) contains the TTFs, family metadata, license, and article. See the [submission notes](documentation/GOOGLE_FONTS_SUBMISSION.md) for verification details.

</details>

## Repository layout

This repository follows the [Google Fonts Unified Font Repository](https://googlefonts.github.io/gf-guide/upstream.html) structure:

- `sources/` — Editable UFO 3 masters, Designspace v5 files (`KucukSans.designspace`, `KucukSans-Italic.designspace`), `config.yaml` for `gftools builder`, checksum-verified OFL base inputs, and reproducible build scripts.
- `fonts/` — Compiled variable TrueType fonts (`fonts/variable/`) and self-hosted WOFF2 webfonts + CSS (`fonts/webfonts/`).
- `ofl/kucuksans/` — Ready-to-onboard Google Fonts family package (`METADATA.pb`, `OFL.txt`, `article/ARTICLE.en_us.html`, `article/kucuk-sans-specimen.png`, and variable TTFs).
- `documentation/` — Specimen artwork, logo mark, article source, and submission verification notes.
- `Makefile`, `requirements.in`, `requirements.txt` — Standard build and QA entrypoints (`make build`, `make test`).
- `OFL.txt`, `AUTHORS.txt`, `CONTRIBUTORS.txt`, `FONTLOG.txt` — License, authorship, and release history.

## License and credits

Abdulsamed Küçük directed the design for Kucuks. Kucuk Sans is derived from Inter 4.1 by Rasmus Andersson and the Inter Project Authors. AI coding assistance was used for programmatic outline editing, validation, source export, and packaging. [Inter 4.1 release](https://github.com/rsms/inter/releases/tag/v4.1)

Kucuks publishes Kucuk Sans under the SIL Open Font License 1.1. The specimen is available under CC BY-SA 4.0. [Font license](OFL.txt) · [Specimen license](documentation/image-license.txt) · [Changelog](FONTLOG.txt)
