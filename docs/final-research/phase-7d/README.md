# ICICC 2027 paper 775 — citation-edited working source

The root document is `manuscript.tex`. To open the archive in Overleaf, choose **New Project → Upload Project**, select the ZIP, and use `manuscript.tex` as the main document. Use XeLaTeX for the closest match to the verified local toolchain. BibTeX uses the bundled `splncs04.bst`. The project includes the class, bibliography, generated BBL and referenced vector artwork. It needs no fonts, private data, external URLs at build time, or shell escape.

The 12-page proof was rebuilt from a new local extraction using cached Tectonic and BibTeX. The project was not uploaded to Overleaf, so page breaks in Overleaf depend on its TeX Live and font versions.

To reproduce the local build, run `tectonic -C --keep-logs --keep-intermediates manuscript.tex` from the extracted project root.

