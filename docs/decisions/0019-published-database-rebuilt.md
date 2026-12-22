# Decision 0019: the published database is the rebuild that carries the shared-guide correction

**Date:** 2026-12-22 · **Status:** accepted by the author on 2026-12-22 · **Decided by:** the author

## Why the old one could not stay

Decision 0010 corrected five values, and the author accepted them. The published database was
built in May, before the fix, and is read-only: it still held the defect. With the corrected
values on `main`, the oracle disagreed with it in exactly those values, and the supplementary
tables could not be regenerated from it.

## Decision

The database rebuilt from an empty one by the commit that put decision 0010 on `main` takes its
place. That rebuild was judged before it was promoted:

- TableS1, TableS2 and TableS3 byte-identical to the committed checksums;
- every count and annotation of the oracle agrees;
- 42 of 48 tables identical to the old database including ids, two more identical apart from
  ids; the six that differ are the ones decisions 0009, 0010 and 0014 explain.

It is the third independent rebuild to give the same corrected tables, byte for byte.

## What was done

1. A dump of the old database was taken read-only and its table list checked.
2. Every host was checked for a container holding the data directory. Only stopped copies with
   no restart policy exist, as decision 0006 left them.
3. The rebuilt stack was stopped so its data directory was at rest, then the published stack.
4. The old data directory was renamed, not deleted, and the rebuilt one copied into its place.
5. The published stack was started on it. Same image, user, database name and credentials.
6. `Output/TableS1-S3`, csv and xlsx, were regenerated from it. The previous files are kept.
7. The full oracle, artifacts included, agrees, and the offline suite passes.

## What "published" means from here

The published database is the one a rebuild from `main` produces. It stays read-only between
such replacements: nothing writes to it, and a correction reaches it only the way this one did,
through a gated change to `main`, a judged rebuild, and the author's decision.

## To undo

Stop the published stack, move the current data directory aside, rename the kept one back, and
start the stack. The dump is a second way back.

## Not done here

- The figures were not regenerated. Figure 1F states the share with no deleterious bystander.
- The manuscript text still states 891 and 404. The tracker's manuscript milestone lists each
  value to update.
