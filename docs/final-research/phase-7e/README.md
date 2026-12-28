# ICICC 2027 paper 775 — citation-order source

Upload this ZIP as an Overleaf project and select `manuscript.tex` as the main document. XeLaTeX is closest to the verified local Tectonic build. BibTeX builds the references from `references.bib` using `splncs04-citeorder.bst`.

The bundled citation-order style is a named derivative of Springer’s `splncs04.bst`. It omits the alphabetic sorting pass so BibTeX and LaTeX assign numbers automatically in first-citation order. The original style and its attribution are included, and entry formatting is unchanged. The supplied Springer book guide §§4.5.1–4.5.2 permits this numeric order. No venue-specific override was found in the supplied documents.

For a local build from a fresh extraction, run `tectonic -C --keep-logs --keep-intermediates manuscript.tex`. No prebuilt bibliography is needed.

