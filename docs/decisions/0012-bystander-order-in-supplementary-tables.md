# Decision 0012: supplementary tables list bystanders in transcript order

**Date:** 2026-12-10 · **Status:** active · **Decided by:** the authors

## The problem

`scripts/export_tables.py` packed each variant's bystanders into one column in database order.
That order follows bystander ids, and phase 3 inserts in parallel, so ids are not fixed: the four
rebuilds of 2026-11-24 listed 6 to 17 variants' bystanders differently from the published files
and from each other (docs/decisions/0009). Content was identical every time, but TableS1 and
TableS2 could not be reproduced byte for byte, so their checksums could only ever be matched by
the files already on disk.

## Decision

Sort each variant's bystanders 5' to 3' along the transcript: genomic position ascending on a
plus-strand gene and descending on a minus-strand one, then CDS position, then the printed tuple.
The last key makes the order total, so even exact duplicates come out the same way.

## Why this order

It is the order bystanders are found in the guide, and it is the order the published tables
already used: all but 6 rows of TableS1, 11 of TableS2 and none of TableS3 follow it. Sorting by
genomic position alone would have reordered 1,234 rows of TableS1, which is a larger change to a
published file than the defect justifies.

## Verified

- Regenerated from the published database, read-only: content identical in all three tables;
  those 17 rows reordered; TableS3 byte-identical, so its checksum is unchanged.
- Exported from the published database and from two independent rebuilds (`feature/land-perf`
  and `refactor/python-cleanup`, docs/decisions/0009): all three files byte-identical across all
  three databases.

## Cost

The published TableS1 and TableS2 change once, in the order of the bystanders inside 17 rows.
On merging, `Output/TableS1-S3` must be regenerated with `python scripts/export_tables.py`;
until then the oracle's artifact check fails on the old files.
