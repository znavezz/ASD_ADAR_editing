# Decision 0024: the published figures need no web service and no file kept by hand

**Date:** 2026-12-24 · **Status:** accepted by the author on 2026-12-27, with one change (point 1) · **Decided by:** the author

The author asked on 2026-12-24 for issues 53, 54, 55 and 59 to be fixed. This record says how.

## Why

After decision 0022 two files in `Work/` could not be regenerated from anything pinned, and
some figure scripts did not fit the split between `Output/`, `Work/` and `Archive/`:

- The gnomAD supporting figure read `gnomad_af_by_class.csv`, a table kept by hand that no
  script wrote.
- The lollipop figures took protein domains from the UniProt web service: Figure 4B on every
  build, Figure S1 through a cache holding whatever the service had answered on the day it was
  filled. When the service failed for a gene, Figure S1 was written without that gene's panel
  and the build reported success.
- Scripts outside the build wrote a note into the archive, a supporting figure among the
  manuscript's, and the literature search's working files into the archive.
- One cached list ignored `REGEN`, and a checkout whose path holds a space failed every R step.

## Decision

1. **Protein domains of the published genes are a tracked table**,
   `figures/Figure_4/uniprot_domains.tsv`: one reviewed human UniProtKB entry per gene, with
   its accession and entry version, 377 features for the twenty genes of Figure S1. The three
   lollipop scripts read it through one helper, and no request is made for a gene it holds.
   **A gene the table does not hold is fetched from UniProt during the build**, one request
   for each, and the build names the gene, the entry and its version, and the command that
   pins it. The build stops only when the service has no single reviewed human entry for such
   a gene. `Figure_4/00_fetch_uniprot_domains.R` writes the table with the same request; the
   build does not run it. Figure S1 stops unless every gene has its panel.

   The second half is the author's change of 2026-12-27. As proposed, the build stopped for a
   gene outside the table. The genes drawn are taken from the data (the twenty SFARI genes
   with the most variants), so a later change to the pipeline can change the list, and a
   build that then failed was judged worse than one that asks the service for the new gene
   and says so.
2. **The gnomAD figure reads the oracle's pinned counts** (`tests/golden/oracle/counts.json`,
   the three `GnomadAF` operations). It needs no database and no input file, and its numbers
   are the ones `scripts/verify_counts.py verify` checks.
3. **A supporting figure goes to `Output/Supporting_figures/`**, so that `Output/Figures/`
   holds one file per manuscript figure without exception.
4. **Scripts outside the build write to the work tree**: the treatability table's note and
   the R object beside the correctable-universe table. The treatability table reads its
   categories by the names the bar chart writes; it could not run before. The literature
   search is the exception and is not touched (decision 0027).
5. **The cached list of nonsense-rescue ids follows `REGEN`** like every other pull, and the
   driver quotes the paths it hands to `Rscript`.

## Verified

- The table equals the cache behind the published figures for all twenty genes (lengths, and
  every feature's name and position, in order), and UniProt answered the same on 2026-12-24.
- A full build with the table: every PNG and every CSV identical byte for byte to the build
  before it, no request to a web service, and no cache file written.
- On 2026-12-27, with the helper that fetches: the twenty genes are served with no request; a
  gene outside the table is fetched with one (against a stand-in service in the tests, and
  MECP2 against UniProt itself); a gene UniProt does not know stops the build; and a refresh
  of the table from UniProt wrote it byte for byte as it is committed.
- The gnomAD figure built from the pinned counts, with an empty work tree and no database: its
  PNG and its data file are identical to the published ones.
- The treatability table script runs to the end on stand-in plot data, and the driver's tests
  run under a directory with a space in its name.
- With `REGEN=0` the cached ids are reused; by default they are pulled.

## Cost

- Twenty-two saved plot objects differ byte for byte from earlier builds: the twenty per-gene
  panels of Figure S1, the panel object of Figure 4B and `Output/Figures/Figure_S1.rds`. The
  domain rows now come from a table and not from the service's parsed answer, and R stores
  their attributes in another order. The data in the objects is the same, and the panels drawn
  from them are identical.
- A lollipop of a gene outside the table shows what UniProt answered on the day of the
  build, so two builds of such a figure can differ until the gene is pinned. The build's
  message names these genes. Such a build needs network access; the figures of the
  manuscript do not, because every gene they draw is in the table.
- On disk, once this lands: the three gnomAD files move from `Output/Figures/` to
  `Output/Supporting_figures/`, and `Work/Intermediate_tables/gnomad_af_by_class.csv` and the
  UniProt cache are no longer read (they go to `Archive/`, nothing is deleted).

## Not done here

- The literature search (`figures/Lit_Search/`) is left exactly as it was run, by the author's
  decision of 2026-12-25 (decision 0027). Its three later scripts therefore still write under
  `ASD_SOURCE`, the recovered tree, which is now the read-only archive. An earlier state of
  this change had moved those paths to the work tree; that was undone before it landed.

## Rejected

- **Stopping the build for a gene the table does not hold.** Proposed first and changed by
  the author: see point 1.
- **Asking the service for every gene on every build**, as the scripts did. The published
  figures would again depend on what the service answers on the day.
- **A checksum in `Resources/manifest.tsv` for a downloaded UniProt file.** The inputs under
  `Resources/` are large and untracked; this table is 383 lines, and tracking it pins it more
  simply than a checksum does.
- **Keeping the cache and writing it from a pinned step.** It would still be a file in the
  work tree that a build needs, which is what decision 0022 set out to remove.
