# TODO

Open work only, newest first. Reasoning lives in `docs/decisions/` and `docs/provenance.md`;
this file is the list of what is not yet done. Each item names what "done" means.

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
