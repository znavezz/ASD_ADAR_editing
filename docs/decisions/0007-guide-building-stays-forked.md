# Decision 0007: guide building stays in two copies, with the differences pinned

**Date:** 2026-11-24 · **Status:** proposed, awaiting the authors · **Decided by:** -

## The question

The Improve analysis was forked out of phase 3, so guide extraction, bystander finding, BLAT,
the Ensembl calls and the guide inserts exist twice: in `pipeline/phase3_guides.py` (Fix,
Rescue) and in `pipeline/neighbor_drill/improve_guides_pipeline.py` (Improve). Docs/decisions/0005
listed eight function pairs and asked whether they should be one implementation.

## What the copies actually do

Every pair differs in its source, because the Improve copy is a condensed rewrite. Compared by
behaviour instead:

| Step | Same behaviour? |
|---|---|
| Bystander finding | **Yes** on all valid input (20,000 random cases in the test, 200,000 when first checked). Only phase 3 rejects an out-of-range index; Improve then returns a wrong answer instead of failing. |
| Guide object | **Yes** whenever there is no rescue score, which is always the case for Improve. |
| Guide extraction | Yes, except that phase 3 also refuses a guide that comes out too short. Unreachable for these variants, which lie well inside their chromosomes. |
| BLAT run and hit counting | **Yes**: same flags, same thresholds, same "minus the on-target hit" rule. Thread pool against process pool, which cannot change a result. |
| Picking the transcript from the Ensembl response | **No.** Asked for a transcript the response does not contain, phase 3 returns nothing, so the bystander gets no scores. Improve falls back to the first transcript in the response, so the bystander is scored with **another transcript's** annotation. |
| What the Ensembl call asks for | **No, deliberately.** Improve requests CADD only; Fix and Rescue also request AlphaMissense. The source says "per spec". |

## Proposed decision

Keep the two copies. Merging them means choosing one transcript rule for Improve. Either
choice could change Improve's bystander scores and so the numbers derived from them, which is a
decision about the analysis that belongs to the authors, not a clean-up.

`tests/unit/test_guide_fork.py` pins every row of the table: where the copies agree it asserts
they still do, and where they differ it asserts the difference is still the recorded one. Either
copy drifting fails the suite.

## What the authors should decide

Whether the Improve fallback is intended. It is the only difference that can change a published
value. Whether it fired in the published run cannot be read back from the database, because the
Ensembl responses were not stored. Finding out needs a phase 3 run with the fallback logged, or
removed, and the Improve counts (360, 158, 201) compared.

If it is not intended, the fix is one line in `improve_guides_pipeline._pick_tc`, and after that
the copies can be merged as a pure refactor.
