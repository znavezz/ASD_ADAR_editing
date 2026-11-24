# TODO

Open work only, newest first. Reasoning lives in `docs/decisions/` and `docs/provenance.md`;
this file is the list of what is not yet done. Each item names what "done" means.

## Branches waiting for review (2026-11-24)

Each branch starts from `main` at `d723436` unless noted, and closes the items listed. None is
merged. Merging them is the remaining work for every item below that says "on branch".

- [ ] **`fix/figures-cleanup`**: one Hasura endpoint and one secret reader (`figures/_paths.R`),
      one SIFT boundary in R (`sift_tolerated()`, `sift_gql_deleterious()`) with a test pinning
      the Python and GraphQL literals to `SIFT_CUT`, the notes file that wrote into the read-only
      `Output/source/` removed, `asd_figure_dir(n)` folded into `asd_manuscript_dir()`, figure
      em-dashes removed. *Verified*: full figure build against `main`'s, 111 files each, every
      rendered PDF, PNG and CSV identical, the 12 differing `.rds` identical in data, layers,
      labels and theme; the build now completes with no error.
      *Done when*: merged.

- [ ] **`refactor/python-cleanup`**: dead genetic-code and VEP constants and an unused
      `pandarallel` start-up removed from `helpers.py`, phase 3's duplicate BLAT identity function
      and second `CDS_GROUP` removed, one `_resolve()` for `neighbor_drill`, 23 unused imports out
      of `run_pipeline.py`, `populate_now.py` deleted, em-dashes removed outside `figures/` and
      `phase2_db.py`. *Verified*: parsed-code comparison shows code changes only there; the
      removed identity function and the shared one agree on 200,000 random inputs; TableS1-S3
      regenerate byte-identical; a full rebuild from an empty database reproduces every published
      number, with only the differences docs/decisions/0009 explains (8 and 21 rows reordered).
      *Done when*: merged.

- [ ] **`chore/reproducibility-pins`**: BLAT pinned in `Resources/manifest.tsv` and enforced
      before every search, `figures/R-packages.lock` (71 packages, R 4.5.3) with
      `figures/lock_r_packages.R write|check|restore`, `--force_overwrite` on phase 1's VEP call,
      decision 0004's statistics asserted by the suite. *Verified*: the BLAT check accepts the
      pinned binary and refuses another; with the pinned VEP image a second run fails without the
      flag and succeeds with it, output identical; a full rebuild with the BLAT check active
      reproduces every published number (docs/decisions/0009; 16 and 17 rows reordered).
      *Done when*: merged.

- [ ] **`feature/land-perf`** (`main` + `perf/phase2-server-side-transform`): *Verifying*: a full
      run from an empty throwaway database reproduces every published number (docs/decisions/0009):
      the oracle's 18 operations and the derived statistics agree, TableS3 is byte-identical,
      TableS1-S2 differ only in bystander order, 42 of 48 tables are identical including ids.
      *Done when*: merged.

- [ ] **`feature/perf-followups`** (on top of `feature/land-perf`): GTEx joblib cache, its
      fingerprint and the joblib import removed; `UPSERT_SOURCE` and `BATCH_READ`/`BATCH_INSERT`
      defined once; the SIFT backfill reads `GRCH37_VEP_SERVER` like every other caller.
      *Verified* (docs/decisions/0009): 1,506,006 `gene_expressions` rows, the oracle agrees.
      *Done when*: merged after `feature/land-perf`.

- [ ] **`decision/guide-fork`**: docs/decisions/0007 proposes keeping the two copies of guide
      building, because the Improve copy scores a bystander with another transcript's annotation
      when the requested one is missing, where phase 3 scores it with nothing.
      `tests/unit/test_guide_fork.py` pins every agreement and every difference.
      *Done when*: the authors decide whether that fallback is intended (0007 says how to find
      out whether it fired), and the branch is merged.

