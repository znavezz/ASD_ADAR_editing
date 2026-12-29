# Decision 0009: a rebuild from an empty database reproduces every published number

**Date:** 2026-11-24 · **Status:** active · **Decided by:** the author

## What was run

Phases 1-3 from an empty, throwaway database on the database host, for `feature/land-perf` (`main` plus
`perf/phase2-server-side-transform`) and for `feature/perf-followups` on top of it. Each run had its
own compose project, ports, data directory and output directory; the published and scratch stacks
were never addressed. Each result was compared with the published database read-only.

## Result

| Check | `feature/land-perf` | `feature/perf-followups` |
|---|---|---|
| Phase 1 VEP annotation, 329,280 lines | byte-identical to the published file | identical |
| Oracle: 18 count operations, all `# expect` annotations | agree | agree |
| Decision 0004's derived statistics, from the run's own TableS1 | agree | agree |
| TableS3 | byte-identical | byte-identical |
| TableS1, TableS2 | same content; 13 and 17 rows list their bystanders in another order | same; 12 and 16 rows |
| Tables identical including ids | 42 of 48 | 42 of 48 |
| `guides`, `gene_expressions` | same rows, ids in another order | same; `gene_expressions` 1,506,006 rows |
| `variants` | identical except `created_at` | same |
| `variants_guides`, matched on variant and guide sequence | all 70,573 identical, including hit counts and rescue SIFT | same |

So the server-side-transform branch and its follow-ups reproduce the manuscript's numbers from raw
inputs. The two done-when conditions in TODO.md (`feature/land-perf`: all 18 operations and the
derived statistics; `feature/perf-followups`: 1,506,006 `gene_expressions` rows) are met.

Later the same day, `refactor/python-cleanup`, which runs `main`'s phase 2 rather than `perf/`'s,
gave the same result: oracle and derived statistics agree, TableS3 byte-identical, 43 of 48 tables
identical including ids, TableS1-S2 reordered in 8 and 21 rows, and the same two differences below
(8,627 AlphaMissense values; 68 bystanders moved between variants sharing a guide). So `main`'s own
pipeline reproduces the published numbers too.
`chore/reproducibility-pins`, with the BLAT checksum check active on every search, gave the same
result again (16 and 17 rows reordered, 50 bystanders moved).

## What differs, and why

Matched on content rather than on serial ids, three things differ. None reaches a published value.

1. **AlphaMissense on 8,627 bystanders** was NULL in May and has a value now, identically in both
   runs. Bystander scores come from the Ensembl GRCh37 REST service, which now returns AlphaMissense
   where it returned none. CADD and SIFT from the same calls are unchanged. This is drift in an
   external service, and it is why bystander annotation is not reproducible by construction.
2. **Bystanders of variants that share a guide sequence.** Guides are stored once per sequence.
   Where two variants have an identical 41-nt guide (repeat elements; variants 10129 and 361011
   share an Alu sequence), each has its own bystanders, at positions computed from its own
   location, but only one variant's set survives the insert, and which one depends on insertion
   order. 191 bystanders moved in one run and 73 in the other. No published number changed in
   either run, but that is not guaranteed.
3. **Bystander order inside TableS1 and TableS2.** `export_tables.py` lists a variant's bystanders
   in database order, which follows ids, which parallel inserts do not fix. Content is identical.

## Consequences

- `feature/land-perf` and `feature/perf-followups` can be merged on this evidence.
- The artifact checksums of TableS1 and TableS2 cannot be reproduced byte for byte by a rebuild
  until the export orders bystanders deterministically, and doing that re-orders rows in the
  published files. See TODO.md.

## Cost

At the time of this comparison the scripts used machine-specific paths. The current
tools are in `scripts/verify/`. The [verification archive](0032-verification-archive.md)
preserves the original scripts and run records.
