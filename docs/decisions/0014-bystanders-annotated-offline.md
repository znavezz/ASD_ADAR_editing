# Decision 0014: bystanders are annotated offline with the pinned VEP, not by Ensembl REST

**Date:** 2026-12-11 · **Status:** active · **Decided by:** the authors

## Why

Phase 3 asked the Ensembl GRCh37 REST service about every bystander. Its answers changed between
builds while the code did not: a rebuild in November 2026 gave 8,627 bystanders an AlphaMissense
value they did not have in the published May run (docs/decisions/0009). A pipeline whose numbers
are published cannot depend on a service that changes underneath it.

## Decision

`offline_vep.vep_hgvs_offline()` takes the HGVS strings phase 3 already builds, maps coding ones to
the genome through the release-87 GTF (stop codon included, since coding numbering counts it),
runs the pinned VEP image once with the release-113 cache, `--sift b`, the AlphaMissense plugin
phase 1 uses and `--flag_pick`, and returns one REST-shaped answer per HGVS carrying VEP's picked
transcript. Everything that reads the answers is unchanged. CADD comes from the local file
(docs/decisions/0011).

## Measured

A phase 3 rebuild on a throwaway database with `feature/land-perf`'s phases 1-2, compared
read-only with the published database:

- All 18 oracle operations and the derived statistics agree.
- No row of TableS1, TableS2 or TableS3 changes content.
- AlphaMissense is identical to the published values everywhere: the drift is gone, and offline
  annotation reproduces what was published.
- 339,570 of 339,580 bystanders are annotated; the other 10 lie where VEP's pick is intergenic.
- Every other difference is a blank that now has a value; no published value changed: 62 codons,
  30 SIFT scores and 30 CADD scores, all in mature-mRNA bystanders where the REST answer had come
  back for another transcript or empty. One newly scored bystander reaches CADD 25, on variant
  63774, which is in no published table.

  **Corrected on 2026-12-23 (decision 0021).** The 62 codons are not values gained. They belong
  to mature-mRNA bystanders on transcripts annotated without their start, which were placed one
  or two bases off: each is the annotation of the neighbouring base, and so is the SIFT score
  stored with some of them. The REST service had left them blank, most likely because the
  stated reference base did not match the genome there. Decision 0021 places them on their own
  adenosine.

## Still on REST

The rescue SIFT query (ref -> Trp for Nonsense Rescue variants) and the Improve pipeline's
bystanders. Both are in TODO.md.

## Cost

A first rebuild left 111 bystanders unannotated: Ensembl's GTF keeps the stop codon out of the CDS
features, and coding numbering counts it. `load_cds_intervals(with_stop_codon=True)` fixed it for
this path; the neighbor-edit scorer keeps the old mapping.
