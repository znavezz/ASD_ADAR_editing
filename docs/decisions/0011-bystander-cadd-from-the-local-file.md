# Decision 0011: bystander CADD comes from the local file, like variant CADD

**Date:** 2026-12-10 · **Status:** active · **Decided by:** the authors

## Decision

Phase 3 takes each bystander's CADD from the checksummed CADD v1.7 GRCh37 file, the source the
Methods names and the one phase 2 already uses for variants. The Ensembl REST call stays for the
bystander's SIFT, AlphaMissense, consequence and codons. The Improve pipeline keeps REST CADD: its
same-codon bystanders are multi-base changes, which the SNV file cannot score.

## How the allele is found

Each bystander's genomic allele is read from its Ensembl answer (`seq_region_name`, `start`,
`allele_string`). For a coding HGVS on a minus-strand transcript the answer gives `strand: -1` and
the allele in transcript orientation (`A/G`), while the file is keyed on the forward strand
(`T/C`), so such alleles are complemented. Checked against a live answer for
`ENST00000399982:c.1A>G` (CHD8). The first rebuild without that step scored 300,652 bystanders
where Ensembl had scored 339,488; with it, 339,518.

## What it changes, measured

A phase 3 rebuild on a throwaway database with `feature/land-perf`'s phases 1-2, compared
read-only with the published database:

- All 18 oracle operations and decision 0004's derived statistics agree.
- TableS3 byte-identical; TableS1 and TableS2 identical in content, no row changes.
- CADD differs for exactly 30 bystanders, all of which Ensembl had left blank; no existing value
  changed. 16 are Direct Repair, 14 Nonsense Rescue. One reaches CADD 27.5 (variant 63774, a
  mature-mRNA bystander), but that variant is in no published table and mature-mRNA bystanders
  feed no published count.

## Retraction

Before this rebuild, the 10 blanks found among genomic-position bystanders were described as
changing 10 cells of TableS1. They do not: their three variants are Direct Repair variants outside
the SFARI protein-coding set that TableS1 lists. No published table changes.
