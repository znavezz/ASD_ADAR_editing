# Decision 0022: working files leave `Output/`, and what nothing regenerates goes to `Archive/`

**Date:** 2026-12-23 · **Status:** accepted by the author on 2026-12-23 · **Decided by:** the author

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

Three directories, none tracked.

| Directory | Holds |
|---|---|
| `Output/` | what the paper delivers: the composed figures, the per-figure supplementary tables, and Tables S1 to S3 |
| `Work/` | what a run writes on the way: the preprocessed input and the VEP output of phase 1; BLAT files, plots and the offline annotation files of phase 3; the neighbor-edit files; the logs; and the figures' snapshot, cached panel data, source-data files and single panels |
| `Archive/` | what earlier runs left and nothing regenerates: `source/`, `Figures_v1_2026-05-20/`, the superseded tables and panels |

The author chose `Archive/`, beside the other two, for the baseline and the superseded files.

**The pipeline.** `WORK_DIR` in the environment file is where phases 1 to 3 write, and they
write nowhere else. It is required and has no default: the runner and `reset_db.sh` read it
from the environment file itself, refuse a missing or empty one before anything is created,
truncated or removed, and ignore a value left exported in the shell. Each stack needs its own.

**`OUTPUT_DIR`** is kept in the environment file as the deliverables directory, and the
pipeline only creates it. What decides where a deliverable is written is `--out-dir` of
`scripts/export_tables.py` (`Output/` by default) for the tables, and `ASD_PAPER_OUT` for the
figures.

**The figure tree** reads `ASD_PAPER_WORK` and `ASD_PAPER_ARCHIVE` beside `ASD_PAPER_OUT`,
each defaulting to the checkout. A build sent elsewhere must name both the output and the work
directory, as absolute paths: with `ASD_PAPER_OUT` alone it stops, because its snapshot and
caches would otherwise land in the checkout's own `Work/`, over the files the oracle pins.
Until this change, redirecting the output alone kept a whole build in one place.

**A verification run** gets its own work directory beside its output directory.

`tests/unit/test_work_dir.py` runs the reset script and the runner against environment files
of its own and holds these rules.

## What changes in the frozen record

Thirteen pinned artifacts change their path, and none its content. Their checksums are the
ones on this branch: those of decision 0020 for the first two, unchanged for the rest.

Under `Work/Intermediate_tables/`, from `Output/Intermediate_tables/`:

| Artifact | Checksum |
|---|---|
| `00_db_snapshot/df_cds.csv` | `67de0046bac156978b60e75dfad8e44b8d0d184fefdee275f3a618044b2b62bb` |
| `00_db_snapshot/manifest.json` | `15464f0d27bf259c5d105444e5a75bd62158b3255f57e9c4faec1028ed8a0ce3` |
| `panels/MissenseOptimization_full_flat.csv` | `c0546cd505af973a8f290d6becd7601d7ffe3fa21b977b9fff3af2c19e613b94` |

Under `Archive/Figures_v1_2026-05-20/`, from `Output/Figures_v1_2026-05-20/`, the ten files of
the May baseline: `Source_data_Figure_1A_funnel.csv`, `Source_data_Figure_1B_mismatch.csv`,
`Source_data_Figure_1C_clinvar_donut.csv`, `Source_data_Figure_1D_offtargets.csv`,
`Totals_Figure_1B_mismatch.csv`, `Source_data_Figure_2B_cadd_sift.csv`,
`Supp_Table_F2B_Figure_2B_cadd_sift_quadrants.csv`, `Source_data_Figure_3_brain_heatmap.csv`,
`Source_data_Figure_3_treatability_bar.csv`, `Supp_Table_F3B_Figure_3_treatability_bar.csv`.

No count changes and no query changes. `scripts/verify_counts.py` lists the new paths.

## Verified

- All figures were built with the directories apart and compared, file by file, with a build
  of the same code before the split: 111 files, 21 under the output directory and 90 under the
  work directory, none missing. Every PNG and every CSV is identical; the PDFs differ in their
  creation date and the plot objects in what R stores beside a plot. The builds and the
  comparison scripts are kept on the lab server, in the verification folder under `_figures/`.
