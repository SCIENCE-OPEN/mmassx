# Build the mMassX User's Guide PDF (pdfLaTeX, two passes for the contents).
NAME = user-guide

all: $(NAME).pdf

$(NAME).pdf: $(NAME).tex mmguide.sty chapters/*.tex
	pdflatex -interaction=nonstopmode -halt-on-error $(NAME).tex
	pdflatex -interaction=nonstopmode -halt-on-error $(NAME).tex

clean:
	rm -f $(NAME).aux $(NAME).log $(NAME).out $(NAME).toc chapters/*.aux

.PHONY: all clean
