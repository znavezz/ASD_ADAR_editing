# Decision 0016: phase 2 reads its two largest inputs locally, and three stated numbers become checks

**Date:** 2026-09-19 (recorded 2026-12-20) · **Status:** accepted · **Decided by:** the author

## What this changes, and what it does not

Nothing published moves. The oracle gains three operations and loses none, and **no existing
count changes value** (verified by diffing `tests/golden/oracle/counts.json` against `main`:
three operations added, zero removed, zero moved). The two performance changes were each
checked against the state they replaced, value by value, before being made.

## Why phase 2 took eleven and a half hours

The breakdown below is from the run of 2026-09-15, read off its own log timestamps rather than
estimated. It is recorded because two earlier guesses about this stage were both wrong, and the
log settled it:

| Stage | Duration | Share |
|---|---|---|
| Setup and the staging `COPY` (525,516 and 329,279 rows) | 2m 17s | 0.3% |
| Ingest loop 1, varicarta staging to variants, via GraphQL | 1h 15m | 10.7% |
| **One `pd.read_csv` of the GTEx matrix, then discarded** | **6h 10m** | **53.2%** |
| Ingest loop 2, VEP annotations to variants, via GraphQL | 2h 28m | 21.3% |
| CADD over the Ensembl REST API, 1,010 batches of 200 | 1h 39m | 14.2% |
| `allele_frequencies` and wrap-up | 1m 13s | 0.2% |

### GTEx: the cost was memory, not parsing

The matrix is 59,033 genes x 19,617 samples. Read whole it is 9.3 GB as float64 and pandas
peaks at **34.3 GB** while parsing, measured. The 2026-09-15 run had about 15 GB free, so it
swapped, and 6h 10m is what that looks like. It then loaded the folded result from a cache and
threw the matrix away: on a cache hit the read was pure waste.

It now folds a chunk of 2,000 genes at a time, because a mean or a median here runs across the
columns of one row and so cannot see the rest of the matrix. Peak RSS is **2.4 GB**.

**The honest headline is robustness, not speed.** Measured on an idle machine, the old code takes
6.0 min and the new 5.1. The 73x only appears under memory pressure. What changed is that the
stage's runtime no longer depends on who else is using the host, which the old behaviour did.

Arithmetic stays float64 deliberately. float32 would halve the parse and perturb every stored
TPM, and those values reach a published figure. Equivalence was checked against all **1,506,006**
`gene_expressions` rows the whole-matrix version wrote: 0 mismatched, 0 missing, 0 extra,
largest absolute difference 0.

### CADD: the Methods was right about the values and wrong about the mechanism

The Methods states the scores were taken from `whole_genome_SNVs.tsv.gz`, MD5
`fa3ee79df2f509ead49438f60209566d`. The code asked `grch37.rest.ensembl.org` for `?CADD=1`, and
recorded nothing about which build answered. Both describe the same numbers:

* the file's MD5 matches the manuscript character for character;
* across **281,812** CADD-scored SNVs, every value is identical: 0 disagreements, largest PHRED
  difference 0, and both thresholds that gate a published figure unmoved, CADD >= 20 at 29,654
  and CADD >= 25 at 20,025.

So the fix belongs in the code, and it makes the Methods sentence true rather than requiring the
manuscript to change. This closes item 7 of the number audit.

Reading the file is **2.7x faster, not instant**: on this storage each tabix region costs about
7.9 ms over NFS, so the full set takes 37m 16s against the network's 1h 39m. Merging regions at
10 kb is the faster tabix call at 23m 45s, and was **rejected**, because it returns 1.96 billion
rows instead of 844,881 and costs more in Python parsing than it saves. The real reasons to
prefer the file are that a published pipeline stops depending on a live endpoint, and that the
endpoint pins no version.

