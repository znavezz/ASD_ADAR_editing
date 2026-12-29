# Provenance of the published analysis

The corrected results in [the oracle](../tests/golden/oracle/) correspond to
**`v1.0-publication`**. See [the release record](decisions/0030-publication-reference.md)
for the relationship between the submitted manuscript, the published database and the tag.

The original run dates from 2026-05-07. Its versions were recovered on 2026-08-01 from
the run artifacts, including VEP's output header. Later comparisons and changes to the
pipeline are dated below. [The input manifest](../Resources/manifest.tsv) records the
releases, sources and available checksums.

---

## Annotation - Ensembl VEP

Authoritative source: the `##` header of `Work/VEP/varicarta_vepped.txt` (`Output/VEP/` until decision 0022), written by the run.

| Item | Value |
|---|---|
| VEP | **v113.0** |
| Run at | 2026-05-07 20:03:48 |
| Cache | `homo_sapiens/113_GRCh37` |
| API | 113 |
| ensembl | 113.58650ec |
| ensembl-variation | 113.ebfce74 |
| ensembl-funcgen | 113.e30608c |
| ensembl-compara | 113.9cf749d |
| ensembl-io | 113.bee6816 |
| Assembly | **GRCh37.p13** |
| gencode | GENCODE 19 |
| genebuild | 2011-04 |

### Databases bundled in that cache

These are the versions actually used. The manuscript cites the method paper for each tool, as
is conventional; the column on the right notes where the *release* is also worth stating.

| Source | Version | In the manuscript |
|---|---|---|
| **ClinVar** | **202306** (June 2023) | cited (ref 30, Landrum 2018); release **not stated - worth adding** |
| SIFT | 5.2.2 | cited (ref 32, Ng & Henikoff 2003); version not stated (conventional) |
| PolyPhen | 2.2.2 | not used in the reported analyses |
| dbSNP | 156 | cited (ref 47); build not stated (conventional). **Genuinely used** - see below |
| 1000 Genomes | phase3 | - |
| COSMIC | 98 | not used |
| HGMD-PUBLIC | 20204 | not used |
| regbuild | 1.0 | not used |

**Only ClinVar is worth adding to the Methods.** ClinVar reclassifies variants substantially
between releases, and the manuscript makes counting claims about pathogenic / likely-pathogenic
variants (Figure 2B). Those counts are pinned to the June 2023
snapshot frozen into the Ensembl 113 cache, not to ClinVar at the time of writing. Tool
versions for SIFT and dbSNP are cited by method paper in the normal way and need no change.

Ensembl 113 itself **is** stated in the Methods and cited (ref 44, Dyer 2025) - correct as
written.

### Container

The original run used the image on disk on 2026-05-07.

| Item | Value |
|---|---|
| Image | `ensemblorg/ensembl-vep` - **invoked untagged**, i.e. `:latest` |
| Digest as cached locally | `sha256:f864f0a9ea30d77ea50f1a570fbf7ed7bd037bdd7da8637e0ba6228027639ecf` |
| Image created | 2024-11-25 |
| Local image id | `sha256:1d2b74402bf762db911b537c16df1307fd7fc70dcb5935090e54f582b6e65ef7` |

The cached digest is inferred from the image date and Docker's default pull policy.
The May run recorded the VEP version but omitted the digest. On 2026-09-18 Docker
pulled VEP 116, which failed against the 113 cache on disk.

**The image is pinned since then** (`pipeline/phase1_preprocess.py`): the pipeline runs
`ensemblorg/ensembl-vep:release_113.0`, whose digest is
`sha256:c6631c029cf87919b1d60391a3895efa977b55281197b0811b6b1f43e7d27b36` (created
2024-10-18). `VEP_IMAGE` overrides it, and the digest form pins immutably:

```
ensemblorg/ensembl-vep@sha256:c6631c029cf87919b1d60391a3895efa977b55281197b0811b6b1f43e7d27b36
```

