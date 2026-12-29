# Figure code

R sources for the manuscript figures. The analysis lives in the Python pipeline and the
database; everything here reads results and draws.

## Running it

```bash
Rscript figures/run_all_figures.R
```

The driver builds Figures 1 to 4 and S1 from the study database. It derives the repository
root from its own location. Supply the Hasura credentials described below and check the R
environment with `Rscript figures/lock_r_packages.R check`. A run
prints what it rebuilt, and stops at the first step that fails: the composites read whatever
panel files are on disk, so carrying on would draw them from an earlier run's files. It reports
`[inherited]` where a panel file is absent and the recovered one is used instead. It does not
say when a panel file left by an earlier run is reused, so build into an empty work tree when
every panel has to be new.

Set `REGEN=0` to reuse cached panel data where a panel supports it.

| Variable | What it is | Default |
|---|---|---|
| `ASD_PAPER_ROOT` | Repository root | derived from the script's location |
| `ASD_PAPER_OUT` | Where the figures and supplementary tables are written | `$ASD_PAPER_ROOT/Output` |
| `ASD_PAPER_WORK` | Where panels, caches and the database snapshot are written | `$ASD_PAPER_ROOT/Work` |
| `ASD_PAPER_ARCHIVE` | The recovered baseline of the first figures, read only | `$ASD_PAPER_ROOT/Archive` |
| `ASD_HASURA_URL` | The database endpoint | the published stack on this host |
| `ASD_ENV_FILE` | File holding `HASURA_ADMIN_SECRET` | `.env.local`, else `.env` |

Every path resolves through `_paths.R`. To send a build somewhere else, set **both**
`ASD_PAPER_OUT` and `ASD_PAPER_WORK`, as absolute paths. With one of them alone the build
stops: its snapshot and caches would otherwise land in this checkout's `Work/`, over the files
the oracle pins, or its figures and tables in this checkout's `Output/`.

## Which directory makes which figure

Directory names state what they produce. The panel `.rds` filenames do **not** - they carry
the lettering of the layout they were first written for, and renaming them would orphan every
cached intermediate. Read this table, not the filenames.

| Directory | Produces |
|---|---|
| `Figures_1_2/` | **Figure 1** (mechanism illustration) and **Figure 2** (five data panels, A–E) |
| `Figure_3/` | **Figure 3** - nonsense rescue and missense optimization |
| `Figure_4/` | **Figure 4** - brain expression, treatability, CHD8 domains - and **Figure S1** |
| `prep/` | The data-preparation layer, and required. `00_prep_data.rmd` is the bootstrap that pulls the master variant table every other script reads, and four panels here have no later replacement: the filtering funnel, the G>A consequence bar, the ClinVar donut plotdata and the brain-expression heatmap. Named `ver1/` until 2026-11-23, which made it look like an archive; see `docs/decisions/0005` |
| `Lit_Search/` | Historical evidence for Table 1, kept outside the build. See [decision 0027](../docs/decisions/0027-literature-search-is-kept-as-it-was-run.md) for the limits of the original description. |

Two files are shared by everything. `_paths.R` resolves where things live; `_theme.R` holds the
colours, the publication theme, the panel saver and the SIFT boundary. `_theme.R` is the merge of
the former `ver1/_helpers.R` and `_palette.R`, which every script used to source as a pair, so two
bin gradients were always in scope at once. Both gradients survive the merge because both are
still used: `bin_gradient` by the ver-1 plotdata rmd, `bin_gradient_spectral` by the rendered
panels. A panel that renders for the manuscript uses the Spectral one.

Figures 1 and 2 come from one script because they are one layout: the illustration sits above
the five data panels, and splitting them into two figures is a decision about presentation, not
about the analysis.

## Output

```
Output/
  Figures/Figure_1.{pdf,png,rds}   … Figure_4, Figure_S1
  Supp_Tables/                     per-figure supplementary tables
  Supporting_figures/              the gnomAD figure, which is not in the manuscript
Work/
  Figures_build/panels/            single panels
  Intermediate_tables/             the database snapshot, cached panel data, source-data CSVs
```

The figure build writes a PDF, PNG and RDS for each manuscript figure into `Output/Figures/`
and intermediates under `Work/` (docs/decisions/0022). Nothing under `Work/` is needed to
start a build. The oracle pins three of the files a build writes there (the snapshot, its
manifest and the missense table), so after emptying `Work/`, build before
`scripts/verify_counts.py verify`.

Two things the figures draw come from pinned files and not from the database:

- **Protein domains** (Figure 4B, Figure S1): `Figure_4/uniprot_domains.tsv`, a tracked table
  of UniProtKB features that holds every gene of the published figures, so they are built
  with no request to a web service. The genes drawn come from the data: if the list changes,
  the build fetches a gene the table does not hold from UniProt, names it in its output, and
  gives the command that pins it (`Figure_4/00_fetch_uniprot_domains.R GENE`; look at the
  diff). That is the only request a figure script makes (docs/decisions/0024).
- **The gnomAD supporting figure** runs [separately](Figure_gnomAD/FIGURE_LEGEND.md)
  and reads the pinned counts in `tests/golden/oracle/counts.json`.

## Reproducibility

The PNG and CSV files are **byte-identical between runs**. The PDFs differ in their embedded
creation date only, and the saved plot objects in what R stores beside a plot. `ggrepel` places
labels with random jitter, so every call passes an explicit `seed`; without it the domain
labels and their leader lines move between runs while the data stays put. Nothing else in
these scripts is stochastic.

The SIFT boundary is a convention rather than a measurement: scores are reported to two
decimal places, so a stored `0.05` is any true value in `[0.045, 0.055)`, and 750 variants sit
exactly on it.

**The published convention is the default, and needs no environment variable.** These scripts
treat `<0.05` as deleterious and `>=0.05` as tolerated, which is what the manuscript reports.

`SIFT_TOLERATED_STRICT=TRUE` renders the alternative `<=0.05`-deleterious reading. It is
provided so the difference can be inspected rather than argued about; **it is not the
published analysis** and no figure in the manuscript was produced with it set.
