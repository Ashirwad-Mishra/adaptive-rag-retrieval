# Citation order and compilation verification

The conference Word sample prefers consecutive numbers in square brackets. The supplied Springer book manuscript guide, p. 10, §§4.5.1–4.5.2, explicitly allows numeric ordering by first citation, as well as numeric labels for an alphabetical list. The paper-specific notice calls for consistent reference formatting. It specifies no conflicting ordering rule. [Conference Word template](<../publication-requirements/springer template.e45a211e379d6bfd713e.docx>) · [Springer book guide](<../publication-requirements/ManuscriptguidelinesforEnglishbooks.b4c0e227c2235ee1639f[1].pdf>)

The bundled publisher style `splncs04.bst` sorts alphabetically. The clearly named derivative `splncs04-citeorder.bst` skips the sort and keeps the original entry formatting and automatic numbering routines. Both styles and the publisher attribution are included. The only manuscript source change is the style selection. Every generated bibliography entry matches the corresponding Phase 7D entry body exactly, including its author formatting, punctuation, and metadata.

A fresh extraction of `manuscript-source.zip` contained no prebuilt BBL or auxiliary files. Cached Tectonic and BibTeX regenerated the bibliography and compiled a **12-page A4 PDF**, including references. All 25 in-text labels advance consecutively by first appearance. The reference list follows the same key order. A separate temporary test with repeated citations rendered [1], [2], [1], [3], [2]. The delivered proof has no unresolved citations or overfull boxes. Remaining diagnostics concern underfull layout boxes, the existing Windows Fontconfig notice and a PDF-inclusion version warning.

Phase 7D remains unchanged. All 23 Phase 7D package entries and 625 entries across 48 frozen research inventories matched their saved hashes. The source ZIP was verified locally. It was not uploaded to Overleaf or the venue. [Machine-readable audit](citation-order-audit.json)

