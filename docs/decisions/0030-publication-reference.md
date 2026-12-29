# Decision 0030: use the publication tag as the reproduction reference

**Date:** 2026-12-29 · **Status:** documented · **Scope:** documentation for issue #69, Align the README and provenance with the publication tag

The README and provenance record point to `v1.0-publication` for the corrected results.
The submitted manuscript predates the five corrections in [decision 0010](0010-shared-guide-bystanders.md).
Using the submitted numbers as the reference would count those corrections as regressions.
The earlier state remains available on `reference/before-shared-guide-correction`.

The published database came from `1c55c7f` ([decision 0028](0028-published-database-is-the-rebuild-of-main.md)).
The final verification run used `229cd46`, whose tree matches the tag at `fe67936`.
The checks cover the recorded counts, derived statistics, three table CSVs and three
figure inputs. A passing comparison allows differences in internal database rows.

Full local verification also needs ten historical files from the archive. A fresh
checkout can skip those checksum checks with `--skip-artifacts`, at the cost of skipping
all the other file checksums too. Table S1 is still required for the derived statistics.
