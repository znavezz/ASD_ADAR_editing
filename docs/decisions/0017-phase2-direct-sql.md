# Decision 0017: phase 2 performs its nested upserts inside the database

**Date:** 2026-12-21 · **Status:** proposed, awaiting the author's review · **Decided by:** -

## The problem

A rebuild took about fifteen hours, and phase 2's two loading loops were more than eleven of
them (issue #30). Each loop builds one nested object per variant (the variant, the rows it hangs
from, the rows that hang from it) and sent 500 at a time to Hasura as an insert mutation. Hasura
turns such an object into one single-row `INSERT ... ON CONFLICT` per nested row and sends them
to Postgres one after another. The second loop ran at a steady 12.5 variants a second in every
rebuild since November, alone on the host or sharing it with three others: about 40 seconds per
mutation, none of it in Python.

## Decision

Keep the loops and the objects they build exactly as they are, and replace only the transport.
`pipeline/nested_insert.py` takes the same objects and performs the same single-row upserts, in
the same order, as one SQL script per batch of 5,000 variants: the rows are loaded with COPY
and replayed by a PL/pgSQL loop per table, parents before children.

The CADD scores, which went through the same kind of mutation, use it too.

## Why row by row, in the original order

The ids in the published database are attempt ordinals, not row counts. `ON CONFLICT` consumes a
sequence value even when the row already exists: `coordinates_id_seq` stands at 854,795, which
is 525,516 + 329,279 attempts, although the table holds 328,624 rows. A set-based insert of the
distinct rows would be faster and would give every table different ids. Replaying every attempt,
the conflicting ones included, reproduces them. `DO UPDATE` also depends on order whenever two
attempts hit the same row.

The tables can be replayed one after another because a sequence belongs to one table and a
conflict involves rows of one table: only the order of attempts *within* each table decides ids
and final values, and that order is kept.

## The one thing that had to be learnt from the data

Hasura inserts a row's object relationships before the row, and not in the order the input lists
them. Phase 2 lists `alt_codon` before `ref_codon`, yet the published database has the
reference codon first: staging row 51, codons `acC/acT`, gave ACC id 1 and ACT id 2. The order is
pinned in `OBJECT_RELATIONSHIP_ORDER`, and the module refuses any other table that inserts into
one table through two relationships, so a new case cannot be decided by accident.

## Evidence

**The same input through both paths.** A 20,313-line slice of the input (the first 10,000 lines
and every fiftieth after) was run through `main`'s phase 2 and through this branch's, each into
its own empty database:

- all 49 tables identical, ids included, and all 28 sequences at the same value, after the first
  loop, and again after the whole of phase 2 including CADD;
- the row counts the two paths report are the same number: 1,166,562 for the second loop, and
  368,178 after its first 5,000 variants.

**Speed on that slice.** First loop: 84 seconds per 5,000 rows before, about 4 after. Second
loop: 400 seconds per 5,000 variants before, about 31 after. CADD inserts: 116 seconds per 10,000
variants before, a few after; reading the file is unchanged.

**A full rebuild from an empty database** (run of 2026-12-21, commit `a56a648`, judged by
`scripts/verify/compare_run.sh` against the published database, read-only):

- TableS1, TableS2 and TableS3 byte-identical to the committed checksums;
- the oracle agrees on every count and annotation;
- 42 of 48 tables identical to the published database including ids, and two more identical
  apart from ids: the same result, table for table, as the last rebuild through Hasura
  (decision 0016's run), so the six that differ are the ones decision 0009 explains;
- the second loop reports 21,389,167 rows, the number the Hasura path reported.

| Stage | Through Hasura (2026-12-20) | Now (2026-12-21) |
|---|---|---|
| Phase 1 | 5 min | 5 min |
| Phase 2, first loading loop | 3 h 58 min | 10 min |
| Phase 2, GTEx expression | 7 min | 5 min |
| Phase 2, second loading loop | 7 h 10 min | 34 min |
| Phase 2, CADD | 1 h 26 min | 39 min |
| Phase 3 | 1 h 55 min | 1 h 32 min |
| **Whole rebuild** | **14 h 56 min** | **3 h 07 min** |

The earlier run had the host to itself; this one shared it with a second rebuild.

## What changes besides speed

- A failed batch stops the run. The loops used to note the failure and carry on, and the CADD
  step logged a failed fetch or insert and continued, so a run could finish with rows missing.
  No recorded run had such a failure, so no result depends on the old behaviour.
- A batch is one transaction of 5,000 variants instead of ten mutations of 500.
- Hasura is still used for the reads and for the smaller steps (ClinVar significance, SFARI
  scores, allele frequencies). They take about four minutes together.

## Cost

- About 300 lines that reproduce a behaviour of Hasura's. If phase 2 ever nests an insert in a
  way the module does not know (a relationship held on the other table, a manual relationship),
  it stops with an error instead of guessing.
- The id-for-id equivalence rests on Postgres consuming sequence values the way it does today.

## Rejected

- **One set-based `INSERT ... SELECT` per table.** Fastest, and changes every id.
- **Moving the transforms into SQL over the staging tables.** It rewrites 1,200 lines of parsing
  that are already verified, to save Python time that was never the cost.
- **Sending several mutations at once.** A small change, but ids would then depend on which
  request finished first, and a rebuild could no longer be compared id for id.
