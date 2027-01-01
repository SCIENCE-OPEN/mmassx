# Build the mMassX User's Guide PDF (pdfLaTeX, two passes for the contents).
#
# The version comes from the newest "### vX.Y.Z (D.M.YYYY)" entry of
# changelog.md, so the guide follows the program's releases. Override with
# "make VERSION=6.1.0 RELEASED='January 1, 2026'". The git commit is added when the
# source is a git checkout.
NAME = user-guide
CHANGELOG = ../../changelog.md

VERSION  ?= $(shell sed -n 's/^\#\#\# v\([0-9][0-9.]*\).*/\1/p' $(CHANGELOG) | head -n 1)
RELEASED_DMY := $(shell sed -n 's/^\#\#\# v[0-9][0-9.]* *(\(.*\)).*/\1/p' $(CHANGELOG) | head -n 1)
RELEASED ?= $(shell d='$(RELEASED_DMY)'; LC_ALL=C date -d "$$(echo $$d | awk -F. '{print $$3"-"$$2"-"$$1}')" '+%B %-d, %Y' 2>/dev/null || echo $$d)
COMMIT   ?= $(shell git rev-parse --short HEAD 2>/dev/null)

# Set to nothing for a final edition: make STATUS=
STATUS   ?= beta

TEXDEFS = \def\mmguideversion{$(VERSION)}\def\mmguidereleased{$(RELEASED)}\def\mmguidecommit{$(COMMIT)}\def\mmguidestatus{$(STATUS)}

all: $(NAME).pdf

$(NAME).pdf: $(NAME).tex mmguide.sty chapters/*.tex $(wildcard $(CHANGELOG))
	pdflatex -interaction=nonstopmode -halt-on-error '$(TEXDEFS)\input{$(NAME).tex}'
	pdflatex -interaction=nonstopmode -halt-on-error '$(TEXDEFS)\input{$(NAME).tex}'

clean:
	rm -f $(NAME).aux $(NAME).log $(NAME).out $(NAME).toc chapters/*.aux

.PHONY: all clean
