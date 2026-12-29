# Decision 0021: the read-through SIFT and the Improve bystanders are annotated offline

**Date:** 2026-12-23 · **Status:** accepted by the author on 2026-12-24 · **Decided by:** the author

## Why

Decision 0014 moved the bystanders of phase 3 off the Ensembl GRCh37 REST service, after its
answers had changed under the pipeline (decision 0009), and named the two requests that
remained:

- **the read-through SIFT**: for every nonsense variant, the SIFT score of the reference codon
  recoded to TGG. It fills `variants_guides.rescue_sift`. The only regenerated file of record
  that carries it is Table S2, in its `rescue_sift` column;
- **the bystanders of the Improve pipeline**: SIFT, codons, consequence and CADD of every
  bystander of a missense-optimization guide, which fill the bystander columns of Table S3.

## Decision

Both are annotated with the pinned VEP image and the release-113 cache, through the same
`offline_vep.vep_hgvs_offline()` the phase 3 bystanders use, and nothing else that reads the
answers changes.

- `offline_vep` now places a codon replacement (`c.START_ENDdelinsNNN`), the notation both
  requests use, on the genome. The reference allele is read from the genome FASTA.
- The CADD of an Improve bystander comes from the local CADD file, like every other CADD in
  the pipeline (decision 0016). It is the CADD of the lone A>G, a single base, so the file
  holds it. Decision 0011 said the Improve pipeline kept the service's CADD because its
  same-codon bystanders are multi-base changes; the code never asked for the CADD of those.
  As before, a bystander gets a CADD only where the annotation is for the variant's own
  transcript.
- A failed annotation stops the run. A failed read-through request used to be logged, and the
  run finished with every read-through score blank.
- Phase 3 and the Improve pipeline import no HTTP client. `tests/unit/test_no_ensembl_requests.py`
  fails if one comes back.

Removed with the requests: `_vep_batch`, the unused `_vep_region_batch` and
`_extract_sift_from_vep`, and a block that asked the service again about unanswered variants
and logged what came back.

### What the service did that the offline annotation does not

- **It checked the stated reference base** of a single-base question and gave no answer when
  the base did not match the genome. Offline the stated base is written as it is, and VEP
  annotates whatever base is there. Every single-base question of the two calls moved here
  states the genome's base (273 read-through, 10,018 Improve), so nothing depends on it today.
- **It trimmed bases the two alleles of a replacement share.** A three-base record is not
  trimmed. Inside one codon the answer is the same.
- **It was retried** up to five times on a busy or failing service. A local VEP run is not.
- **The transcript version** in a question is not checked by anything now.

## A coding sequence annotated without its start

Twenty-two transcripts that carry coding variants begin inside a codon: their coding sequence
is annotated without its start, and the first CDS feature has phase 1 or 2. VEP numbers such a
sequence from a padded start, so that position 1 is the first base of a codon, and the CDS
sequence file holds an N for each missing base. Only the GTF's CDS features start at the first
base that exists.

Every coding position the pipeline writes is VEP's: the stored `cds_position`, or a position
counted along the CDS sequence file. `cds_to_genomic`, which places such a position on the
genome by walking the GTF's features, did not take the missing bases off, so on those
transcripts everything it placed was one or two bases off. It now does, in the one place every
caller goes through (`pad` in `load_cds_intervals`).

The Ensembl service placed positions the same wrong way. Its reference check turned most
single-base questions on those transcripts into blanks, and its trimming turned a codon
replacement into another substitution or none.

## Measured against the published database

Before any rebuild, the new code was run against the published database, read-only, and every
answer compared with the stored one (2026-12-23).

**Improve bystanders.** 19,709 built and 19,709 stored, 720 of them in the variant's own codon,
from 19,763 questions that make 10,378 distinct records. Identical in every stored field: SIFT
score and prediction, CADD raw and PHRED, both codons, consequence. VEP picked a transcript
other than the variant's 0 times. No Improve variant is on one of the 22 transcripts.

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

The six are the Rescue variants on the 22 transcripts, and they are the whole difference. For
297884 the service's shifted and trimmed replacement changed one residue, glutamate to valine,
which scores 0.26; the read-through itself is glutamate to tryptophan, which scores 0.01.
`docs/provenance.md` recorded that one disagreement in August 2026.

None of the five genes has a SFARI score, so none of the six variants is in Table S2 or in a
figure, and no published value depends on them.

Thirty-eight read-through codons are split by an intron. VEP scores 33 of them, seven of which
are rows of Table S2, and all 38 agree with the stored values.

## What else a rebuild will change

`cds_to_genomic` also places the mature-mRNA bystanders of phase 3 (decision 0014). On the 22
transcripts, 8 Fix and 6 Rescue variants have guides, and their mature-mRNA bystanders are
stored today at the neighbouring base: 77 rows by placement. They will be annotated at their
own adenosine. None of the 14 variants is in a SFARI gene, and the supplementary tables read
pre-mRNA bystanders only.

