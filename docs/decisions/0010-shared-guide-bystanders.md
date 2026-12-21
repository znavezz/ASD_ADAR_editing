# Decision 0010: every variant on a shared guide keeps its own bystanders

**Date:** 2026-12-10 · **Status:** accepted by the author on 2026-12-21 · **Decided by:** the author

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

## Accepted: what changed with it

The author accepted the corrected values on 2026-12-21, so the record of what the manuscript
reports now holds them. Every one was produced by a rebuild from an empty database with this
fix (2026-12-21), not edited in:

| Where | Published | Now |
|---|---|---|
| `TreatableVariants_NoDeleteriousBystander` (`queries.txt`, `counts.json`, the published-counts test) | 891 | 889 |
| `NonG2A_StopGained_Pass_NoDeleteriousBystander` (`queries.txt`, `counts.json`) | 404 | 403 |
| `NonG2A_StopGained_ZeroOffTarget_NoDeleteriousBystander` (`queries.txt`, `counts.json`) | 315 | 314 |
| `verify_counts.DERIVED_STATS`, adenosines per variant, SD | 2.30 | 2.29 (computed 2.2934) |
| `verify_counts.DERIVED_STATS`, deleterious bystanders per variant, SD | 1.47 | 1.46 (computed 1.4637) |
| `verify_counts.DERIVED_STATS`, variants without a deleterious bystander | 891 | 889 |
| Checksums of `TableS1_Fixable_variants.csv`, `TableS2_Rescue_variants.csv`, `TableS3_Missense_optimization_variants.csv` | | regenerated; the ten rows listed above differ |

No other count moved: the rebuild's oracle differed from the published baseline in exactly
these values.

## What this makes necessary, and is not done here

- **The published database still holds the defect.** It is read-only and was built before the
  fix, so once this is on `main` the oracle disagrees with it in exactly the values above. A
  database rebuilt from the merged code has to take its place as the published one. That is the
  author's decision and a separate step.
- **`Output/TableS1-S3` and the figure that states the 37%** (Results, Figure 1F) have to be
  regenerated from that database.
- **The manuscript text** still states 891 and 404. The tracker's manuscript milestone lists
  each value to update.

## Rejected

Leaving the defect in place to protect the published numbers: they are reproducible today only
because a random choice happened to fall the same way, and a rebuild could move them.
