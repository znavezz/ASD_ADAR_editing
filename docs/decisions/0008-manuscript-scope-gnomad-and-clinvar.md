# Decision 0008: the gnomAD panel stays supporting; the ClinVar release is a manuscript edit

**Date:** 2026-11-24 · **Status:** active · **Decided by:** the author, by rule (below)

## The rule

Asked whether the gnomAD allele-frequency panel should become a manuscript figure, the author set
the rule: if the manuscript has it, yes; if not, no, and the panel is kept either way.

## What the manuscript says

The manuscript itself is not in this repository or on the shared storage. The evidence used is the
line-by-line audit of the draft kept in the archive repository (`docs/manuscript_number_audit.md`,
2026-08-01, and `docs/manuscript_corrections.md`, last updated 2026-09-21), which quotes every
quantitative claim with its location.

- **gnomAD / allele frequency.** The audited draft mentions neither. Its figures are 1 to 4 and S1;
  the panel's legend still reads "Figure X".
- **ClinVar.** The draft cites ClinVar (ref 30, Landrum 2018) but does not state the release. The
  annotations come from the snapshot frozen into the Ensembl 113 cache, release **202306** (June
  2023), recorded in `docs/provenance.md`.

If the revision submitted since the audit has added either, this decision should be revisited.

## Decision

- The gnomAD panel stays a supporting analysis. It is not added to `figures/run_all_figures.R`, and
  nothing about it is deleted: the script, the legend and the two drafted Methods sentences stay in
  `figures/Figure_gnomAD/`, ready if a reviewer asks.
- Stating the ClinVar release is a change to the manuscript text, which lives outside this
  repository. The sentence to add, in Methods, "ASD Variant database":

  > ClinVar classifications are those of release 202306 (June 2023), the snapshot distributed with
  > the Ensembl release 113 VEP cache used for annotation.

## Cost

Both rest on the audited draft rather than on the current manuscript text, which could not be read
here.
