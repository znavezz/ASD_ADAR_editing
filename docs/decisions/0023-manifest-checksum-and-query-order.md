# Decision 0023: the manifest's checksum leaves out the size of the raw answer, and every figure query names an order

**Date:** 2026-12-24 · **Status:** proposed, awaiting the author's review · **Decided by:** -

The author agreed on 2026-12-24 that the checksum should be fixed (issue 57). This record
states how, and what it changes in the frozen record; it is theirs to accept.

## Why

Decision 0020 ordered the snapshot query by variant id, so that `df_cds.csv` no longer depends
on which rebuild of the database it is pulled from. Building the figures against a second,
independent rebuild showed two things that still did:

- **The pinned checksum of `manifest.json`.** The manifest records the byte size of the
  compressed raw answer (`raw_rds_bytes`), and the oracle hashed that field with the rest.
  The size follows the order in which the database returns the lists inside a row: between
  two rebuilds the consequence terms of 243 rows came back in another order, the file was
  four bytes shorter, and the checksum differed with the same 9,962 variants in it. So the
  pin held for one database only and would have failed after the next replacement of the
  published one, with nothing of substance changed.
- **The row order of the other pulls.** Three queries of the figure build and three of a
  script outside it named no order. `Source_data_Figure_1D_offtargets.csv` therefore came out
  in another row order from each rebuild.

## Decision

1. `raw_rds_bytes` is left out of what the oracle hashes, beside the time and the address of
   the pull. It says how the answer compressed, not what the snapshot holds. The row count,
   the gene count, the column count, the consequence breakdown and the query's own checksum
   are still covered.
2. Every query of the figure tree that returns rows names an order: by variant id, and the
   genes of the heatmap by their identifier with each gene's tissues by name.
   `tests/unit/test_snapshot_order.py` fails for any selection that names none.

## What changes in the frozen record

| Artifact | Before | Now |
|---|---|---|
| `manifest.json` | `15464f0d27bf259c5d105444e5a75bd62158b3255f57e9c4faec1028ed8a0ce3` | `6c4a7ef2c37fa62b5dc2244b0f1ac0a26cb6c4c6975d6367c1ac45b683105263` |

The file itself is the one regenerated on 2026-12-24; only the rule that hashes it changes.
No count changes, and no query in `queries/queries.txt`. `df_cds.csv` keeps its checksum.

## Verified

- The manifests of three builds hash to the new value under the new rule: the one in the main
  checkout, a build against the published database, and a build against a second rebuild.
- Every figure was built with the ordered queries and compared with the verified build of
  decision 0022: all 12 PNGs identical, every CSV identical except
  `Source_data_Figure_1D_offtargets.csv`, which holds the same 2,421 rows, now in id order.
- The same code was then built against a third database, the rebuild that verified decision
  0021. Against the build from the published database every PNG and every CSV is identical
  byte for byte, the manifests hash the same, and so does the raw answer of the snapshot.
  What still differs between two rebuilds is the order of nested lists inside two cached raw
  answers (`MissenseOptimization_raw.rds`, `RescueVariants_raw.rds`), which no table and no
  figure shows.
- `tests/unit/test_manifest_checksum.py`: two manifests that differ in the three left-out
  fields give one checksum, and a change in what the snapshot holds gives another.

The builds are kept in the verification folder, under `_figures/`.

## Cost

- The checksum of `manifest.json` changes once more.
- `Source_data_Figure_1D_offtargets.csv` changes its row order once, to id order. The ten
  pinned files of the May baseline are not touched.

## Not done here

- **The committed subsample** `tests/data/golden/cds_subsample.csv` still lists the
  consequence terms of four rows in an order the snapshot no longer gives, so
  `scripts/cut_subsample.py --check` reports it stale. Regenerating it changes a frozen file
  and is left for its own change (issue 52).
- **The compare step does not build the figures yet** (issue 20). Nothing stands in its way
  now.

## Rejected

- **Ordering the lists inside every snapshot row instead.** It would make the raw answer the
  same from every rebuild, and it changes the snapshot query, whose checksum the manifest
  carries. Leaving the size out is the smaller change and does not depend on every list being
  ordered for ever.
- **Dropping the manifest from the pinned files.** Its counts would then go unchecked.
