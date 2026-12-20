# TODO

Open work only, newest first. Reasoning lives in `docs/decisions/` and `docs/provenance.md`;
this file is the list of what is not yet done. Each item names what "done" means.

<!-- Paper gate, 2026-12-20. Reasoning: docs/decisions/0015-paper-gate.md -->

- [ ] **Turn the gate on.** The workflows and rules are on `feature/paper-gate`; they judge
      nothing until they are on `main` and `main` is protected.
      *Blocked on*: the author merging `fix/deterministic-export` and then `feature/paper-gate`.
      *Done when*: `main` refuses direct pushes and requires the checks `guard` and
      `offline-tests`, and a test pull request that edits `counts.json` is rejected.

- [ ] **Rebuild the figures inside `compare_run.sh`.** The figure scripts name the published
      database's port, so a rebuilt database cannot be drawn from. Until then
      `post_status.sh` refuses a commit that changes `figures/` unless told how they were
      verified.
      *Blocked on*: `fix/figures-cleanup` (one endpoint in `figures/_paths.R`).
      *Done when*: the compare step builds the figures from the run's database and checks the
      figure source-data checksums in `tests/golden/oracle/artifacts.sha256`.

- [ ] **Remove the verification folder outside the repository** once nothing needs it. Its
      scripts are now in `scripts/verify/`; it still holds the run directories that
      decisions 0009 to 0014 cite, and three throwaway stacks are running from it.
      *Blocked on*: the author deciding whether those run directories are kept as evidence.
      *Done when*: the stacks are stopped, the folder is gone or archived, and no document
      points into it.

<!-- Structural inventory, 2026-11-09. Evidence and reasoning: docs/decisions/0005-structural-inventory.md -->

- [ ] **Nothing verifies that re-running the pipeline reproduces the published data.**
      The oracle reads the populated database, `tests/golden/test_cds_subsample.py` asserts
      properties of a committed file, and `tests/unit/test_stage_imports.py` compares import
      bindings. None of them invokes a stage, so a refactor that would write different values
      on the next run passes everything. This is what makes `perf/phase2-server-side-transform`
      hard to land: its GTEx fold is proved invariant by `test_gtex_common.py`, its CADD switch
      rests on a one-off off-repository comparison of 281,812 values, and its rewritten phase 2
      ingest, the largest change, has neither.
      *Blocked on*: `asd_adar_postgres_test` will not start (`PANIC: could not locate a valid
      checkpoint record`), so there is no scratch database to rebuild into. The data directory
      is on shared `/private8`, so sweep every host for a container holding it before moving
      anything.
      *Done when*: phases 1-3 run from a clean scratch stack on merged code and the oracle,
      run against that database rather than the published one, reports all 18 operations and the
      derived statistics unchanged.

- [ ] **Three branches each hold part of the verification story and none is merged.**
      `main` has neither decision 0004 nor the verifier code that checks the bystander
      statistics (both on `feature/verify-bystander-stats`), and neither the restructured
      phase 2 nor its tests (on `perf/phase2-server-side-transform`). Anyone reading `main`
      sees an incomplete oracle, and `docs/decisions/0005` has to describe branches rather
      than a state. This is the coherence problem, more than the figure tree is.
      Verified 2026-11-12 that they merge cleanly: two conflicts, both in additive files,
      131 tests pass and all 18 oracle operations plus 17 artifact checksums agree. That shows
      the published state is intact, **not** that a re-run would reproduce it: the oracle reads
      the database that is already populated. `feature/verify-bystander-stats` and
      `feature/structural-inventory` change no file under `pipeline/`, so neither can alter what
      a run writes and both are safe to land on this evidence alone.
      `perf/phase2-server-side-transform` changes five, but only one of them can change
      behaviour: `phase1_preprocess.py` is identical once comments are stripped (its diff
      repairs a comment `main` carries twice, mis-indented) and `offline_vep.py` differs by one
      line's indentation with an identical AST. The risk is `phase2_db.py` plus the two new
      modules it calls, and it needs the item below first.
      Resolutions in `docs/decisions/0005`.
      *Done when*: the three branches are landed or explicitly abandoned, and
      `docs/decisions/` describes one tree.

