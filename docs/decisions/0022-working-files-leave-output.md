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

**The pipeline.** `WORK_DIR` in the environment file is where phases 1 to 3 write, temporary
files aside. The one exception is older than this change: phase 2 writes its two staging files
beside the database, under `DB_DIR`. `WORK_DIR` is required and has no default: the runner and
`reset_db.sh` read it from the environment file itself, refuse a missing or empty one before
anything is created, truncated or removed, and ignore a value left exported in the shell. Each
stack needs its own. The reset reads the other two directories it empties, `POSTGRES_DIR` and
`DB_DIR`, the same way: they had the same hole. So does the runner, since 2026-12-24: it
takes all three from the file and refuses before it creates anything (issue 58).

The review before the next rebuild found the same hole for the stack itself (issue 63): with
no line for the Hasura address, the container or the compose project, both scripts went on
with whatever an earlier command had left exported, and a file that named the scratch container
and no address would have sent a run's writes to the stack the shell named. Since 2026-12-24
both demand, as lines of the file, every key that says which stack this is, where it is reached
and where the run writes, and both refuse a `POSTGRES_DIR` that is not `DB_DIR/postgres`, the
directory the compose file mounts. Not covered: an input path, or an option with a default in
the code, can still come from the shell when the file has no line for it.

**`OUTPUT_DIR`** is kept in the environment file as the deliverables directory, and the
pipeline only creates it. What decides where a deliverable is written is `--out-dir` of
`scripts/export_tables.py` (`Output/` by default) for the tables, and `ASD_PAPER_OUT` for the
figures.

**The figure tree** reads `ASD_PAPER_WORK` and `ASD_PAPER_ARCHIVE` beside `ASD_PAPER_OUT`,
each defaulting to the checkout. A build sent elsewhere must name both the output and the work
directory, as absolute paths. With `ASD_PAPER_OUT` alone it stops, because its snapshot and
caches would otherwise land in the checkout's own `Work/`, over the files the oracle pins; with
`ASD_PAPER_WORK` alone it stops too, because its figures and tables would land in the
checkout's `Output/`. Until this change, redirecting the output alone kept a whole build in
one place.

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
- **A full rebuild** of commit `638100e`, on 2026-12-24, started from this branch's checkout
  (the `new_run.sh` on `main` gives a run no work directory). Phases 1 to 3 ran to the end
  with the new paths. Every working file is under the run's work directory (the preprocessed
  input, `VEP/`, the three offline annotation folders, `neighbor_drill/`, `blat_results/`,
  `plots/`, `logs/`: 0.8 GB), and its output directory is empty. Tables S1 to S3 are identical
  to the committed checksums and every oracle count agrees. What else that rebuild changed
  belongs to decision 0021, which lists it.

## When this lands: what is done on disk, in this order

Nothing is deleted. In the main checkout:

1. **The environment files.** `.env` gets `WORK_DIR=./Work` and `.env.test` gets
   `WORK_DIR=./Work_test`. They must differ, as `Output` and `Output_test` did.
2. **The pipeline's working files move** from `Output/` into `Work/`:
   `varicarta_standard_positive_clean_variants.vcf`, `VEP/`, `blat_results/`,
   `neighbor_drill/`, and from `plots/` and `logs/` what the current code still writes. The
   scratch stack's `Output_test/`, which holds working files only, becomes `Work_test/`.
3. **What nothing regenerates moves to `Archive/`**, each under its own name:

   | From `Output/` | To `Archive/` |
   |---|---|
   | `source/` | `source/` |
   | `Figures_v1_2026-05-20/` | `Figures_v1_2026-05-20/` |
   | `superseded_pre-0010/`, `superseded_pre-0012/` | the same names |
   | `Intermediate_tables/superseded_fork_panels/` (42 files) | `superseded_fork_panels/` |
   | `Supp_Tables/Figure_1_2/`, `Figure_3/`, `Figure_4/`: per-figure tables no script writes any more, one of which still states 891 | `Supp_Tables/` |
   | Working files of earlier runs that no current code writes: `improve_guides/`, eight files of `plots/` (`improve_sift_before_after.*`, its source data, `treatable_af_distribution.*`, `rescue_cadd_vs_sift*.svg`) and four logs (`improve_guides_rerun.log`, `neighbor_prod_populate.log`, `retro_bystanders_consequences.run.log`, `plots.log`) | `earlier_runs/` |

   `Output/source/` is read-only: it is made writable for the move and read-only again after.
