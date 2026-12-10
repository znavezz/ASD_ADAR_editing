# Decision 0010: every variant on a shared guide keeps its own bystanders

**Date:** 2026-12-10 · **Status:** proposed: moves published numbers, awaiting the authors ·
**Decided by:** -

## The defect

Guides are stored once per (sequence, type). Repeat elements can put the same 41 nt around
different variants, so one stored guide can serve several, but each variant has its own
bystanders, at positions computed from its own location. Phase 3 and the Improve pipeline both
linked bystanders through a dict of guide objects keyed by (sequence, type), which keeps only the
last variant per guide. The others lost every bystander; the last one's were inserted once per
variant sharing the guide. Which variant came last depended on the order parallel workers
finished, so it changed between runs (191, 73, 68 and 50 bystanders moved in the four rebuilds of
docs/decisions/0009).

In the published database it touches 140 shared guides: 157 variant-guide links with no
bystanders and 128 with every bystander duplicated (694 duplicate rows).

## The fix

`helpers.guide_links()` pairs every guide object with the id its guide was stored under, and both
pipelines link bystanders from it. `tests/unit/test_shared_guides.py` covers two variants on one
guide and fails if either pipeline keys guide objects by sequence again.

## What it changes, measured

A phase 3 rebuild on `fix/shared-guide-bystanders`, on a throwaway database whose phases 1-2
match `main`'s, compared read-only with the published database:

| Published value | Published | With the fix |
|---|---|---|
| Direct Repair variants with no deleterious bystander (`TreatableVariants_NoDeleteriousBystander`) | 891 | **889** |
| Nonsense Rescue passing, no deleterious bystander (queries.txt:223) | 404 | **403** |
| ... and zero off-targets (queries.txt:250) | 315 | **314** |
| Adenosines per Direct Repair variant | 5.08 ± 2.30 | 5.08 ± **2.29** |
| Deleterious bystanders per Direct Repair variant | 1.35 ± 1.47 | 1.35 ± **1.46** |

Every other oracle count is unchanged. The means do not move, because the old code gave one
variant double and another nothing; the spread does.

Supplementary-table rows whose content changes, bystander count published -> fixed:

- TableS1: 276683 (0 -> 6), 276695 (0 -> 4), 276892 (8 -> 4)
- TableS2: 140685 (0 -> 8), 140686 (16 -> 8), 273313 (0 -> 6), 273314 (12 -> 6), 291768 (14 -> 7)
- TableS3: 332943 (2 -> 1), 411414 (0 -> 7)

In the database: the 694 duplicate bystanders are gone, 692 bystanders that were missing exist,
and every published bystander is still matched by content.

## What is not done, deliberately

The oracle's expectations (`queries.txt`, `counts.json`, `verify_counts.DERIVED_STATS`) and the
artifact checksums still hold the published values, so `verify_counts.py verify` fails against a
database built with this fix. They change only if the authors accept the corrected numbers, in
the same change as the manuscript text that quotes them, with this record as the reason.

## Rejected

Leaving the defect in place to protect the published numbers: they are reproducible today only
because a random choice happened to fall the same way, and a rebuild could move them.
