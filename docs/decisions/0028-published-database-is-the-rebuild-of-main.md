# Decision 0028: the published database is the rebuild of what is on `main`

**Date:** 2026-12-28 · **Status:** accepted by the author on 2026-12-27 · **Decided by:** the author

## Why

Decision 0019 says what "published" means: the published database is the one a rebuild from
`main` produces. The database it put in place was built on 2026-12-22. Since then `main` has
changed how a few rows are produced (decision 0021: every SIFT and CADD score comes from the
pinned files, none from a web service), so a rebuild from `main` no longer gave that database
row for row. No published count differed, but the database and the code that claims to
produce it had drifted apart.

The author decided on 2026-12-27 that, once the second phase before publication had landed,
its rebuild takes the place of the database of 2026-12-22, and that the one it replaces is
kept.

## Decision

The database rebuilt from an empty one by `1c55c7f`, the head of the pull request that closed
the second phase, is the published database. Its merge commit, `5192d3b`, has the same tree.
That rebuild was judged before it was promoted:

- TableS1, TableS2 and TableS3 byte-identical to the committed checksums;
- every count and annotation of the oracle agrees;
- the figures built from it write the three pinned files with their committed checksums;
- 40 of 48 tables identical to the database of 2026-12-22 including ids, one more identical
  apart from ids.

It is the second rebuild in a row to give this result: the rebuild of `1d33c99`, three
commits earlier, differed from the database of 2026-12-22 in the same rows.

## What differs from the database of 2026-12-22

Matched on content and not on serial ids:

| Table | Difference |
|---|---|
| `variants_guides` | 12 rows differ in `rescue_sift` |
| `bystanders` | 77 rows differ in their CADD scores, and fewer of them in codon and SIFT |
| `bystanders_consequences` | 45 rows are exchanged for 45 others |
| `neighbor_edits` | 11,666 rows, 7 more than 11,659 |
| `neighbor_edit_scores` | 11,598 rows, 3 more than 11,595 |
| `neighbor_edits_consequences` | 12,033 rows, 7 more than 12,026 |
| `variants` | `created_at`, the time each row was loaded, and nothing else |

These are the differences decisions 0009, 0010, 0014 and 0021 explain. None of the 48 values
the oracle pins is among them, and the supplementary tables are the same byte for byte.

## What was done

1. A dump of the database of 2026-12-22 was taken read-only and its table list checked, and
   a dump of the rebuild.
2. Every host was checked for a container holding the data directory. Only stopped copies
   with no restart policy exist, as decision 0006 left them.
3. The rebuilt stack was stopped so its data directory was at rest, then the published stack.
4. The data directory of 2026-12-22 was renamed to `db/postgres.published-until-20261228`,
   not deleted, and the rebuilt one copied into its place.
5. The published stack was started on it. Same image, user and database name.
6. From the new database: TableS1, TableS2 and TableS3 were exported again and are identical
   to the files in `Output/`, the CSV files byte for byte and the workbooks cell for cell, so
   those files were left as they are. The figures were built again in place: all 12 PNG and
   all 17 source-data CSV are identical to the build from the database of 2026-12-22.
7. The full oracle, artifacts included, agrees, and the offline suite passes.

## What is kept

- `db/postgres.published-until-20261228`: the database of 2026-12-22, with a dump of it
  outside the repository.
- `db/postgres.published-until-20261222`: the database built in May, before the shared-guide
  correction (decision 0010), with its dump. It is the one that answers 891 where the
  corrected ones answer 889.
- A dump of the rebuild itself.

## The kept dump of the pre-correction database restores

Checked on 2026-12-28, because the dump is what stands behind the numbers of the manuscript
as it was submitted. It was restored into an empty throwaway database and judged:

- the restore reported no error and gave all 48 tables;
- the row count and the content fingerprint of every table equal those taken of the live
  database on 2026-12-22, before decision 0019 replaced it;
- the oracle of the branch `reference/before-shared-guide-correction`, which pins the values
  as submitted, agrees in every count (891, 404 and 315 among them), and the oracle of `main`
  disagrees in those three and in nothing else;
- TableS1, TableS2 and TableS3 exported from it with that branch's script are identical to
  that branch's checksums.

The throwaway database was removed afterwards.

## To undo

Stop the published stack, move the current data directory aside, rename the kept one back, and
start the stack. The dump is a second way back.

## Not done here

- The manuscript is as it was submitted. Nothing in it depends on which of the two corrected
  databases is in place: they give the same counts, tables and figures.