The 62 codons that decision 0014 counted as blanks that gained a value are 62 of these 77
rows: they are annotations of the neighbouring base, not of the bystander (corrected there).

The neighbor-edit scorer places codons through the same function, and that alone is why it
held no variant on those transcripts: its guard compares the placed position with the
variant's own, and skipped every one of them (`'guard': 3` in the log of each run). With the
placement right the guard passes, and the three missense variants the scorer selects there are
scored like any other: `2:89160734 T>G` (IGKJ3), `2:89161052 T>C` (IGKJ2) and
`9:42673497 T>C` (CBWD7), seven neighbor edits between them. None of the three genes has a
SFARI score, and everything that reads a neighbor edit requires one (the oracle's Improve
counts, Table S3, the figure's missense query, and the Improve pipeline's own variant set), so
no Improve guide is built for them and no published value moves.

## What the rebuild showed

A full rebuild of commit `638100e`, the stack that carries this change, finished on 2026-12-24
after three hours and eighteen minutes. It was expected to show the following, written here
before it ran, and it did:

- **Tables S1 to S3** are identical byte for byte to the committed checksums, and every oracle
  count and annotation agrees.
- **Read-through SIFT.** 4,902 of 4,921 variants scored, where the earlier code scored 4,897.
  Of 9,842 Rescue guide links, 12 differ: the six variants of the table above, each on its
  pre-mRNA and its mature-mRNA guide, with the values of that table.
- **Bystanders.** 359,289 in both databases. 77 rows differ, all on the mature-mRNA guides of
  the 14 variants, now annotated at their own adenosine. 62 of them had no CADD score and have
  one (the log reads 339,580 of 339,580 scored, where it read 339,518), and four reach CADD 25.
  The consequence changes for 45 of them. No pre-mRNA bystander differs.
- **Neighbor edits.** 11,666 where the published database holds 11,659 (the log reads
  `plannable: 7946 | options: 11666` and `'guard': 0`, where it read 7943, 11659 and 3). The
  seven new rows belong to variants 264843 (IGKJ3, three), 264874 (IGKJ2, one) and 503606
  (CBWD7, three). VEP has no SIFT score for the two immunoglobulin segments, and the three
  options of CBWD7 score 0.01, as deleterious as the variant, so none improves on it. Every
  other neighbor edit is identical by content, scores and consequences included.
- **The Improve pipeline.** 3,846 guides and 19,709 bystanders, 720 of them in the variant's
  own codon, as before: all 19,763 questions were answered offline and every bystander has its
  CADD from the local file.
- Nothing else differs by content, and none of the genes involved has a SFARI score.

`compare_run.sh` judged the first item and passed. The guide links and the bystanders were
listed with `scripts/verify/natural_diff.py`, and the neighbor edits with a read-only
comparison keyed on the variant and the edited positions, which is the table's own key: its
serial ids shift after the first new row, so its two child tables differ as whole tables in
the comparison's fingerprint while their content is the same. The outputs are kept with the
run in the [verification archive](0032-verification-archive.md).

## The published database

Once this is on `main`, a rebuild from `main` differs from the published database in those
rows. By decision 0019 the published database is the one a rebuild from `main` produces, so the
rebuild that verifies this change is the candidate to replace it. That is the author's
decision, as it was then. Until it is made the published database keeps the earlier values of
those rows, and the oracle's counts and tables agree with either. One pinned file does not
carry over to a replaced database: the checksum of the snapshot manifest (issue 57).

The verifying rebuild's database is kept for that decision: its data directory on the database
host, and a dump beside the dump of the database that decision 0019 replaced.

## Cost

- Phase 3 runs VEP two more times, on about 4,900 and 10,400 records.
- A run of phase 3 no longer survives a failed annotation.

## Not done here

- **Phase 2 still asks the service one thing**, about missense variants without a SIFT score.
  It stores nothing, but phase 2 stops if the service cannot be reached (issue 43), so a run
  still needs the network, and `GRCH37_VEP_SERVER` stays in the environment file for it.
  *Since removed (2026-12-24):* the request stored nothing and had confirmed, run after run,
  that the service had no score for those variants either (146 of 146 in the rebuild above).
  Phase 2 now logs their count and asks nothing, no module of the pipeline imports an HTTP
  client except the one that talks to the local Hasura, and a run needs no network.

## Rejected

- **Reproducing the service's placement on the 22 transcripts.** It would keep scores for
  substitutions that are not the read-through, and bystanders annotated at the wrong base, to
  preserve values no published number uses.
- **Removing the pad for codon replacements only.** The single-base positions are numbered the
  same way, and one rule in one place is the only version a reader can check.
- **Asking the service and caching its answers.** The cache would pin whatever it answered on
  the day, with no way to regenerate it.