- The reset script and the runner were run with and without a work directory, against a
  stand-in for `docker` (the tests above).
- The offline suite passes.
- **Not yet:** a rebuild. Phases 1 to 3 have not run with the new paths. The rebuild has to be
  a full one, started from this branch's checkout: the `new_run.sh` on `main` gives a run no
  work directory, and a phase 3 re-run would leave the changed phases 1 and 2 unexecuted.

## When this lands: what is done on disk, in this order

Nothing is deleted. In the main checkout:

1. **The environment files.** `.env` gets `WORK_DIR=./Work` and `.env.test` gets
   `WORK_DIR=./Work_test`. They must differ, as `Output` and `Output_test` did.
2. **The working files move.** From `Output/` into `Work/`:
   `varicarta_standard_positive_clean_variants.vcf`, `VEP/`, `blat_results/`, `plots/`,
   `logs/`, `neighbor_drill/`, `improve_guides/`, `Intermediate_tables/`; and
   `Output/Figures/_build/` becomes `Work/Figures_build/`. The scratch stack's `Output_test/`,
   which holds working files only, becomes `Work_test/`.
3. **What nothing regenerates moves to `Archive/`:** `Output/source/`,
   `Output/Figures_v1_2026-05-20/`, `Output/superseded_pre-0010/`,
   `Output/superseded_pre-0012/`, the superseded fork's panel data
   (`Intermediate_tables/superseded_fork_panels/`, 42 files), and three folders of per-figure
   tables that no script writes any more (`Output/Supp_Tables/Figure_1_2/`, `Figure_3/`,
   `Figure_4/`). One of those tables still states 891.
4. **The figures are regenerated** as decision 0020 says, from the published database. The
   files the build replaces are first copied to `Archive/superseded_pre-0020/`.
5. **The full oracle** is run on the database host.

Run before step 4, the oracle fails on the snapshot: the one on disk is September's.

## What stays in `Work/` although no run writes it

- `Intermediate_tables/gnomad_af_by_class.csv`, the only input of the gnomAD figure. No script
  in the repository writes it.
- `Intermediate_tables/panels/uniprot_cache_ver2.rds`, the UniProt domain annotations behind
  Figure S1. Without it the figure asks the UniProt service again, whose answers are not pinned.

So `Work/` cannot be cleared wholesale. Both are open (issues 53 and 54).

## Cost

- The pull request touches the checks themselves and the frozen record, so it carries both of
  the author's labels.
- The local environment files of every checkout need a `WORK_DIR` line.
- A verification run made before this has no `WORK_DIR` in its environment file.
  `rerun_phase3.sh` gives the new run its own.
- A figure build redirected with `ASD_PAPER_OUT` alone, as every comparison build was until
  now, stops and asks for the work directory.

## Not done here

- Two figure scripts outside the build are untouched in what they write (issue 55):
  `Figure_gnomAD/00_af_distribution.R` writes its supporting figure into `Output/Figures/`,
  and `Figure_4/02_top20_treatability_table.R` writes a note under the archived `source/`
  tree, which is read-only, so it stops there. A third, `Figure_4/06_individual_lollipops.R`,
  now writes its single panels to the work tree.
- The rebuild the gate asks for reads Tables S1 to S3 and the counts. It builds no figure, so
  it does not exercise the three pinned files under `Work/`: those rest on the figure builds
  above (decision 0015, "Not covered yet").

## Rejected

- **A default for `WORK_DIR`, derived from `OUTPUT_DIR`.** A run that guesses where its
  working files go can write them into the deliverables again without anyone noticing.
- **Leaving `Intermediate_tables/` in `Output/`** so that no pinned path changes. It is the
  largest group of files a reader would mistake for results.
- **Leaving the baseline and the superseded files in `Output/`, or moving them outside the
  repository folder.** The first keeps `Output/` mixed. The second puts the ten pinned baseline
  files out of the oracle's reach.
- **Making `export_tables.py` and the figure tree read `OUTPUT_DIR` from the environment
  file.** It would be the tidier design, and it changes where a verification run's tables are
  written, which the comparison script reads.
