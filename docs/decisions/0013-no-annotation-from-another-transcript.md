# Decision 0013: a bystander or edit is never annotated from another transcript

**Date:** 2026-12-10 · **Status:** active · **Decided by:** the authors

## The question

Bystanders and neighbor edits are annotated for the variant's own transcript. Two places fell back
to another transcript when that one was missing from the annotation:

- The Improve pipeline's `_pick_tc` took whatever transcript the Ensembl REST answer carried (the
  call uses pick=1, so an answer holds one transcript, usually the one asked about). Phase 3's
  copy of the same function leaves the bystander blank instead.
- The neighbor-edit scorer's `offline_vep.row_for_transcript` took any VEP row with a SIFT score,
  then the first row. That SIFT decides which edits count as improving, which feeds the Improve
  counts (158, 360) and TableS3.

## Decision

Both now return nothing when the variant's transcript is absent, matching phase 3: a blank is
honest, another isoform's codon or SIFT is not. Each run logs how often it happens.

## Measured

Two phase 3 rebuilds on `fix/improve-transcript-fallback`, on a throwaway database whose phases 1-2
match `main`'s, compared read-only with the published database:

- The Improve fallback fired 0 times and the neighbor-edit fallback 0 times.
- All 18 oracle operations and the derived statistics agree; TableS3 is byte-identical; TableS1-S2
  identical in content.

So the change moves nothing today. It guards against the case rather than correcting data.

## Consequence

With this, the two copies of guide building (phase 3 and the Improve pipeline,
docs/decisions/0007) no longer differ in a way that can change a value, so merging them becomes a
refactor that can be checked for identical output. `tests/unit/test_guide_fork.py` on
`decision/guide-fork` pins the old fallback and must change with this branch.