`verify_cadd_file()` refuses a file with no `.tbi` or the wrong size, because a truncated copy
with this filename exists one directory up and **tabix returns no rows from a truncated file
rather than failing** (docs/provenance.md). Without that guard a run looks complete while every
score past chr1:46,933,893 is silently absent, biased by genomic position.

## The three new checks

Five numbers the manuscript states had only ever been verified once, by hand, in
`docs/manuscript_number_audit.md`. A number checked once by hand can drift silently, which is
the failure mode the oracle exists to prevent. Three are now operations in `queries/queries.txt`,
each agreeing against both the scratch stack and the published database:

* **`TreatableVariants_NoOffTarget`** - `TreatableVariants_NoOffTarget` = **1923**. The Fix set
  whose pre-mRNA guide aligns nowhere else at >= 85% identity. 1923/2421 = 79.4%, the "79%" in
  the Results.
* **`ClinVar_Pathogenic_SFARI1`** - `Pathogenic_SFARI1` = **606**, `Pathogenic_SFARI1_G2A` =
  **138**. The grouping is the figure's own, recovered from its R source: Pathogenic means
  `CLIN_SIG` contains `pathogenic` **and not** `conflict` **and not** `benign`. Two details are
  deliberate and look odd without this note: `conflicting_interpretations_of_pathogenicity`
  contains the substring `pathogenic`, so it must be excluded by name or it lands in the
  Pathogenic group; and one variant can carry several ClinVar values as separate rows, so "not
  benign" must be a `_not` over the whole relationship rather than a per-row test. Four plausible
  readings gave 620 to 636 before the figure's own rule reproduced 606 and 138 exactly.
* **`CHD8_Breakdown`** - `CHD8_Variants` = **156**, `CHD8_G2A` = **35**,
  `CHD8_NonG2A_StopGained` = **40**. 35/156 = 22.4% and 40/156 = 25.6%, the two percentages
  quoted. **40 counts StopGained only, and non-G>A**, because the sentence reads "an additional
  40" after the 35. Folding in Splice+StopGained dual annotations would give 43 (28%). That was
  raised as audit item 8 and settled: 40 is the intended convention. Do not "fix" the query to
  return 43.

`scripts/verify_counts.py` could hold only integer counts, so it now also reads `avg`, `stddev`,
`max` and the other aggregate operations, and a decimal expectation is checked at the precision
it is written to: `5.08` asserts the value rounds to 5.08, which is what a mean in a manuscript
claims. Integer expectations still demand exact equality.

## What was rejected or left undone

* **Merging tabix regions** - faster call, more total work. See above.
* **float32 for the GTEx fold** - halves the parse, perturbs published values.
* **Normalising `allele_frequencies` into `variants_quantitative_scores`** - the schema already
  has `population_id` and looks purpose-built, but that table interns one row per distinct
  value, which pays for SIFT and is exactly wrong for near-unique floats. It would roughly
  double the largest join table, turn a single indexed read into a three-table join, and
  `max_af_pops` is text and would still need somewhere else to live.
* **The two bystander means** (5.08 +/- 2.3 and 1.35 +/- 1.47) remain outside the oracle. They
  need a mean of a per-variant count, which the schema cannot express today because
  `bystander_codon` is a flat view with no relationship back to `variants`. The verifier now
  reads `avg` and `stddev`, so only the projection is missing. Recorded in `TODO.md`.

## Evidence, and whose it is

First-hand here: the timing breakdown, the 1,506,006-row GTEx comparison, the 281,812-value CADD
comparison, the MD5, the idle-machine 6.0 min measurement, and all three new operations checked
against the published database read-only.

**Not first-hand:** the full from-scratch rebuild of this work. That was run separately
and recorded in decision 0009 on `docs/manuscript-decisions`; it reports that every published
number reproduces, TableS3 byte-identical and 42 of 48 tables identical including ids. This
record does not re-assert that result, and the paper gate requires the rebuild status to be
posted for the commit that actually merges.

One sentence of this record was reworded on 2026-12-24, before publication. The decision is
unchanged.
