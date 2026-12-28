# Decision 0029: the off-target colour gradient stays as it was submitted

**Date:** 2026-12-28 · **Status:** accepted by the author on 2026-12-27 · **Decided by:** the author

## Why

`figures/_theme.R` carried a note from 2026-07-08: the low end of `bin_gradient_spectral`,
the six-colour gradient of the off-target and bystander bar charts (Figure 2D and 2E), read
a little off, because the two greens of bins 0 and 1 and the pale yellow of bin 2 are close
in luminance. The note left the question open, and issue 27 kept it open until the
repository was finished.

## Decision

The gradient is kept. The figures of the manuscript were submitted with it, and the author
decided on 2026-12-27 that they stay as submitted. The note is removed from the file, so
that the code no longer reads as if a change were pending.

## What it changes

A comment. No colour, no figure and no number changes: the six values of
`bin_gradient_spectral` are the ones the published figures were drawn with.

## Rejected

- **Swapping in the palette's orange (`FDAE61`) or reordering the bins.** It would make the
  low bins easier to tell apart, and it would change two panels of a figure that has been
  submitted. If the figures are redrawn for another reason, this is the place to start.
