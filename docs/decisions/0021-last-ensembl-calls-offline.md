# Decision 0021: the read-through SIFT and the Improve bystanders are annotated offline

**Date:** 2026-12-23 · **Status:** proposed, awaiting the author's review · **Decided by:** -

## Why

Decision 0014 moved the bystanders of phase 3 off the Ensembl GRCh37 REST service, after its
answers had changed under the pipeline (decision 0009), and named the two requests that
remained:

- **the read-through SIFT**: for every nonsense variant, the SIFT score of the reference codon
  recoded to TGG. It fills `variants_guides.rescue_sift`, a column of Table S2, and the
  quadrants of the nonsense-rescue figure;
- **the bystanders of the Improve pipeline**: SIFT, codons, consequence and CADD of every
  bystander of a missense-optimization guide, which fill the bystander columns of Table S3.

## Decision

Both are annotated with the pinned VEP image and the release-113 cache, through the same
`offline_vep.vep_hgvs_offline()` the phase 3 bystanders use, and nothing else that reads the
answers changes.

- `offline_vep` now places a codon replacement (`c.START_ENDdelinsNNN`), the notation both
  requests use, on the genome. The reference allele is read from the genome FASTA.
- The CADD of an Improve bystander comes from the local CADD file, like every other CADD in
  the pipeline (decisions 0011 and 0016). It is the CADD of the lone A>G, a single base, so
  the file holds it.
- A failed annotation stops the run. A failed read-through request used to be logged, and the
  run finished with every read-through score blank.
- Phase 3 and the Improve pipeline import no HTTP client. `tests/unit/test_no_ensembl_requests.py`
  fails if one comes back.

Removed with the requests: `_vep_batch`, the unused `_vep_region_batch` and
`_extract_sift_from_vep`, and a block that asked the service again about unanswered variants
and logged what came back.

## A coding sequence annotated without its start

Twenty-two transcripts carrying variants have no annotated start (`cds_start_NF`), so their
first codon is incomplete. VEP's `CDS_position`, which the database stores, counts the missing
bases. The GTF's CDS features start at the first base that exists.

A codon replacement is written from the stored position, so the offline placement takes the
missing bases off first (`pad` in `load_cds_intervals`). The Ensembl service did not: it
counted from the first base that exists, and so replaced three bases one or two positions
away from the codon.

## Measured against the published database

Before any rebuild, the new code was run against the published database, read-only, and every
answer compared with the stored one (2026-12-23).

**Improve bystanders.** 19,709 built and 19,709 stored, 720 of them in the variant's own codon.
Identical in every stored field: SIFT score and prediction, CADD raw and PHRED, both codons,
consequence. VEP picked a transcript other than the variant's 0 times.

**Read-through SIFT.** 4,921 variants. 4,896 have the same score, 19 are blank in both, and
6 differ:

| Variant | Gene | Stored | Offline |
|---|---|---|---|
| 26400 | NBPF9 | blank | 0.02 |
| 84345 | CDCA5 | blank | 0 |
| 84346 | CDCA5 | blank | 0 |
| 297884 | MROH8 | 0.26 | 0.01 |
| 336224 | RYBP | blank | 0 |
| 515496 | HMCN2 | blank | 0.1 |

All six are the Rescue variants on transcripts without an annotated start, and the six are
the whole difference. The service's shifted replacement usually spans two codons, which has no
SIFT, hence the blanks. For 297884 the shifted replacement happens to change one residue,
glutamate to valine, which scores 0.26; the read-through itself is glutamate to tryptophan,
which scores 0.01. `docs/provenance.md` recorded that one disagreement in August 2026.

None of the six genes has a SFARI score, so none of the six variants is in Table S2 or in a
figure, and no published value depends on them.

The 38 codons split by an intron agree with the stored values as they stand.

## What a rebuild shows

Not run yet. Phase 3 has to be re-run from this branch into a throwaway database and compared
with the published one. From the comparison above the expectation is: Tables S1 to S3
identical byte for byte, every oracle count unchanged, and `variants_guides.rescue_sift`
different for the six variants above and no other row.

## Cost

- Phase 3 runs VEP two more times, on about 4,900 and 19,800 records.
- The two coding notations count an incomplete coding sequence differently, and
  `hgvs_to_vcf_record` has to know which one it is reading. Its docstring says so.

## Not done here

- **Phase 2 still asks the service one thing**, about missense variants without a SIFT score,
  and only logs the answer (issue 43). `GRCH37_VEP_SERVER` stays in the environment file for it.
- **The same numbering difference elsewhere**: the mature-mRNA guide and the neighbor-edit
  scorer use the stored position as it is on those 22 transcripts (issue 44). It reaches 39
  variants, none of them in a published set.

## Rejected

- **Reproducing the service's placement for the six.** It would keep a score for a codon
  change that is not the read-through, to preserve six values no published number uses.
- **Asking the service and caching its answers.** The cache would pin whatever it answered on
  the day, with no way to regenerate it.