A tag is a mutable pointer, so the digest above is what a re-run should be checked against.
The two VEP 113 builds produced identical annotation rows for this cohort.
See [the rebuild comparison](#the-published-database-is-a-rebuild).

## Scores and allele frequencies

**The CADD version is properly cited, and now independently verified.** The manuscript states
"CADD v1.7" and cites the CADD v1.7 paper (ref 31, Schubach 2024). What was missing was the
*evidence trail*: CADD came from the Ensembl REST API (`?CADD=1`), which
returns no version string, and nothing stored one - so the pipeline could not confirm which
build was served.

**Closed by direct comparison (2026-08-09).** Every stored CADD PHRED value was looked up in
the local `whole_genome_SNVs.tsv.gz` (CADD v1.7 GRCh37) and compared:

| | |
|---|---|
| stored `CADD_phred` values compared | **281,812** |
| found in the local v1.7 file | 281,812 (none missing) |
| identical to 3 decimal places | **281,812 - 100.0000%** |
| differing | **0** |

So the REST endpoint was serving CADD v1.7 GRCh37. The published claim is correct, and the
values are reproducible from a checksummed local file instead of a live endpoint whose build
is unrecorded and will eventually change.

The publication pipeline reads the local file through `pipeline/cadd_local.py`
(path from `CADD_FILE`, size checked against `Resources/manifest.tsv`) for variants
and bystanders. [Decision 0028](decisions/0028-published-database-is-the-rebuild-of-main.md)
records the differences in individual scores and the agreement of all pinned counts.

The local file that was compared against is identified exactly:

| | |
|---|---|
| Path | the VEP plugin directory, `CADD/v1.7_GRCh37/whole_genome_SNVs.tsv.gz` (set `CADD_FILE`) |
| Size | 85,228,947,819 bytes |
| MD5 (payload) | `fa3ee79df2f509ead49438f60209566d` ✅ matches upstream |
| MD5 (`.tbi`) | `6bc06b08fd9a521d05d970a06939e52d` ✅ matches upstream |
| Published at | `krishna.gs.washington.edu/download/CADD/v1.7/GRCh37/MD5SUMs`, copied to `Resources/checksums/` |

Both digests were cross-checked against a second mirror (`kircherlab.bihealth.org`), which
agrees on these two files. It does **not** agree on the gnomAD indel tables in the same
directory - irrelevant here, since this analysis is SNV-only and never reads them.

> ⚠️ **A truncated decoy sits one directory up.**
> `<VEP plugins>/whole_genome_SNVs.tsv.gz` - same filename, 1.37 GB, no `.tbi`, no
> BGZF end-of-file marker. It stops mid-record at chr1:46,933,893, about 1.5% of the genome.
> Nothing in this repository reads it, and the VEP invocation loads AlphaMissense, Blosum62,
> LoFtool, MaveDB, NMD and pLI but **not** CADD - so no published number is affected.
> It matters for any re-run: a tabix query against a truncated file returns *no rows* rather
> than failing, so pointing at it yields a complete-looking run whose scores are silently
> absent past that point, biased by genomic position. This is why the path is given by
> `CADD_FILE` and the file's size is checked against `Resources/manifest.tsv`.

**Allele frequencies do not come from CADD or from gnomAD directly.** They arrive in VEP's
`Extra` column via `--af_gnomade`/`--af_gnomadg`/`--max_af` (`pipeline/allele_freq_common.py`). On
the GRCh37 cache the gnomAD side is **exomes r2.1 only** - every `gnomadg_*` (genomes) column
is structurally NULL - and `MAX_AF` is a **VEP-computed** maximum across 1000G/ESP/gnomAD,
not a gnomAD-provided value.

### Rescue SIFT in the original run and the offline rebuild

Two different SIFT numbers appear in this analysis, and only one of them came from REST:

* **the variant's own SIFT** - read from the offline VEP run's `Extra` column, like every
  other score. Never queried over the network.
* **the rescue SIFT** - the score of the read-through substitution (reference codon → `TGG`),
  which is a variant that does not exist in the input and therefore has no row in the VEP
  output. The original pipeline sent a coding-HGVS string to `/vep/human/hgvs`.

**Why REST, and not the local cache.** Offline VEP refuses HGVS input outright - `ERROR:
Cannot use HGVS format in offline mode` - because resolving a transcript-relative coordinate
needs the database. So this was not a preference; the offline path could not answer the
question as asked. Doing it locally would mean converting the codon to genomic
coordinates first and submitting a VCF; that conversion is exactly what the comparison
below performs.

**Comparison (2026-08-09).** Each rescue codon was converted to genomic coordinates, verified
base-for-base against hg19, and re-scored with the same offline VEP 113 GRCh37 cache:

| | |
|---|---|
| rescue-SIFT variants compared | **4,864** of 4,897 |
| identical | **4,863 - 99.98%** |
| differing | **1** |
| not comparable | 33 (0.7%) - codon split across an exon boundary, so it has no contiguous genomic span |

The single disagreement is variant 297884 (`chr20:35,740,753`, *MROH8*, `ENST00000343811.4`):
REST 0.26, local 0.01 - which straddles the 0.05 cutoff. **It is outside every published
count**: *MROH8* carries no SFARI gene score, and everything that reads `rescue_sift` requires
SFARI membership: the Table S2 export (`scripts/export_tables.py`) and two figure queries
(`figures/Figure_3/00_test_queries.R`, `figures/prep/Figure_3/03_build_correctable_universe.R`).
No query in `queries/queries.txt` reads it.

So moving the rescue SIFT to the local cache changes no published number either. The 33 split
codons are the real implementation cost, and they need genuine exon structure - the `exons`
table in this database is empty.

**Since decision 0021 (2026-12)** the rescue SIFT is annotated this way in the pipeline itself:
phase 3 converts each codon to genomic coordinates through the release-87 GTF and scores it
with the pinned VEP image. The section above describes the run that produced the first
published values.

---

## Alignment - BLAT

| Item | Value |
|---|---|
| Version | **Standalone BLAT v. 36x2** (matches the Methods) |
| Binary | resolved from `$BLAT_PATH` |
| Flags | `-out=psl -stepSize=5 -repMatch=2253 -minScore=20 -minIdentity=0` (`pipeline/phase3_guides.py`) |
| Identity thresholds | 85 / 90 / 95 / 100 %, computed by a Python port of UCSC `pslCalcMilliBad` |

`-minIdentity=0` means BLAT applies no identity filter itself; the 85/90/95/100 % cuts are
applied afterwards in `pipeline/phase3_guides.py`. Identity is measured **over the aligned
block** - `pslCalcMilliBad` normalises by `matches + repMatches + misMatches`, not by guide
length - so a 20-nt perfectly-matching stretch of a 41-nt guide registers as a 100 %-identity
hit. This makes the off-target screen more permissive than a whole-guide identity cut would
be, and therefore conservative with respect to the "no off-target" counts.

The binary is not vendored: `$BLAT_PATH` points at a conda environment outside this
repository, so a fresh checkout must install BLAT 36x2 and set that variable. It is pinned as
a declared, checksummed dependency: `Resources/manifest.tsv` carries a row for it (bioconda
`ucsc-blat` 377, which reports itself as v36x2) with its sha256, and phase 3 refuses a binary
whose checksum differs (`pipeline/helpers.py`).

---

## Input data

| Resource | File | Size |
|---|---|---|
| Variants | `varicarta_2024-12-12_11-46-40.vcf` | 463.3 MB |
| Reference genome | `all.fa` (hg19) | 3,157.6 MB |
| CDS reference | `Homo_sapiens.GRCh37.cds.all.fa` | 138.7 MB |
| MANE RNA | `MANE.GRCh38.v1.5.ensembl_rna.fna` | 78.1 MB |
| Gene annotation | `Homo_sapiens.GRCh37.87.gtf.gz` (release 87) | - |
| Gene scores | `SFARI-Gene_genes_07-08-2025release_07-17-2025export.csv` | - |
| Expression | GTEx v10 (`GTEx_Analysis_v10_RNASeQCv2.4.2_gene_tpm.gct.gz`) | - |

Versions are encoded in filenames only; no checksums were recorded at the time of the run.
Checksums recovered since are collected in `Resources/checksums/`, alongside the URL each was
published at - a digest without a source proves a file is unchanged, not which release it is.

### Publisher checksums and their limits

*Added 2026-08-09.* A digest computed here proves a file has not changed since we looked at
it; only the **publisher's** digest proves which release it is. Everything upstream publishes
is now in `Resources/checksums/`, fetched verbatim.

| resource | upstream digest | verified |
|---|---|---|
| `Homo_sapiens.GRCh37.87.gtf.gz` | `Ensembl_GRCh37_release-87_gtf.CHECKSUMS` | ✅ `25146 41407` - matches |
| CADD v1.7 GRCh37 `whole_genome_SNVs.tsv.gz` + `.tbi` | `CADD_v1.7_GRCh37.MD5SUMs` | ✅ matched previously, two mirrors |
| VEP cache 113 GRCh37 | `Ensembl_release-113_vep_cache.CHECKSUMS` | ⚠️ published for the `.tar.gz`; the cache here is unpacked |
| `Homo_sapiens.GRCh37.cds.all.fa` | `Ensembl_GRCh37_release-87_fasta_cds.CHECKSUMS` | ⚠️ published for the `.gz`; the copy here is uncompressed |
| UCSC hg19 genome | `UCSC_hg19_bigZips.md5sum.txt` | ⚠️ published per archive; the copy here is a concatenated `all.fa` |
| `MANE.GRCh38.v1.5.ensembl_rna.fna` | - | ❌ NCBI publishes no digest for this release |
| SFARI gene export | - | ❌ per-query export, no published digest |
| VariCarta VCF | - | ❌ per-query export, no published digest |

Ensembl's `CHECKSUMS` files use BSD `sum`, not MD5: `sum <file>` reproduces both numbers.

**What ⚠️ means.** The digest is recorded and correct, but cannot be checked against the local
copy without re-downloading, because the local copy was unpacked or concatenated after
download. This is a real gap and not a hidden one: it is why the GTF, which is used as
distributed, is the only one of the four that could be verified outright.

### Assembly consistency of the guide searches

Both guide types are **extracted from GRCh37**. They are searched against different references:

| Guide | Cut from | Searched against | Consistent |
|---|---|---|---|
| `pre_mRNA` | `all.fa` (hg19 = GRCh37) | `all.fa` (GRCh37) | ✅ |
| `mature_mRNA` | `Homo_sapiens.GRCh37.cds.all.fa` (GRCh37) | `MANE.GRCh38.v1.5.ensembl_rna.fna` (**GRCh38**) | ❌ |

The four explicit guide-type filters in `queries/queries.txt` all select `pre_mRNA`.
The figure build reads both sets of hits in `figures/prep/Figure_1/03_panel_D_offtargets.rmd`,
including the RNA hits for a separate panel table. The manuscript panels in
`figures/Figures_1_2/panels_D_E_offtargets.R` use the pre-mRNA results.

> An earlier version of this file said the mismatch was "carried into the published numbers".
> That was wrong: it was inferred from the mismatch existing, without checking which guide
> type the published queries actually filter on. Corrected 2026-08-03.

---

## Cohort sizes

| | records | distinct subjects |
|---|---|---|
| VariCarta source file | 525,687 | 35,581 |
| After preprocessing (staging table as loaded) | 525,516 | 35,492 |
| `subjects` table | - | 35,492 |

Preprocessing removed 171 records failing reference-allele validation, and 89 individuals with
them, before the staging load. The manuscript correctly reports the VariCarta figures.

---

## Coordinates

**1-based throughout, inclusive.** VCF `POS`, `coordinates.start`/`end`, VEP `cds_position`,
and `variants_guides.variant_idx` (the target sits at index 21 of a 41-nt guide) are all
1-based. The pipeline converts to zero-based offsets for Python sequence slices.

**Strand:** VEP reports alleles on the chromosome (+) strand. "Directly correctable by ADAR"
means G>A **on the coding strand**, i.e. `(G>A on + genes) OR (C>T on − genes)` in genomic
coordinates. Getting this wrong in one direction or the other is what produced the 218-vs-138
discrepancy of an early draft. Two fixture variants pin the rule in both directions
(`tests/data/fixtures/README.md`: `1:8418724:C:T` and `1:8418972:G:A`).

---

## Environment

- Python 3.10.20; exact package versions in `environment.lock.txt` (287 conda + 14 pip).
- Postgres 16, Hasura v2.40.0 (`docker-compose.yml`).
- R packages: pinned in `figures/R-packages.lock` (docs/decisions/0018).

---

## The published database is a rebuild

The database promoted on 2026-12-28 came from a clean rebuild of `1c55c7f`.
[Decision 0028](decisions/0028-published-database-is-the-rebuild-of-main.md) lists the
differences from its predecessor. A separate rebuild of the publication tree passed
the checks for the counts, supplementary tables and pinned figure inputs.

The annotation step is the part of a rebuild most exposed to drift, so it is worth stating
what a rebuild's own VEP output shows. Comparing the header of the 2026-05-07 run with the
header of the rebuild behind the current database:

| | |
|---|---|
| Rows (every annotation of every variant) | **byte-identical** |
| Header lines that differ | 4 of 122 |
| What differs | Run time, command line, `ensembl-compara` (`113.9cf749d` to `113.d7a53c5`) and `ensembl-variation` (`113.ebfce74` to `113.cef2add`) |

After the 122 metadata lines, both files have SHA-256
`e1c60c79287289a03153ebea0b01830bee0460772baf52dd7caa9e7d2edec6c5`.

---

## Reproducing

```bash
python scripts/verify_counts.py verify    # 18 operations, 48 values, vs the committed baseline
python -m pytest                          # the offline suite: no network and no database
```

See [verification prerequisites](../README.md#reproducing-the-published-numbers) for
the database, Table S1 and archived files. [The gate](../README.md#the-gate-on-main)
describes how to rebuild a commit in a disposable stack.
