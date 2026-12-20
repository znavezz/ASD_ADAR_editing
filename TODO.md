# TODO

Open work only, newest first. Reasoning lives in `docs/decisions/` and `docs/provenance.md`;
this file is the list of what is not yet done. Each item names what "done" means.

## Branches from 2026-12-10, waiting for review

Each was tested by a phase 3 rebuild into a throwaway database and compared read-only with the
published database (docs/decisions/0009 describes the comparison).

- [ ] **`fix/shared-guide-bystanders`**: variants that share a guide sequence each keep their own
      bystanders (docs/decisions/0010). **Moves published numbers:** 891 -> 889, 404 -> 403,
      315 -> 314, SDs 2.30 -> 2.29 and 1.47 -> 1.46; ten rows of TableS1-S3.
      *Blocked on*: the authors accepting the corrected values. *Done when*: accepted, the
      manuscript text, `queries.txt`, `counts.json`, `DERIVED_STATS` and the checksums change
      together with 0010 as the reason, and the branch is merged.

- [ ] **`fix/deterministic-export`**: supplementary tables list bystanders 5' to 3' along the
      transcript (docs/decisions/0012). Same content; 6 rows of TableS1 and 11 of TableS2 reorder;
      the published database and two rebuilds now export byte-identical TableS1-S3.
      *Done when*: merged and `Output/TableS1-S3` regenerated with `scripts/export_tables.py`.

- [ ] **`feature/bystander-cadd-local`** (on `feature/land-perf`): bystander CADD from the local
      file (docs/decisions/0011). No published number or table row changes; 30 bystanders Ensembl
      left blank now have a score. *Done when*: merged after `feature/land-perf`.

- [ ] **`fix/improve-transcript-fallback`**: nothing is annotated from another transcript
      (docs/decisions/0013). Both fallbacks fired 0 times; TableS3 byte-identical.
      *Done when*: merged; then `decision/guide-fork`'s test of the old fallback is updated.

- [ ] **`feature/offline-bystander-vep`** (on `feature/bystander-cadd-local`): bystanders annotated
      with the pinned offline VEP instead of Ensembl REST (docs/decisions/0014). Every count
      agrees, no table row changes, AlphaMissense identical to published (drift gone); the only
      differences are 62 codons, 30 SIFT and 30 CADD values filled where REST gave nothing.
      *Done when*: merged after `feature/bystander-cadd-local`.

- [ ] **`fix/private-paths`**: the private-path removal, split out of `docs/project-rules` so it
      can land without adding a `CLAUDE.md` to a public repository. Docs and comments only.
      *Done when*: merged. **Separately**: `/private8` paths are already on origin in 16 pushed
      branches, so merging this fixes `main` from now on but not what is published; removing them
      there needs a force-push or branch deletion, which is the authors' decision.

- [ ] **`docs/project-rules`** (stays local, 2026-12-20): the repository root now carries the same
      `CLAUDE.md` as an untracked file, excluded in `.git/info/exclude`, so sessions read the rules
      without the public repository carrying them. Nothing to merge; the branch is the record.

- [ ] **`refactor/phase2-direct-sql`** (on `feature/perf-followups`, nothing committed yet): keep all
      of phase 2's Python, replace the Hasura transport with direct SQL: plain SELECTs instead of
      ~660 paged reads, and one generic writer that does what Hasura's nested inserts do (rows per
      table, inserted in dependency order with each relationship's upsert rule).
      *Blocked on*: whether to add `psycopg2-binary` to the pinned environment or use `psql`.
      *Done when*: a rebuild matches the `feature/land-perf` database table by table on content.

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

- [ ] **Merge the two copies of guide building** into one, used by phase 3 and the Improve
      pipeline. After `fix/improve-transcript-fallback` they no longer differ in a way that can
      change a value. *Done when*: one implementation, and a phase 3 rebuild gives byte-identical
      TableS1-S3 and the same table contents.

- [ ] **Two Ensembl REST calls remain in phase 3**: the rescue SIFT query (ref -> Trp for Nonsense
      Rescue variants, which feeds the 894 count) and the Improve pipeline's bystanders. Both drift
      the same way the bystander call did. *Done when*: both are annotated offline and a rebuild
      shows what moves.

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
