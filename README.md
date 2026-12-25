# ADAR-mediated RNA base editing in Autism Spectrum Disorder

Analysis code for *"Exploring the Therapeutic Potential of ADAR-Mediated RNA Base Editors in
Autism Spectrum Disorder"*.

Variants from the [VariCarta](https://varicarta.msl.ubc.ca/) database are annotated, classified
by whether an ADAR A-to-I edit could correct or improve them, and assessed for off-target and
bystander editing risk. The repository holds the pipeline that produced every published number,
the queries that define each one, and the R code that draws every figure.

## Layout

| | |
|---|---|
| `pipeline/` | the analysis: three stages, plus `helpers.py` and the `neighbor_drill/` missense-optimization class |
| `scripts/` | the things you run - `run_pipeline.py`, `export_tables.py`, `verify_counts.py` |
| `scripts/verify/`, `scripts/gate/` | rebuild a commit into a throwaway database and judge it; the rules a pull request to `main` must meet |
| `queries/queries.txt` | **every published count, as a runnable query annotated with its verified value** |
| `figures/` | R sources for all figures - see `figures/README.md` |
| `db/schema.sql` | the database schema |
| `tests/` | the oracle baseline, a value-level subsample, and the query-parser tests |
| `Resources/manifest.tsv` | **every external input: release, size, checksum, source URL, and what attests it** |
| `Resources/checksums/` | the publishers' own checksum files, verbatim |
| `docs/provenance.md` | tool versions and data releases, recovered from the run's own artifacts |
| `docs/decisions/` | why the two conventions were chosen, with both readings costed |

Root holds only what has to live there: licence, environment and deployment config, and
pytest's own files. Everything else is a library (`pipeline/`), an entry point (`scripts/`),
data (`queries/`, `db/`, `Resources/`), or tests.

Three directories hold what is generated or kept, and none is tracked
(docs/decisions/0022):

| | |
|---|---|
| `Output/` | what the paper delivers: the figures and the supplementary tables |
| `Work/` | what a run writes on the way there: the pipeline's working files (`WORK_DIR` in the environment file) and the figures' snapshot, caches and single panels |
| `Archive/` | what earlier runs left and nothing regenerates: the baseline of the first figures, the superseded tables |

`Work/` holds nothing by hand: a run or the figure build writes every file in it again. Two
things to know before emptying it in the main checkout. The oracle pins three files the figure
build writes there, so build the figures again before `verify_counts.py verify`, or pass
`--skip-artifacts`. And the working files of the run that filled the published database are
there (its VEP output and its logs, which `docs/provenance.md` cites): no run writes those
again while that database stands, since a run into it is refused.

## Reproducing the published numbers

The analysis reads from a PostgreSQL database exposed through Hasura. With that stack running:

```bash
python scripts/verify_counts.py verify
```

This re-runs every annotated count and fails loudly if any disagrees with the committed
baseline: 48 values across 18 operations. 25 belong to the twelve operations behind numbers the
manuscript reports, 21 to the three allele-frequency distributions, and 2 to three operations
that support them (one of which takes variables and records none). It never updates the
baseline as a side effect; re-baselining is a separate, explicit command.

The counts it checks are the paper's funnel and its three editing classes:

```
329,279 → 281,812 → 190,709 → 34,292 → 9,962      variant filtering
2,421 directly correctable; 889 bystander-clean; 1,923 (79%) with no off-target
1,092 → 894 nonsense → 681 no off-target → 403 no deleterious bystander
4,879 → 1,963 → 360 → 158 missense optimization
```

`queries/queries.txt` is the authority for what each number means. Every operation carries its verified
count as an annotation, so the file self-checks.

## The gate on `main`

`main` only changes through pull requests, and a pull request that could move a published value
is rejected unless a full rebuild on the lab server reproduces the manuscript from that exact
commit (`docs/decisions/0015`).

```bash
make test                                    # the offline suite, in the project's environment (see Environment)
make gate                                    # what the gate would say about this branch
make verify-rebuild NAME=x REF=my/branch PG_PORT=5451 HASURA_PORT=8801   # on the database host
make verify-compare NAME=x                   # judge the finished run
make verify-post NAME=x                      # report a passed run to GitHub
```

The rebuild tools live in `scripts/verify/` and take their paths from `verify.local.env`
(template: `scripts/verify/verify.local.env.example`).

## Reproducing the figures

```bash
Rscript figures/run_all_figures.R
```

Rebuilds all five figures from the database. Output lands in `Output/Figures/`, one file per
manuscript figure. See `figures/README.md`.

## What a full run needs, and how long it takes

The published numbers can be re-checked in seconds against an existing database
(`scripts/verify_counts.py verify`). Rebuilding that database from the raw inputs is a
different proposition, and these are the real costs.

**Tools, pinned like data.** BLAT has a row in `Resources/manifest.tsv` (bioconda
`ucsc-blat` 377, which reports itself as v36x2), and phase 3 refuses a binary whose
checksum differs. The R packages behind the figures are pinned in `figures/R-packages.lock`:
`Rscript figures/lock_r_packages.R check` compares what is installed, and `restore` installs
the locked versions.

**External data** (none of it is in this repository; `Resources/manifest.tsv` records each
one's release, checksum and source):

| | size |
|---|---|
| CADD v1.7 GRCh37, whole-genome SNV scores (read with `tabix`) | **85 GB** |
| Ensembl VEP cache, `113_GRCh37` | **43 GB** |
| UCSC hg19 reference FASTA | 3.0 GB |
| GTEx v10 (TPM matrix + annotations) | 2.2 GB |
| VariCarta VCF | 442 MB |
| Ensembl GRCh37 release-87 CDS FASTA | 133 MB |
| MANE v1.5 transcripts | 75 MB |
| Ensembl GRCh37.87 GTF | 41 MB |
| SFARI gene scores | 136 KB |

**Software**: Docker (for PostgreSQL, Hasura and VEP), BLAT at the path `BLAT_PATH` names,
`tabix` on `$PATH`, and the conda environment in `environment.yml`. A run needs no network
access once the data and the Docker images are in place: CADD is read from the local file and
every SIFT from the pinned VEP image (docs/decisions/0021), and no stage asks a web service.

**Disk for outputs**: about 4 GB, measured on a full run: the PostgreSQL data directory
(2.3 GB), the two staging files phase 2 writes beside it (0.7 GB), `Work/` (0.8 GB, most of it
the bystander annotation, the preprocessed input and the VEP output), and `Output/` (the
figures and tables, a few tens of MB).

**Measured wall-clock.** Times are from this repository's own run logs, on a shared machine;
treat them as the right order of magnitude rather than a benchmark.

| stage | time | measured |
|---|---|---|
| Phase 1, preprocess + VEP annotation | **~5 min** | 5.1 min, 2026-12-21 |
| Phase 2, database insertion | **~1.5 h** | 1 h 30 min, 2026-12-21: loading loops 10 and 34 min, GTEx 5 min, CADD 39 min |
| Phase 3, guides, bystanders and BLAT off-targets | **~1.5-2 h** | 1 h 32 min, 2026-12-21 |
| All annotated counts (`verify_counts.py`) | seconds | |
| All five figures (`figures/run_all_figures.R`) | minutes | not timed precisely |

A full rebuild took 3 h 07 min on 2026-12-21, on a 128-core host with a second rebuild running
beside it. Until then phase 2 alone took eight to thirteen hours, because every nested insert
went to Postgres as a separate statement through a GraphQL mutation; it now replays the same
statements inside the database (`pipeline/nested_insert.py`, docs/decisions/0017). What is left
of phase 2 is mostly reading CADD: the 85 GB file is read one position at a time, and on
network storage each read is a round-trip.

It is restartable, which matters: `--start_from db` and `--start_from guides` skip completed
stages, and a run interrupted in phase 3 does not cost the phase 2 hours again.

**Memory.** `BLAT_WORKERS` controls how many `blat` processes run at once in phase 3, and
each loads the genome into its own memory: about 5 GB per process, measured. There is no
default; the environment file sets it (the template says 4). 48 workers need about 245 GB and
will be killed on a smaller or busier machine, so set it to suit what is free.

## Where the database runs

Both stacks, production and scratch, run on **one host only**, named by `ASD_DB_HOST` in the
env files. The project storage is shared, so every machine sees the same
data directory, and Postgres cannot detect a second server on another machine. Bringing the
stack up on two hosts runs two servers on one database; that happened for three weeks in
November 2026 (`docs/decisions/0006`).

- **Reading** (the oracle, the figures, `export_tables.py`) works from any host. On a host other
  than `ASD_DB_HOST`, run `scripts/db_tunnel.sh` once; it forwards the stack ports to
  `127.0.0.1`, so the env files need no change.
- **Writing** (`run_pipeline.py`, `reset_db.sh`) must run on `ASD_DB_HOST`, because both reach
  Postgres through `docker exec`. Elsewhere they refuse, and say how to run them there:
  `ssh <database host> 'cd <this checkout> && ...'` (the storage is shared, so the path is the same).
- **`docker compose up`** on any other host starts a Postgres container that refuses to open the
  data directory and exits, so a stray `up` cannot create a second server.

## Choosing which database a run writes to

`scripts/run_pipeline.py` and `reset_db.sh` both write, and both take `--env-file`
(default `.env.test`, or `$ASD_ENV_FILE`). The env file names the target database, so a
verification run can be pointed at a scratch stack without editing any source:

Both default to `.env.test`, the scratch stack, because both destroy or overwrite
data. Writing to the database named in `.env` is refused unless asked for by name:

```bash
./reset_db.sh --before 1            # resets the scratch stack
python scripts/run_pipeline.py      # rebuilds it

ASD_ALLOW_PUBLISHED_RESET=yes ./reset_db.sh --before 1 --env-file .env   # the real one
```

`--before 1` is a full teardown: it truncates the guide tables, deletes the PostgreSQL
data directory and the staging CSVs, and removes the VEP annotation. `--before 2` keeps
the VEP output; `--before 3` removes only guides and bystanders.

## Environment

`environment.yml` declares the conda environment; `environment.lock.txt` records the exact
versions of all 287 conda and 14 pip packages used for the published run. To restore it in a
fresh clone and run the offline suite, which needs no database and no network:

```bash
conda create -n adar_asd_project --override-channels -c conda-forge -c bioconda --file environment.lock.txt
conda activate adar_asd_project
grep '^# pip: ' environment.lock.txt | sed 's/^# pip: //' | xargs python -m pip install --no-deps
make test
```

Without activating the environment, name its interpreter: `make test PYTHON=<environment>/bin/python`.
`make lock` rewrites the lock file from the environment that interpreter runs in. The tests of
the figure code run only where R is installed, and are skipped elsewhere. Restoring the
environment was tried in a fresh clone on 2026-12-24: with conda 4.14, which solves slowly, it
took about an hour; a current conda, or mamba, takes minutes, as the check on GitHub does.

Database credentials are read from a local `.env` - see `.env.example`. No credential is committed.

## A note on transcript choice

Every published number is conditioned on VEP's `--pick` transcript: one transcript per variant,
chosen by VEP. Reporting all transcripts is a different analysis, not a correction. This is a
convention rather than a measurement, so it is stated here rather than left implicit.

## Authors

See `AUTHORS.md`.

## Citation

See the manuscript. `LICENSE` covers the code in this repository.
