# Figure code

R sources for the manuscript figures. The analysis lives in the Python pipeline and the
database; everything here reads results and draws.

## Running it

```bash
Rscript figures/run_all_figures.R
```

That rebuilds every figure end to end - panels first, then composites, then the supplement -
and needs no environment set: it derives the repository root from its own location. A run
prints what it rebuilt. It reports `[inherited]` if a panel came from a cached artifact rather
than being regenerated; a clean run reports none.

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
`ASD_PAPER_OUT` and `ASD_PAPER_WORK`, as absolute paths: with the first alone the build stops,
because its snapshot and caches would otherwise land in this checkout's `Work/`, over the files
the oracle pins.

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
| `Lit_Search/` | The literature-audit pipeline behind Table 1 |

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
Work/
  Figures_build/panels/            single panels
  Intermediate_tables/             the database snapshot, cached panel data, source-data CSVs
```

The figure build writes one file per manuscript figure into `Output/Figures/`, and everything
on the way to them under `Work/` (docs/decisions/0022). The gnomAD supporting figure, which
is built by its own script, is written into `Output/Figures/` as well.

## Reproducibility

Figures are **byte-identical between runs**. `ggrepel` places labels with random jitter, so
every call passes an explicit `seed`; without it the domain labels and their leader lines move
between runs while the data stays put. Nothing else in these scripts is stochastic.

The SIFT boundary is a convention rather than a measurement: scores are reported to two
decimal places, so a stored `0.05` is any true value in `[0.045, 0.055)`, and 750 variants sit
exactly on it.

**The published convention is the default, and needs no environment variable.** These scripts
treat `<0.05` as deleterious and `>=0.05` as tolerated, which is what the manuscript reports.

`SIFT_TOLERATED_STRICT=TRUE` renders the alternative `<=0.05`-deleterious reading. It is
provided so the difference can be inspected rather than argued about; **it is not the
published analysis** and no figure in the manuscript was produced with it set.
