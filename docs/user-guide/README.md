# mMassX User's Guide (LaTeX source)

The source of the User's Guide, so that it can be edited and the PDF rebuilt.

The guide was written by Martin Strohalm for mMass 5.5.0 (2013) in Apple
Pages and published only as a PDF; the Pages file was never released. This
folder rebuilds it in LaTeX from that PDF. Like the program, the guide is
under the GNU GPL (the guide's own License chapter: "This program, along with
all associated documentation, is free software").

## Build

Needs pdfLaTeX with the TeX Gyre fonts (on Debian and Ubuntu:
`texlive-latex-recommended texlive-latex-extra texlive-fonts-recommended tex-gyre`).

    make                 # version from changelog.md
    make VERSION=6.1.0   # or set it by hand
    make STATUS=         # a final edition, without "beta" on the title page

This writes `user-guide.pdf`.

## Layout

| Path | What |
|---|---|
| `user-guide.tex` | the main document: title page, contents, chapters |
| `mmguide.sty` | the guide's styles, following its conventions (section 1.5) |
| `chapters/` | one file per chapter |
| `figures/` | screenshots with their callouts, cropped from the original PDF as vector PDF |
| `icons/` | toolbar icons and the tip, note and code marks |
| `conversion/` | the scripts that produced the first version of `chapters/`, `figures/` and `icons/` from the original PDF (needs PyMuPDF); kept for reference, the LaTeX files are now the source |

## Conventions

| Markup | Use |
|---|---|
| `\mmname{...}` | names of mMassX components, panels and dialog values (italic) |
| `\mmmenu{File \mmto Open}` | menu items and buttons (grey sans serif) |
| `\mmcode{...}`, `mmcodeblock` | commands and code (grey monospace) |
| `mmtip`, `mmnote` | advanced tips; important notes and warnings |
| `\mmtask{To do something:}` + `mmtaskbody` | step-by-step instructions |
| `\mmicon{name}` | an icon from `icons/` inline in the text |
| `\mmfigure{width}{figures/...}` + `\mmcaption{...}` | a screenshot and its caption |
