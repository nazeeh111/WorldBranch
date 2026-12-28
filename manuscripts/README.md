# Manuscript

The unbranded paper uses pdfLaTeX. Its author line is blank. The submitting authors must supply their names, disclosures, arXiv metadata and distribution license. No submission has been made. The public replication links identify the source repository. This is an authorless public preprint draft and is unsuitable for a venue requiring blind links.

The source archive contains only `claims.tex` and `figures.tex`. The figures use LaTeX picture primitives, and the bibliography is inline. No shell escape, external fonts, BibTeX run or private files are required. From its extracted directory run twice.

```sh
pdflatex -no-shell-escape -halt-on-error claims.tex
pdflatex -no-shell-escape -halt-on-error claims.tex
```

From the checkout, `python3 -m research.figures` regenerates the vector drawing commands and six numerical tables and `python3 -m research.paper` verifies that generated source, packages it, compiles the extracted bundle twice, checks the log and produces the PDF. Set `PDFLATEX` to a trusted executable path if necessary. Use `pdftoppm -r 110 -png output/pdf/claims.pdf page` for page review.

The [arXiv TeX instructions](https://info.arxiv.org/help/submit_tex.html) and [submission overview](https://info.arxiv.org/help/submit/index.html) cover upload processing. A local build cannot verify acceptance or the exact server environment.