- [ ] **Pin decision 0004's bystander statistics in the suite once its branch lands.**
      `tests/golden/test_published_counts.py` deliberately omits them, because both the
      decision and the code that checks 5.08 +/- 2.30, 1.35 +/- 1.47, 2,421 and 891 live on
      `feature/verify-bystander-stats`.
      *Done when*: those five values are asserted by a collected test, not only by a
      hand-run `verify_counts.py`.

- [ ] **Em-dashes remain in the figure scripts, `queries/queries.txt` and
      `scripts/export_tables.py`.** `figures/README.md` is clean. The rest were left because
      they are not all in comments: Rmd `title:` fields, `cat()` strings and markdown prose
      carry them too, so `strip-emdashes.sh` across the tree would edit printed and knitted
      output rather than only comments. It needs its own change, with each string checked.
      *Done when*: `~/.claude/scripts/strip-emdashes.sh --check` is clean tree-wide and a
      figure run still produces byte-identical ggplot .rds files.

- [ ] **One root-resolution convention, not three.** `export_tables.py` is fixed, but
      `parent.parent` and `parents[2]` are both still in use and `_resolve()` is defined three times
      (`improve_guides_pipeline.py:69`, `neighbor_edits_pipeline.py:41`, `run_pipeline.py:92`).
      Keep the one distinction that is deliberate and already pinned by
      `tests/unit/test_stage_imports.py:51`: `_ROOT` is `pipeline/`, `_REPO` is the repository.
      *Done when*: every script resolves the repository root through one helper, and the test
      that pins the `_ROOT`/`_REPO` split still passes.

- [ ] **The SIFT boundary is defined once in R and hardcoded in five other places.**
      `figures/_theme.R (SIFT block)` has `SIFT_CUT`, `sift_tolerated()` and the
      `SIFT_TOLERATED_STRICT` override; only
      `figures/Figure_3/03_panel_B_missense_scatter.R` reads them. Bare `0.05` lives in
      `figures/Figure_3/00_test_queries.R:89`, `00b_test_missense_full.R:145-146`,
      `scripts/export_tables.py:140`, `pipeline/neighbor_drill/core.py:88` and
      `figures/prep/Figure_3/03_build_correctable_universe.R:97`. Setting the override today
      moves one panel's quadrants and nothing else, which is how a figure comes to disagree with
      the tables. **Can move published numbers**, so the first step is a test, not a refactor.
      *Done when*: a test asserts every threshold literal equals `SIFT_CUT`, and the override is
      either honoured everywhere or documented as applying to that one panel.

- [ ] **Two colour systems are in scope at once in six figure scripts.** `figures/_palette.R`
      (`fig_palette`, `b_fill`, `bin_gradient_spectral`) and `figures/_theme.R`
      (`fig_colors`, `mismatch_fill`, `bin_gradient`, `bin_red_pink`, `consequence_fill`) are
      both sourced by `Figure_4/01,04,05,06` and `Figures_1_2/panel_B,panels_D_E`, so two bin
      gradients differing only by variable name are simultaneously bound. The unresolved note at
      `_palette.R:30-32` about the low end of the gradient is a pending decision, not a comment.
      *Done when*: one file defines the palette, the gradient question is decided in
      `docs/decisions/`, and the rendered figures are compared before and after.

- [ ] **The Hasura endpoint has four conventions and the secret parser is copied eight times.**
      Hardcoded in three current scripts, an Rmd `params$hasura_url` default in four `prep`
      files, `Sys.getenv("ASD_HASURA_URL", ...)` in one, and `HASURA_URL`/`GRAPHQL_PORT` on the
      Python side. `.load_hasura_secret` is duplicated identically in six files with two further
      ad-hoc `sub()`/`grep()` implementations. `00_test_queries.R:26` records a port rotation
      that had to be chased by hand. `figures/_paths.R` already locates the credentials file with
      `asd_env_file()` but neither reads a secret nor names the endpoint.
      *Done when*: `_paths.R` gains `asd_hasura_url()` and a secret reader, the current-tree
      scripts use them, the default endpoint is unchanged, and a figure run still agrees with the
      oracle. The `prep` Rmd params stay as they are; `00_prep_data.rmd:55-57` records why.

