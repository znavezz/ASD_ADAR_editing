# Decision 0023: the manifest's checksum leaves out the size of the raw answer, and every figure query names an order

**Date:** 2026-12-24 · **Status:** accepted by the author on 2026-12-27 · **Decided by:** the author

The author agreed on 2026-12-24 that the checksum should be fixed (issue 57). This record
states how, and what it changes in the frozen record. The author accepted it on 2026-12-27.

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
   `tests/unit/test_snapshot_order.py` fails for a selection of rows that names none.
3. Every list inside a row of the snapshot names an order too: the seven lists the snapshot
   query asks for, each by the identifier of what it lists. Two of them reach `df_cds.csv` in
   the order they arrive: a variant's paper keys (4,551 rows hold more than one) and its
   ClinVar values (651 rows). Three databases returned both in the same order, which is the
   order of their primary key, while a variant's consequence terms came back in another order
   from one of them. That order was how Postgres chose to answer, not something the query
   said. The same test fails for a list of the snapshot query that names no order.

## What changes in the frozen record

| Artifact | Before | Now |
|---|---|---|
| `manifest.json` | `15464f0d27bf259c5d105444e5a75bd62158b3255f57e9c4faec1028ed8a0ce3` | `8a34e43a92e62ea23f4d0b5e3e70b00cd8653670a4d996fc0e980ffa331aa0e6` |

Two things move that checksum: the rule that hashes the file (point 1), and the checksum of
the snapshot query that the manifest carries, since the query now names the order of its lists
(point 3). With point 1 alone it would be `6c4a7ef2c37fa62b5dc2244b0f1ac0a26cb6c4c6975d6367c1ac45b683105263`.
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
- The snapshot query was sent to the published database with and without the order on its
  seven lists: the two answers are identical, all 9,962 rows with every list in them. A figure
  build with the ordered query then gave every PNG and every CSV byte for byte as before,
  `df_cds.csv` with its pinned checksum, and a manifest that differs in the query's checksum
  alone.

The builds are kept in the [verification archive](0032-verification-archive.md).

## Cost

- The checksum of `manifest.json` changes once more.
- `Source_data_Figure_1D_offtargets.csv` changes its row order once, to id order. The ten
  pinned files of the May baseline are not touched.

## Not done here

- **The committed subsample** `tests/data/golden/cds_subsample.csv` listed the consequence
  terms of four rows in an order the snapshot does not give, so
  `scripts/cut_subsample.py --check` reported it stale. Cutting it again changes a frozen file
  and is its own decision: 0025.
- **The compare step does not build the figures yet** (issue 20). Nothing stands in its way
  now.

## Rejected

- **Ordering the lists inside every snapshot row instead of leaving the size out.** This
  record first rejected ordering them at all, as the larger change. The review before the
  rebuild showed that two of the lists decide two columns of the pinned `df_cds.csv`, so they
  are ordered now (point 3). The size is still left out: it would otherwise pin how seven
  lists compress, for a file nothing reads back.
- **Sorting the paper keys and the ClinVar values by their text**, as the consequence terms
  are. It would change `df_cds.csv` in 3,466 rows and the committed subsample in 64, for no
  gain over naming the order they already have.
- **Dropping the manifest from the pinned files.** Its counts would then go unchecked.
