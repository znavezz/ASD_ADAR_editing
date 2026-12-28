# Decision 0020: the figures are regenerated from the corrected database, from a snapshot pulled in a stated order

**Date:** 2026-12-23 · **Status:** accepted by the author on 2026-12-23 · **Decided by:** the author

## Why

Decision 0019 replaced the published database with the rebuild that carries the shared-guide
correction, and left the figures as they were: built on 2026-09-06 from the May database. The
bystander bar chart (Figure 2E here, cited as Figure 1F in the records) prints the counts that
decision 0010 corrected, so the figures and the database disagreed.

## What a rebuild of the figures changes

Every figure was built from `main` against the replaced database and compared with the
published tree, file by file. Of 111 files, 47 are identical byte for byte. The 64 that differ:

| What | Files | Cause |
|---|---|---|
| The bystander bar chart: `Figure_2` (pdf, png, rds), its three panel PDFs and one panel PNG, three plot objects, `Supp_Table_F1E_Figure_1D_offtargets_bystander_cadd25_wide.csv` | 11 | decision 0010 |
| `Source_data_Figure_1D_offtargets.csv`, `Figure_1D_offtargets_variants.rds` | 2 | decision 0010: the rows of variants 276683, 276695 and 276892. Every other row is equal, in another order |
| `Figure_S1` (pdf, png, rds) and 14 of its 20 per-gene plot objects | 17 | row order |
| The snapshot: `df_cds.csv`, `df_cds.rds`, `df_raw.rds.gz`, `manifest.json` | 4 | row order: the same 9,962 rows |
| `MissenseOptimization_raw.rds`, `RescueVariants_raw.rds` | 2 | bystander row ids, and the bystanders decision 0010 corrected. The flattened tables the figure reads are identical |
| `nonsense_rescue_894_ids.rds`, `brain_expr.rds`, `Figure_1C_clinvar_donut_plotdata.rds` | 3 | row order |
| 16 PDFs | 16 | the embedded creation date. With it masked they are identical byte for byte |
| 8 plot objects and `Figure_4.rds` | 9 | what R stores beside a plot. Data, layers, labels, theme and built data are identical |

So no figure changes except Figure 2E and Figure S1.

**Figure 2E.** Four of the six printed counts change, and the axis, which is scaled to the
tallest bar, moves with them:

| Deleterious bystanders | Published | Now |
|---|---|---|
| 0 | 891 | 889 |
| 1 | 636 | 638 |
| 2 | 425 | 425 |
| 3 | 246 | 246 |
| 4 | 130 | 131 |
| 5+ | 93 | 92 |

Variants 276683 and 276695 move from the first bar to the second, and 276892 from the last to
the fifth.

**Figure S1.** No value changes. At 300 dpi, 651 of 97.2 million pixels differ, all of them in
the SCN2A panel, where overlapping markers are stacked in another order. Building the figure
from the new rows put back in the May order reproduces the published file byte for byte, and
from the May rows in the new order reproduces the new one, so row order is the only cause.

**Outside the tables.** The raw answer kept beside Figure 3 shows one more pair the correction
reached: variants 301110 and 301118, two changes at one position in ADNP. They escape NMD, so
they are in no supplementary table, and the figure does not read their bystanders.

## Why the order moved

`figures/prep/00_prep_data.rmd` pulled the snapshot with a query that named no order, so the
database returned rows as they sit on disk. The replaced database was loaded by different code
(decision 0017) and holds the same rows in another physical order.

## Decision

1. The figures are regenerated from the published database. The files they replace are kept in
   `Output/superseded_pre-0020/` (decision 0022 has since moved that to
   `Archive/superseded_pre-0020/`, and gives the order of the steps on disk).
2. The snapshot query orders its rows by variant id, and `tests/unit/test_snapshot_order.py`
   fails if the order is dropped.

The order costs nothing visible. Built with and without it against the replaced database:
every PNG and every source-data CSV is identical, and Figure S1 differs in no pixel at 300 dpi.
What differs is the order of rows: in the snapshot files, in one cached plot-data object, and
in two of Figure S1's per-gene plot objects (SHANK2 and PTEN), which list their markers in
another order without moving a pixel.

Two scripts that the figure build does not run write a table in the snapshot's row order:
`figures/prep/Figure_3/03_build_correctable_universe.R` and
`figures/Lit_Search/01_build_lit_queue_top20.R`. Run again, they write the same rows with the
snapshot's rows in id order (the first writes its repair rows and then its rescue rows, each
group in id order).

