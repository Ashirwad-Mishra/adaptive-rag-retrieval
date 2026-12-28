# ICICC 2027 paper 775 — Phase 7 working source

`manuscript.tex` is the source of the extended A4 working proof. It uses the bundled Springer `llncs.cls` v2.26 and `splncs04.bst`. Keep the class, style, bibliography and figures beside the TeX project. The supplied `manuscript.bbl` is a generated BibTeX copy for production. The up-to-date proof is `manuscript.pdf`.

From the source directory, build with the existing cached engine.

```powershell
tectonic -C --keep-logs --keep-intermediates manuscript.tex
```

The source archive includes the proof, LaTeX, bibliography and BBL, Springer source dependencies and attribution, original vector comparison charts, phase-specific figure description and the companion framework table. The Phase 7 directory separately contains the reviewer response, integrity and compilation records and author checklist. The source archive is a local working package and requires author approval and conference clearance before upload.