4. **The figures are regenerated from an empty work tree**, as decision 0020 says, from the
   published database.
   - September's figure files go to `Archive/superseded_pre-0020/` first. The intermediates
     are moved there, not copied (`Output/Intermediate_tables/`, `Output/Figures/_build/`), so
     that the build can reuse none of them: one cached list is reused whenever its file exists.
     The composed figures and `Supp_Tables/panels/` are copied.
   - The two files of the next section are put back under `Work/Intermediate_tables/`.
   - `Rscript figures/run_all_figures.R`, which stops at the first step that fails, and then
     the gnomAD figure's own script.
   - The result is compared with the build of this commit kept in the verification folder:
     every PNG and every CSV identical.
5. **The full oracle** is run on the database host.

Run before step 4, the oracle fails on the snapshot: the one on disk is September's. Steps 4
and 5 come before any replacement of the published database: the snapshot manifest's pinned
checksum holds for the present one only (issue 57).

## Carried out on 2026-12-24

After the merge, in the order above, in the main checkout:

- 22,708 files before the moves and 22,708 after: nothing was deleted. Forty moves, each
  logged. `Output/` is left with the composed figures, the per-figure tables and Tables S1 to S3.
- The figures were regenerated from an empty work tree that held only the two files of the
  next section. The build pulled every panel anew, and its result equals the verified build of
  the same commit: all 111 files present, every PNG and every CSV identical byte for byte, the
  PDFs differing in their creation date only. The gnomAD figure, built by its own script, is
  identical to September's.
- The full oracle on the database host agrees, and each of the 16 pinned files hashes to its
  pin.

## What stays in `Work/` although no pinned input regenerates it

- `Intermediate_tables/gnomad_af_by_class.csv`, the only input of the gnomAD figure. No script
  in the repository writes it.
- `Intermediate_tables/panels/uniprot_cache_ver2.rds`, the UniProt domain annotations behind
  Figure S1. The script that draws the figure writes it, from the answers of the UniProt
  service, which are not pinned: without the file it asks again. The builds made for this
  record all started without it and wrote a file identical to the published one, so the
  service answers today as it did.

So `Work/` cannot be cleared wholesale. Both are open (issues 53 and 54).

*Since closed (2026-12-24, decision 0024):* the gnomAD figure reads the oracle's pinned counts
and the lollipop figures a tracked table of domains, so neither file is read any more and
a figure build needs nothing that is in `Work/`. Two things stay true of the main checkout's
`Work/` all the same: the oracle pins three files the figure build writes there, and the
working files of the run that filled the published database are there, which no run writes
again while that database stands (the README says what to do before emptying it).

## Cost

- The pull request touches the checks themselves and the frozen record, so it carries both of
  the author's labels.
- The local environment files of every checkout need a `WORK_DIR` line.
- A verification run made before this has no `WORK_DIR` in its environment file.
  `rerun_phase3.sh` gives the new run its own.
- A figure build redirected with `ASD_PAPER_OUT` alone, as every comparison build was until
  now, stops and asks for the work directory.
- A reset with an environment file that lacks `POSTGRES_DIR` or `DB_DIR` is refused at the
  start, at every level. It used to stop half way, or to use a value exported in the shell, or,
  at the level that reads neither directory, to complete. No environment file in use lacks them.

## Not done here

- Scripts outside the figure build are untouched in what they write (issue 55).
  `Figure_gnomAD/00_af_distribution.R` writes its supporting figure into `Output/Figures/`.
  `Figure_4/02_top20_treatability_table.R` would write a note under the archived `source/`
  tree, and cannot run at all today: it asks the plot data for a category name the data does
  not carry, a mismatch as old as the repository. The three scripts of the literature search write
  under `$ASD_SOURCE`, which has to be the recovered `source/` tree, now in the archive.
  A further one, `Figure_4/06_individual_lollipops.R`, now writes its single panels to the
  work tree.

  *Since closed (2026-12-24, decision 0024):* the gnomAD figure is written to
  `Output/Supporting_figures/`, and the treatability table runs and writes its note under the
  work tree. The literature search is left as it was run (decision 0027).
- The rebuild the gate asks for reads Tables S1 to S3 and the counts. It builds no figure, so
  it does not exercise the three pinned files under `Work/`: those rest on the figure builds
  above (decision 0015, "Not covered yet").
- The tests that run R need R with knitr and rmarkdown: the two that ask the figure helpers
  where they point, and those that run the figure driver on a tree of stand-ins. The runner of
  the `offline-tests` check has no R, so there they are skipped: these rules of the figure tree
  are checked only where the suite is run on a machine with R.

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