The builds and the scripts that compared them are kept on the lab server, in the verification
folder under `_figures/`. They are not in the repository.

## Added after the author accepted this record

A review of the change found that four notebooks of the figure build kept the database address
in their own header and read that, while the scripts use `asd_hasura_url()`. A build pointed at
another database with `ASD_HASURA_URL` therefore took its snapshot, funnel, heatmap and
off-target panels from the default one. The notebooks now fall back to the same helper
(`tests/unit/test_figure_endpoint.py`). A default build asks the same address as before and
writes the same files.

**Measured against a second rebuild, 2026-12-24.** With that fix a build can be pointed at
another database, and the figures were built from the same commit against a second, independent
rebuild of it (a full pipeline run from scratch). Compared with the build against the published
database:

- every PNG is identical, and every PDF once its creation date is masked;
- `df_cds.csv` is identical byte for byte, so the ordered snapshot does not depend on which
  rebuild it is pulled from;
- five data objects and `Source_data_Figure_1D_offtargets.csv` hold the same content in another
  order (issue 52);
- `manifest.json` does not reproduce. It records the size of the compressed raw answer
  (`raw_rds_bytes`: 872,194 here, 872,190 there), which follows that order, and the field is
  inside the checksum the oracle pins.

So the cost stated below is right for `df_cds.csv` and wrong for `manifest.json`: its checksum
holds for the present published database and changes with the next one, with nothing of
substance changed (issue 57).

**The build stops at a step that fails.** `figures/run_all_figures.R` used to carry on: an
error inside a notebook was written into a temporary file and the next chunk ran, a script
that died was followed by the next one, and the run ended with "Done." and status 0. Over a
work tree that already held panel files, the composites were then drawn from the old ones, with
new dates. That is the regeneration this record asks for, so the driver now stops
(`tests/unit/test_figure_build_stops.py`, which needs R and so does not run in the
`offline-tests` check). A full build with it writes the same files as before. One cached list is still reused whenever its file exists, whatever `REGEN` says
(`nonsense_rescue_894_ids.rds`), so the regeneration starts from an empty work tree
(decision 0022 has the steps).

## Carried out on 2026-12-24

The figures in `Output/` were regenerated from the published database, in the order decision
0022 gives. The files they replace are in `Archive/superseded_pre-0020/`. The table behind
Figure 2E now reads 889, 638, 425, 246, 131 and 92.

## What changes in the frozen record

| Artifact | Published | Now |
|---|---|---|
| `df_cds.csv` | `83c86137163c400c8686eddb76f4dbd8316d942002a3f19b1a0c8692c6690708` | `67de0046bac156978b60e75dfad8e44b8d0d184fefdee275f3a618044b2b62bb` |
| `manifest.json` | `8461d3381d1bd112ee81ddf0e23da9f99840f486767efd9efa2b5f56a1cfc2dd` | `15464f0d27bf259c5d105444e5a75bd62158b3255f57e9c4faec1028ed8a0ce3` |

Both hold the same 9,962 variants as before. `df_cds.csv` changes in row order only. In
`manifest.json` the query's own checksum changes, because the query now names an order, and so
does the size of the compressed raw answer.

No count changes, and no query in `queries/queries.txt`.

## Cost

- Figure S1 differs from the render of September in the stacking of a few overlapping markers.
- The two checksums change once.

## Not done here

- **The May baseline is still pinned.** `artifacts.sha256` pins ten files under
  `Output/Figures_v1_2026-05-20/` (`Archive/Figures_v1_2026-05-20/` since decision 0022), the
  frozen record of the run that produced the first figures. One of them states values from before the correction: its
  `Source_data_Figure_1D_offtargets.csv` (the three variants above). The same folder holds a
  copy of the bystander table with 891, which is not pinned. They are left as the record of
  that run. Whether the oracle should pin the current source data instead is open.
- **Three other queries of the figure build name no order**, nor does the one in
  `03_build_correctable_universe.R`, and neither do the lists inside a snapshot row (a
  variant's papers, for one). `Source_data_Figure_1D_offtargets.csv` came back
  in another order from the replaced database for that reason, and can again (issue 52).
- **The manuscript** still shows the earlier Figure 2E. The tracker's manuscript milestone has
  it.

## Rejected

- **Leaving the order unstated.** The snapshot's checksum would then be reproducible only from
  the one database it was pulled from.
- **Putting the new rows back in the May order.** It reproduces the September Figure S1 exactly,
  but only by keeping the May order as data nothing else produces.