- [ ] **Decide whether guide building is one implementation or two.** The Improve path was forked
      out of phase 3, so eight function pairs reimplement guide extraction, bystander finding,
      BLAT and insertion
      (`extract_guide`/`_extract_guide`, `find_bystanders`/`_find_bystanders`,
      `make_guide_obj`/`_make_guide_obj`, `run_blat_chunk`/`_run_blat_chunk`,
      `blat_all_guides`/`_blat_all_guides`, `process_variant_cpu`/`_process_variant_cpu`,
      `_pick_tc`, `_prepare_guide`/`_prepare_guide_for_insert`). They are reimplementations, not
      copies: only the phase 3 bystander finder validates its arguments, and both default
      `window_size` to 10 independently. `calculate_psl_percent_identity` is duplicated at
      `helpers.py:564` and `phase3_guides.py:187`, and decides the BLAT identity behind Figures
      2D and 2E. **Can move published numbers.** Leaving them forked is a legitimate outcome.
      *Done when*: `docs/decisions/` records the choice, and if they are merged, a phase 3 run
      reproduces every guide and bystander count.

- [ ] **Delete the duplicates that are only duplicates.** `CDS_GROUP` twice in
      `phase3_guides.py` (1166, 1542); `UPSERT_SOURCE` twice in `phase2_db.py` (335, 2093,
      identical); `BATCH_READ`/`BATCH_INSERT` twice (1220-1221, 1925-1926) alongside
      `READ_BATCH_SIZE`/`WRITE_BATCH_SIZE` (508-509); the hardcoded VEP server at
      `phase2_db.py:2718` where three other callers read `GRCH37_VEP_SERVER`; `VEP_HEADERS` five
      times; `GENETIC_CODE_3LETTER` byte-identical in `helpers.py:618` and `core.py:42`; 27 of 36
      unused imports in `run_pipeline.py`; and `asd_figure_dir(n)` in `figures/_paths.R:86`,
      which discards `n` and duplicates `asd_manuscript_dir()`. Constants only: the
      `phase2_db.py` restructuring belongs to `perf/phase2-server-side-transform`.
      *Done when*: each name is defined once, and the suite plus one oracle run still agree.


- [ ] **Rewrite the two phase 2 ingest loops as server-side SQL.** They are 3h 43m of a
      ~4h 29m stage, 83% of what is left after the GTEx and CADD fixes. Both read staging
      through Hasura, fan each variant out into ~21.4 million nested Python dicts, and POST
      them back 500 at a time; the data is already in Postgres and never needed to leave it.
      The ~660 internal GraphQL reads that page through the staging tables go the same way.
      **The read side is not touched**: `queries.txt`, the oracle, `verify_counts.py` and the
      R figures all read through Hasura and cannot tell how a row was written.
      *Done when*: phases 1-3 run from a clean scratch DB and all 18 oracle operations agree.

- [ ] **Delete the GTEx joblib cache.** It exists because the matrix read used to cost six
      hours; since 441f023 the fold is ~5 minutes, so the cache now saves 1.9% of the stage
      and costs three things: a 47.7 MB file in `DB_DIR` (the fourth instance of the `DB_DIR`
      overloading bug, which this closes), the `ensg_fingerprint` machinery added to guard it,
      and the hazard that machinery guards against - a cache built for another variant set
      returns nothing for genes it does not hold, which reads as "not expressed" rather than
      as a miss.
      *Done when*: `cache_file`, `ensg_fingerprint` and the `joblib` import are gone from
      `phase2_db.py`, the fingerprint test is removed with them, and a phase 2 run still
      produces 1,506,006 `gene_expressions` rows.

- [ ] **Add LOEUF and gnomAD-derived constraint for the reviewer's gene-constraint analysis.**
      pLI and LoFtool are already present but come from ExAC r0.3 (March 2016) via VEP's
      plugin, are keyed by gene symbol, and are attached to *variants* (221,269 and 189,003 of
      them) rather than to genes. LOEUF is absent entirely and VEP does not supply it. One
      download fixes all of it: `gnomad.v2.1.1.lof_metrics.by_gene.txt.bgz`, which carries
      LOEUF (`oe_lof_upper`), gnomAD pLI and o/e with its confidence interval, keyed on ENSG.
      *Done when*: the file is in `Resources/manifest.tsv` with a checksum, the scores link to
      `genes` rather than `variants`, and the existing ExAC pLI is left untouched so no
      published number moves.

