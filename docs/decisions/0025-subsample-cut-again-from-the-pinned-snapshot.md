# Decision 0025: the committed subsample is cut again from the pinned snapshot

**Date:** 2026-12-24 · **Status:** accepted by the author on 2026-12-27 · **Decided by:** the author

This changes a file of the frozen record. The author accepted it on 2026-12-27.

## Why

`tests/data/golden/cds_subsample.csv` is a 200-row cut of `df_cds.csv`, the 9,962-row snapshot
the figures are built from. The snapshot is not committed; the cut is, so that a change to
single values fails a test with a difference a person can read.

The snapshot lists a variant's consequence terms sorted, because the database returns them in
no fixed order (`figures/prep/00_prep_data.rmd` says so where it joins them). The committed cut
was taken from a snapshot older than that rule: four of its rows list their two terms the other
way round. `scripts/cut_subsample.py --check` reports the file stale, and nothing ran that
check.

## Decision

1. The file is cut again by `scripts/cut_subsample.py` from the snapshot the oracle pins
   (`df_cds.csv`, checksum `67de0046bac156978b60e75dfad8e44b8d0d184fefdee275f3a618044b2b62bb`).
2. Two tests in `tests/golden/test_cds_subsample.py` hold it there. One runs everywhere: every
   `Consequence` cell lists its terms sorted. The other runs where the pinned snapshot is on
   disk: the committed file must equal a fresh cut, which is what `--check` asks.

## What changes in the frozen record

| File | Row (variant id) | `Consequence` before | `Consequence` now |
|---|---|---|---|
| `cds_subsample.csv` | 3273 | `StopGained,Splice` | `Splice,StopGained` |
| `cds_subsample.csv` | 250212 | `Splice,Missense` | `Missense,Splice` |
| `cds_subsample.csv` | 316859 | `Splice,Missense` | `Missense,Splice` |
| `cds_subsample.csv` | 374075 | `Splice,Missense` | `Missense,Splice` |

The same 200 variants and the same 56 columns; every other cell is identical, and so is every
other line of the file. No count changes, no query in `queries/queries.txt`, and no checksum in
`tests/golden/oracle/artifacts.sha256`: the snapshot itself is not touched.

## Verified

- Compared cell by cell before and after: 4 of 200 rows differ, in that one column. The class
  derived from it (`New_Consequence`), which is what every consumer reads, is the same in all
  four.
- With the pinned snapshot on disk, `scripts/cut_subsample.py --check` failed before and passes
  now. The cut still covers all 28 strata.
- The sorted-terms test failed on the four rows above before the file was cut again.

## Cost

- One file of the frozen record changes, so the pull request needs the label
  `paper-values-change`.

## Rejected

- **Leaving the file.** The check that compares it with the snapshot would keep failing, so it
  could not be put in the suite, and the file would go on describing a snapshot nobody can
  rebuild.
- **Sorting the terms by hand in the four rows.** The result would be the same bytes, with
  nothing showing that the file is what the script writes.
