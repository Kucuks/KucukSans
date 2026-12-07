FAMILY := Kucuk Sans
CONFIG := sources/config.yaml

.PHONY: help build test clean

help:
	@echo "###"
	@echo "# Build targets for $(FAMILY)"
	@echo "###"
	@echo
	@echo "  make build:  Builds the variable fonts from sources/config.yaml with gftools builder"
	@echo "  make test:   Runs Fontspector (googlefonts profile) against the packaged family"
	@echo "  make clean:  Removes temporary build artifacts"
	@echo

build:
	gftools builder $(CONFIG)

test:
	fontspector --profile googlefonts \
		ofl/kucuksans/KucukSans[opsz,wght].ttf \
		ofl/kucuksans/KucukSans-Italic[opsz,wght].ttf \
		ofl/kucuksans/METADATA.pb \
		ofl/kucuksans/OFL.txt \
		ofl/kucuksans/article/ARTICLE.en_us.html \
		ofl/kucuksans/article/kucuk-sans-specimen.png

clean:
	rm -rf build out
	find . -name "*.pyc" -delete