- [ ] **Restructure `Output/` so a clone shows only publication deliverables.** It is 889 MB
      and entirely gitignored, mixing the five figures and Supp Tables S1-S3 with 450 MB of
      working artifacts (the clean VCF, `VEP/`, `improve_guides/`, `neighbor_drill/`, logs) and
      two superseded trees. Needs a `WORK_DIR` beside `OUTPUT_DIR`, threaded through
      `run_pipeline.py`'s path block and `stage_globals`, `figures/_paths.R`, and both `.env`
      files. `Output/source/` (381 MB) and `Output/Figures_v1_2026-05-20/` are the only copies
      on disk of the figure acceptance baseline and the superseded fork's source data: move
      them to the archive, do not delete.
      *Done when*: `Output/` holds only figures and supplementary tables, and a full run
      reproduces every oracle count with the new paths.

- [ ] **VEP refuses to overwrite its stats file**, so re-running phase 1 without a full reset
      fails with a message that does not name the cause.
      *Done when*: the stage clears the stats file first or passes `--force_overwrite`, and a
      second phase 1 run on a populated tree succeeds.

- [ ] **Two bystander means are still outside the oracle.** 5.08 +/- 2.3 and 1.35 +/- 1.47 need
      a mean of a per-variant count, which the schema cannot express: `bystander_codon` is a
      flat view with no relationship back to `variants`. The verifier already reads `avg` and
      `stddev` (53fc473), so only the projection is missing.
      *Done when*: a per-variant bystander-count view is tracked in Hasura and both means are
      `# expect:` annotations that `verify_counts.py verify` checks.

- [ ] **Bystander CADD still comes from the REST API, while variant CADD comes from the local
      file.** `phase2_db.py:2448` was switched to `cadd_local.tabix_runner()` on 2026-09-19 and
      all 281,812 values agreed exactly with the previous REST run, so the Methods claim is
      correct for the variant table. But `phase3_guides.py:444` still POSTs to
      `grch37.rest.ensembl.org/vep/human/region?CADD=1`, so the bystander scores are fetched from
      an endpoint that reports no version. The two halves of the same analysis now use different
      sources.
      *Done when*: phase 3 reads the same checksummed local file, and a spot-check confirms the
      bystander CADD values are unchanged.

- [ ] **`phase2_db.py`'s module docstring is stale.** Lines 10-11 still say "CADD from the
      Ensembl REST API (`?CADD=1`), which is why this stage needs network access", which the code
      at line 2448 contradicts. Fix the docstring, and re-check whether the stage still needs
      network access at all.

- [ ] **Pin the VEP Docker image.** It is invoked untagged, and this has already broken a rebuild:
      `Output_test_run.log` (2026-09-18) ends `PIPELINE FAILED rc=1 / No cache found for
      homo_sapiens, version 116`, because Docker pulled VEP 116 against the 113 cache.
      `docs/provenance.md` names the digest to pin: `ensemblorg/ensembl-vep@sha256:f864f0a9...`.
      *Done when* a clean rebuild runs end to end.

- [ ] **Pin the BLAT binary as a declared, checksummed dependency.** `$BLAT_PATH` points outside
      the repo. Note that `/private/apps/bin/blat` is broken and exits silently without output;
      the working binary is
      `/private/common/Software/UCSCTools/211014/linux.x86_64/blat/blat` (v37x1).

- [ ] **Pin R packages.** No `renv.lock`, so figures are not reproducible cold.

- [ ] **Record the ClinVar release in the Methods.** Pathogenicity claims are made against
      release 202306, the snapshot frozen in the Ensembl 113 cache, which the manuscript does not
      state. Flagged in `docs/provenance.md` as worth adding.

- [ ] **Decide whether the gnomAD panel becomes a manuscript figure.** It is complete, verified
      against the oracle, and has a written legend plus two pre-drafted Methods sentences in
      `figures/Figure_gnomAD/FIGURE_LEGEND.md`, but it is not wired into
      `figures/run_all_figures.R` and is tagged `[SUPPORTING]`, not published.

- [ ] **Gene constraint (gnomAD LOEUF and pLI).** Not done. One file, one join on gene. This is
      the specific omission named in the Molecular Autism decision letter, alongside allele
      frequency, which is done.

- [ ] **Remove `pipeline/neighbor_drill/populate_now.py`**, which self-describes as a
      "THROWAWAY backfill (delete later)" and is still in the tree.
