# Decision 0022: working files leave `Output/`

**Date:** 2026-12-23 · **Status:** proposed, awaiting the author's acceptance · **Decided by:** -

## Why

`Output/` received everything a run wrote. On 2026-12-23 it held 889 MB:

| What | Size |
|---|---|
| The figures (with their build panels) and the supplementary tables | 31 MB |
| Working files: the preprocessed input (276 MB), the VEP output (138 MB), figure intermediates, guide and neighbor-edit scratch files, plots, logs | 480 MB |
| Two trees of superseded tables | 3 MB |
| `source/` and `Figures_v1_2026-05-20/`, the recovered baseline of the first figures | 381 MB |

A reader of the directory could not tell which file went into the paper.

## Decision

Two directories, both named in the environment file, neither tracked.

| Directory | Receives |
|---|---|
| `OUTPUT_DIR` (`Output/`) | the composed figures, the per-figure supplementary tables, and Tables S1 to S3 |
| `WORK_DIR` (`Work/`) | the preprocessed input and the VEP output of phase 1; BLAT files, plots and the offline annotation files of phase 3; the neighbor-edit files; the logs; and the figures' snapshot, cached panel data, source-data files and single panels |

- No stage of the pipeline writes under `OUTPUT_DIR`. The tables come from
  `scripts/export_tables.py` and the figures from the figure tree, as before.
- The figure tree reads `ASD_PAPER_WORK` beside `ASD_PAPER_OUT`. Only `figures/_paths.R` and
  one script that built a path by hand had to change, because the scripts already asked the
  helpers where things go.
- `WORK_DIR` has no default. A run given an environment file without it stops with the name
  of the missing value, and `reset_db.sh` refuses to remove anything.
- A verification run gets its own work directory beside its output directory.

`tests/unit/test_work_dir.py` holds the rule: no stage names `OUTPUT_DIR`, a reset removes
files from `WORK_DIR` only, and the figure helpers send deliverables and working files to
different trees.

## What changes in the frozen record

Three pinned artifacts change their path, not their content:

| Artifact | Was under | Now under |
|---|---|---|
| `df_cds.csv` | `Output/Intermediate_tables/00_db_snapshot/` | `Work/Intermediate_tables/00_db_snapshot/` |
| `manifest.json` | `Output/Intermediate_tables/00_db_snapshot/` | `Work/Intermediate_tables/00_db_snapshot/` |
| `MissenseOptimization_full_flat.csv` | `Output/Intermediate_tables/panels/` | `Work/Intermediate_tables/panels/` |

Their checksums are the ones decision 0020 leaves. No count changes and no query changes.
`scripts/verify_counts.py` lists the new paths.

## Verified

- All figures were built with the two directories and compared, file by file, with a build of
  the same code before the split: 111 files, 21 now under the output directory and 90 under
  the work directory, none missing. Every PNG and every CSV is identical; the PDFs differ in
  their creation date and the plot objects in what R stores beside a plot.
- The offline suite passes.
- **Not yet:** a rebuild. The pipeline side is checked by tests that read the code, and has
  not been run.

## When this lands: what moves on disk

Nothing is deleted. In the main checkout, into a new `Work/`:

- from `Output/`: `varicarta_standard_positive_clean_variants.vcf`, `VEP/`, `blat_results/`,
  `plots/`, `logs/`, `neighbor_drill/`, `improve_guides/`, `Intermediate_tables/`;
- `Output/Figures/_build/` becomes `Work/Figures_build/`.

The environment files gain `WORK_DIR`. Then the full oracle is run.

## Left for the authors

- **`Output/source/` (381 MB) and `Output/Figures_v1_2026-05-20/`** are the only copies of
  the first figures' baseline and of the superseded fork's data, and the oracle pins ten
  files of the second. They stay where they are until the authors say where they go. Until
  then `Output/` holds them beside the deliverables.
- **The superseded tables** (`Output/superseded_pre-0010/`, `superseded_pre-0012/`) are kept
  deliverables, not working files. They stay too, for the same decision.

## Cost

- The pull request touches the checks themselves and the frozen record, so it needs both of
  the author's labels.
- The local environment files of every checkout need a `WORK_DIR` line.
- A verification run made before this has no `WORK_DIR` in its environment file.
  `rerun_phase3.sh` gives the new run its own.

## Rejected

- **A default for `WORK_DIR`, derived from `OUTPUT_DIR`.** A run that guesses where its
  working files go can write them into the deliverables again without anyone noticing.
- **Leaving `Intermediate_tables/` in `Output/`** so that no pinned path changes. It is the
  largest group of files a reader would mistake for results.
- **Moving the baseline and the superseded trees now.** They are the only copies, and where
  they belong is not a question the code can answer.
