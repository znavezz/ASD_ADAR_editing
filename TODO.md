# TODO

Open work only, newest first. Reasoning lives in `docs/decisions/` and `docs/provenance.md`;
this file is the list of what is not yet done. Each item names what "done" means.

<!-- Paper gate, 2026-12-20. Reasoning: docs/decisions/0015-paper-gate.md -->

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

## Branches waiting for review, with their pull requests

Each was tested by a phase 3 rebuild into a throwaway database and compared read-only with the
published database (docs/decisions/0009 describes the comparison).

- [ ] **`fix/shared-guide-bystanders`** (#18): variants that share a guide sequence each keep their own
      bystanders (docs/decisions/0010). **Moves published numbers:** 891 -> 889, 404 -> 403,
      315 -> 314, SDs 2.30 -> 2.29 and 1.47 -> 1.46; ten rows of TableS1-S3.
      *Blocked on*: the authors accepting the corrected values. *Done when*: accepted, 0010's
      Status line begins "accepted" and names each changed count, the manuscript text,
      `queries.txt`, `counts.json`, `DERIVED_STATS` and the checksums change on this branch with
      0010 as the reason, and it is merged. The gate on `feature/paper-gate` allows exactly that
      combination (label, accepted decision record, successful lab rebuild), so this is not
      blocked by the gate, only by the decision.

- [ ] **`feature/bystander-cadd-local`** (#13) (on `feature/land-perf`): bystander CADD from the local
      file (docs/decisions/0011). No published number or table row changes; 30 bystanders Ensembl
      left blank now have a score. *Done when*: merged after `feature/land-perf`.

- [ ] **`fix/improve-transcript-fallback`** (#16): nothing is annotated from another transcript
      (docs/decisions/0013). Both fallbacks fired 0 times; TableS3 byte-identical.
      *Done when*: merged; then `decision/guide-fork`'s test of the old fallback is updated.

- [ ] **`feature/offline-bystander-vep`** (#14) (on `feature/bystander-cadd-local`): bystanders annotated
      with the pinned offline VEP instead of Ensembl REST (docs/decisions/0014). Every count
      agrees, no table row changes, AlphaMissense identical to published (drift gone); the only
      differences are 62 codons, 30 SIFT and 30 CADD values filled where REST gave nothing.
      *Done when*: merged after `feature/bystander-cadd-local`.

- [ ] **`fix/private-paths`**: the private-path removal, split out of `docs/project-rules` so it
      can land without adding a `CLAUDE.md` to a public repository. Docs only, rebased onto
      `e61305c`, and `make gate` accepts it with no rebuild. One line is deliberately left out,
      the same mount name in a `docker-compose.yml` comment: that file is a rebuild input, so
      including it would make the gate demand a twelve-hour rebuild to land a comment. It rides
      along with the next branch that carries a rebuild.
      *Done when*: merged. **Separately**: `/private8` paths are already on origin in 16 pushed
      branches, so merging this fixes `main` from now on but not what is published; removing them
      there needs a force-push or branch deletion, which is the authors' decision.

- [ ] **`docs/project-rules`** (stays local, 2026-12-20): the repository root now carries the same
      `CLAUDE.md` as an untracked file, excluded in `.git/info/exclude`, so sessions read the rules
      without the public repository carrying them. Nothing to merge; the branch is the record.

- [ ] **`refactor/phase2-direct-sql`**: handed to the session that built the paper gate on
      2026-12-20, which has merged `main` into it and recorded docs/decisions/0016. Not mine; the
      driver question goes with it.

## Opened earlier

Each branch starts from `main` at `d723436` unless noted, and closes the items listed. None is
merged. Merging them is the remaining work for every item below that says "on branch".

- [ ] **`fix/figures-cleanup`** (#15): one Hasura endpoint and one secret reader (`figures/_paths.R`),
      one SIFT boundary in R (`sift_tolerated()`, `sift_gql_deleterious()`) with a test pinning
      the Python and GraphQL literals to `SIFT_CUT`, the notes file that wrote into the read-only
      `Output/source/` removed, `asd_figure_dir(n)` folded into `asd_manuscript_dir()`, figure
      em-dashes removed. *Verified*: full figure build against `main`'s, 111 files each, every
      rendered PDF, PNG and CSV identical, the 12 differing `.rds` identical in data, layers,
      labels and theme; the build now completes with no error.
      *Done when*: merged.

- [ ] **`refactor/python-cleanup`** (#17): dead genetic-code and VEP constants and an unused
      `pandarallel` start-up removed from `helpers.py`, phase 3's duplicate BLAT identity function
      and second `CDS_GROUP` removed, one `_resolve()` for `neighbor_drill`, 23 unused imports out
      of `run_pipeline.py`, `populate_now.py` deleted, em-dashes removed outside `figures/` and
      `phase2_db.py`. *Verified*: parsed-code comparison shows code changes only there; the
      removed identity function and the shared one agree on 200,000 random inputs; TableS1-S3
      regenerate byte-identical; a full rebuild from an empty database reproduces every published
      number, with only the differences docs/decisions/0009 explains (8 and 21 rows reordered).
      *Done when*: merged.

- [ ] **`chore/reproducibility-pins`** (#7): BLAT pinned in `Resources/manifest.tsv` and enforced
      before every search, `figures/R-packages.lock` (71 packages, R 4.5.3) with
      `figures/lock_r_packages.R write|check|restore`, `--force_overwrite` on phase 1's VEP call,
      decision 0004's statistics asserted by the suite. *Verified*: the BLAT check accepts the
      pinned binary and refuses another; with the pinned VEP image a second run fails without the
      flag and succeeds with it, output identical; a full rebuild with the BLAT check active
      reproduces every published number (docs/decisions/0009; 16 and 17 rows reordered).
      *Done when*: merged.

- [ ] **`feature/land-perf`** (#11) (`main` + `perf/phase2-server-side-transform`): *Verifying*: a full
      run from an empty throwaway database reproduces every published number (docs/decisions/0009):
      the oracle's 18 operations and the derived statistics agree, TableS3 is byte-identical,
      TableS1-S2 differ only in bystander order, 42 of 48 tables are identical including ids.
      *Done when*: merged.

- [ ] **`feature/perf-followups`** (#12) (on top of `feature/land-perf`): GTEx joblib cache, its
      fingerprint and the joblib import removed; `UPSERT_SOURCE` and `BATCH_READ`/`BATCH_INSERT`
      defined once; the SIFT backfill reads `GRCH37_VEP_SERVER` like every other caller.
      *Verified* (docs/decisions/0009): 1,506,006 `gene_expressions` rows, the oracle agrees.
      *Done when*: merged after `feature/land-perf`.

- [ ] **`decision/guide-fork`** (#8): docs/decisions/0007 proposes keeping the two copies of guide
      building, because the Improve copy scores a bystander with another transcript's annotation
      when the requested one is missing, where phase 3 scores it with nothing.
      `tests/unit/test_guide_fork.py` pins every agreement and every difference.
      *Done when*: the authors decide whether that fallback is intended (0007 says how to find
      out whether it fired), and the branch is merged.

- [ ] **`docs/manuscript-decisions`** (#9) (this file's branch): docs/decisions/0008 keeps the gnomAD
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

- [ ] **Add the ClinVar release to the Methods.** Deferred by the author (2026-12-20): the paper
      draft is not to be changed now. To be discussed with their colleague once the repository is
      finished. The sentence is drafted in docs/decisions/0008: the pathogenicity claims rest on
      release 202306, the snapshot in the Ensembl 113 cache, which the draft does not state.
      *Done when*: that conversation has happened and the Methods says the release, or the
      authors decide it does not need saying.

- [ ] **Gene constraint (gnomAD LOEUF and pLI).** Deferred by the author (2026-12-20): not added
      to this repository, because it is not part of the analysis the paper reports. Kept here
      because it is the omission the Molecular Autism decision letter names alongside allele
      frequency. If it is ever wanted: pLI and LoFtool are present but come from ExAC r0.3 (March
      2016) through a VEP plugin, keyed by gene symbol and attached to variants (221,269 and
      189,003 of them) rather than to genes, and LOEUF is absent; one download covers all of it,
      `gnomad.v2.1.1.lof_metrics.by_gene.txt.bgz`, keyed on ENSG. It would need a new build, since
      the published database is read-only.
      *Done when*: the authors either answer the reviewers without it or ask for it.

- [ ] **Restructure `Output/` so a clone shows only publication deliverables.** It is 889 MB and
      entirely gitignored, mixing the figures and Supp Tables S1-S3 with 450 MB of working
      artifacts and two superseded trees. Needs a `WORK_DIR` beside `OUTPUT_DIR`, threaded through
      `run_pipeline.py`'s path block and `stage_globals`, `figures/_paths.R`, and both `.env` files.
      `Output/source/` (381 MB) and `Output/Figures_v1_2026-05-20/` are the only copies on disk of
      the figure acceptance baseline and the superseded fork's source data: moving them to the
      archive is the authors' call, not a code change.
      *Done when*: `Output/` holds only figures and supplementary tables, and a full run reproduces
      every oracle count with the new paths.

- [ ] **The low end of the off-target gradient.** Deferred by the author (2026-12-20): to be
      discussed with their colleague once the repository is finished, and the published figures
      are not to change before then. `figures/_theme.R` carries a note from 2026-07-08 that the
      two greens and the pale yellow of `bin_gradient_spectral` read too close in luminance.
      *Done when*: they decide, and the note is removed either way.
