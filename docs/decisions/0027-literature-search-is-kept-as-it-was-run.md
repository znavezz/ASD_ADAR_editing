# Decision 0027: the literature search is kept as it was run

**Date:** 2026-12-25 · **Status:** active · **Decided by:** the author

## Decision

Nothing under `figures/Lit_Search/` is changed: not its six scripts, not its description, not
the committed evidence. The folder is the record of how the evidence behind Table 1 was
produced. It is not code to run again or to improve, and a finding about it is not a defect to
fix. A change to it, a comment or a path included, is the author's to make.

## What this undoes

Work before publication had touched the folder, and all of it was taken back before it
landed. The folder is identical to its state before that work:

- the three scripts of the second search had been pointed at the work tree instead of the
  recovered tree (issue 55);
- comments and docstrings had been reworded or added in five scripts;
- the description had been edited in two places.

## What follows from it

- The three scripts of the second search write under `ASD_SOURCE`, the recovered tree, which
  decision 0022 made a read-only archive. They would fail there if they were run. They are not
  meant to be.
- The folder is not part of `figures/run_all_figures.R` and no figure depends on it.
- `tests/unit/test_figure_side_scripts.py` holds the seven files to their checksums, so that a
  later change is a decision and not an accident.
- The issue about the runner's permission mode (65) was closed without a change.

## Cost

- Statements in the folder that the code beside them does not bear out stay as they are. One
  is known: the description names dbSNP identifiers among the patterns the matcher builds, and
  the matcher builds them from the protein change and the position only. Whether the Methods
  say the same is for the author to check when the manuscript is next edited.