- [ ] **`docs/manuscript-decisions`** (this file's branch): docs/decisions/0008 keeps the gnomAD
      panel as a supporting analysis and drafts the ClinVar release sentence.
      *Done when*: merged.

## Still open

- [ ] **Bystanders of variants that share a guide sequence are attached to only one of them,
      and which one varies between runs.** Guides are stored once per sequence; where two
      variants share an identical guide (repeat elements, e.g. variants 10129 and 361011), each
      has its own bystanders, but only one set survives the insert. 191 and 73 bystanders moved in
      two rebuilds (docs/decisions/0009). No published number changed in either, by luck. The
      published database has the same defect, so fixing it adds bystanders to some variants and
      can move published values: a decision for the authors, then a code change and a rebuild.
      *Done when*: every variant keeps its own bystanders, a test covers two variants on one
      guide, and the moved values are reported.

- [ ] **Bystander annotation drifts with the Ensembl REST service.** A rebuild today gives 8,627
      bystanders an AlphaMissense score that was NULL in May (identically in two runs); CADD and
      SIFT from the same calls are unchanged. Annotating bystanders with the offline, pinned VEP
      image and cache, as phase 1 already does for variants, would make them reproducible, but
      the result would differ from the published values in those 8,627 cells (none of which feeds
      a published number). Includes the CADD-source item below.
      *Done when*: phase 3 has no network dependency, or the authors decide REST stays and its
      drift is documented in `docs/provenance.md`.

- [ ] **Make the TableS1-S2 bystander order deterministic.** `export_tables.py` lists bystanders
      in database order, which follows ids, which parallel inserts do not fix, so a rebuild
      reproduces the tables' content but not their bytes (13 and 17 rows reordered). Sorting by
      position fixes it and reorders those rows in the published files once.
      *Done when*: the export sorts, the checksums are re-captured with the reason recorded, and a
      rebuild reproduces them byte for byte.

- [ ] **Bring the rebuild-verification scripts into the repository.** `new_run.sh`,
      `compare_run.sh`, `restart_phase3.sh`, `natural_diff.py` and the probes live in
      `/private8/Projects/Nave/ASD_ADAR_verify/` with machine-specific paths. Lessons built in:
      throwaway databases on local disk (four on shared storage more than doubled phase 2), BLAT
      workers sized to free memory (BLAT is CPU-bound; 16 workers left 80% of alu17 idle).
      *Done when*: they live under `scripts/`, take paths from an env file, and `make
      verify-rebuild BRANCH=...` runs one end to end.

- [ ] **Add the ClinVar release to the Methods.** The manuscript is outside this repository. The
      sentence is drafted in docs/decisions/0008.
      *Done when*: the manuscript states release 202306.

- [ ] **Bystander CADD still comes from the REST API, while variant CADD comes from the local
      file.** `phase3_guides.py` takes each bystander's CADD, SIFT, AlphaMissense, consequence
      and codons from one Ensembl REST response, so switching only CADD keeps the network call.
      Compared read-only on 2026-11-24, all 272,876 published bystanders with a genomic position
      against the local file: 272,866 identical, none whose CADD >= 25 call would flip, and 10
      that REST left without a score but the file scores (variants 128353, 237586 and 260090,
      all Direct Repair; highest local phred 13.93). So switching moves no published statistic,
      but it fills 10 blank CADD cells in TableS1, which makes it a change to a published table
      rather than a refactor. The 86,415 bystanders stored by CDS position could not be checked
      this way.
      *Decide*: accept filling those 10 cells. *Done when*: phase 3 reads CADD from the same
      checksummed file, a phase 3 run shows only those cells changed, and TableS1's checksum is
      re-captured with the reason recorded.

- [ ] **Gene constraint (gnomAD LOEUF and pLI)**, the omission the Molecular Autism decision letter
      names alongside allele frequency. pLI and LoFtool are present but come from ExAC r0.3 (March
      2016) through a VEP plugin, keyed by gene symbol and attached to *variants* (221,269 and
      189,003 of them) rather than to genes. LOEUF is absent and VEP does not supply it. One
      download covers all of it: `gnomad.v2.1.1.lof_metrics.by_gene.txt.bgz` (LOEUF as
      `oe_lof_upper`, gnomAD pLI, o/e with its confidence interval, keyed on ENSG). A new analysis,
      so it needs the authors to say how it is to be used. It cannot go into the published
      database, which is read-only; it belongs to a new build.
      *Done when*: the file is in `Resources/manifest.tsv` with a checksum, the scores link to
      `genes`, and the existing ExAC pLI is untouched so no published number moves.

- [ ] **Rewrite the two phase 2 ingest loops as server-side SQL.** They are 3h 43m of a ~4h 29m
      stage. Both read staging through Hasura, fan each variant out into ~21.4 million nested
      Python dicts, and POST them back 500 at a time. About 1,100 lines of Python transformation
      feeding some 15 tables would have to be re-expressed in SQL row for row, including the order
      in which ids are assigned, because TableS1 carries them. Speed only. Build on
      `feature/land-perf` once it is merged, since that branch rewrites the same file.
      *Done when*: phases 1-3 run from a clean scratch DB on it, and both the oracle and a
      table-by-table comparison with the `feature/land-perf` verification database agree.

- [ ] **Restructure `Output/` so a clone shows only publication deliverables.** It is 889 MB and
      entirely gitignored, mixing the figures and Supp Tables S1-S3 with 450 MB of working
      artifacts and two superseded trees. Needs a `WORK_DIR` beside `OUTPUT_DIR`, threaded through
      `run_pipeline.py`'s path block and `stage_globals`, `figures/_paths.R`, and both `.env` files.
      `Output/source/` (381 MB) and `Output/Figures_v1_2026-05-20/` are the only copies on disk of
      the figure acceptance baseline and the superseded fork's source data: moving them to the
      archive is the authors' call, not a code change.
      *Done when*: `Output/` holds only figures and supplementary tables, and a full run reproduces
      every oracle count with the new paths.

- [ ] **The low end of the off-target gradient.** `figures/_theme.R` keeps a note from 2026-07-08
      that the two greens and the pale yellow of `bin_gradient_spectral` read too close in
      luminance. Changing it changes the published figures' look, so it is the collaborators'
      decision.
      *Done when*: they decide, and the note is removed either way.
