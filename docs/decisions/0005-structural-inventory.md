# Decision 0005: the structure is inventoried now and fixed in sequence, not refactored wholesale

**Date:** 2026-11-09 · **Status:** active · **Decided by:** the author

## Decision

The repository gets a recorded inventory of its structural problems, and they are fixed in
risk order over separate branches. It does not get a whole-codebase refactor.

The inventory below was produced by applying a method for untangling a codebase, with its
problem taxonomy (hidden links, needless links, surplus, special cases), and stopping at its
step 3. Steps
4 and 5, which fix everything on the list and repeat until nothing is left, were rejected.

## Why not the refactor

This repository exists so that published numbers can be reproduced. A refactor's completion
test is "intended behaviour is the same as when you started", and here that means re-running
phases 1-3 against a scratch database and agreeing with all 18 oracle operations: roughly
four and a half hours, against an external VEP image that has already changed under us once
(see `docs/provenance.md` and the image pin). Behaviour preservation cannot be checked cheaply
enough to justify changing everything at once.

The same reasoning sets the order of the fixes. Each one below is marked for whether it can
move a number the manuscript reports. The ones that cannot are ordinary work. The ones that
can are not done without a verified before-and-after.

Two further parts of that method were declined outright. Deleting "tests that cannot fail" is
wrong here: `tests/golden/oracle/` is the audit trail, and a test that passes whatever the code
does may still be the record of a value. Deleting comments that restate the implementation is
wrong where the comment records a convention, as `figures/ver1/_helpers.R:116-124` does for the
SIFT boundary.

## What this inventory does not cover

Three branches hold parts of this work and none of them is merged, which is itself the
largest coherence problem the repository has. `main` is the base. `feature/verify-bystander-stats`
carries decision 0004 and the verifier code that checks the bystander statistics, so references
to decision 0004 below describe that branch, not this one. And:

`perf/phase2-server-side-transform` is unmerged and carries seven commits, a `TODO.md`, and a
heavy restructuring of `pipeline/phase2_db.py`. Everything already on that branch's TODO is
excluded here rather than re-reported: the throwaway backfill script, the `DB_DIR` overloading,
the stale phase 2 docstring, the split CADD source, the VEP stats overwrite, the BLAT pin and
the missing `renv.lock`. No fix below restructures `phase2_db.py`, because that branch does.

`figures/ver1/` was described as an archive when this inventory was commissioned. It is not;
see problem 5. Nothing here proposes changing it, but its status needs recording before anyone
acts on the archive assumption.

**Paths below are as of 2026-11-09.** On 2026-11-23 `figures/ver1/` was renamed `figures/prep/`, `ver1/_helpers.R` and `_palette.R` had already been merged into `figures/_theme.R`, and the six figure scripts lost their `_ver2` suffix. The record is left as written.

## The fixes, each above the problems it solves

### Fix 1. Cover every entry point the README names, and resolve the root one way

*Cannot move a published number. Do first: one of these problems is live breakage.*

`tests/unit/test_entry_points.py` exists for exactly this failure mode, and its own docstring
says why: a documented entry point that nothing invokes stays broken while the suite passes. It
covers `run_pipeline.py` and `reset_db.sh`. It does not cover the third script the README names,
which is the broken one.

- `scripts/export_tables.py:62` sets `PROJECT_ROOT` to `Path(__file__).resolve().parent`, which
  is `scripts/`, not the repository root. Line 70 therefore looks for `scripts/.env`, does not
  find it, and raises `RuntimeError: Could not find .env file` at import. The script cannot run.
  It is the sole producer of `Output/TableS1_Fixable_variants.csv`, `TableS2_Rescue_variants.csv`
  and `TableS3_Missense_optimization_variants.csv`: three of the seventeen artifacts checksummed
  by `scripts/verify_counts.py:54`, and the source of every statistic decision 0004 verifies.
  The oracle guards artifacts that the committed code cannot regenerate.
- `scripts/export_tables.py:562` defaults `--out-dir` to `scripts/Output` for the same reason.
- `README.md:16` lists `export_tables.py` among "the things you run".
- Four conventions resolve the repository root: `parent` (`export_tables.py:62`), `parent.parent`
  (`run_pipeline.py:30,90`, `build_fixtures.py:28`, `cut_subsample.py:28`, `verify_counts.py:38`,
  `improve_guides_pipeline.py:38`, `neighbor_edits_pipeline.py:25`, `populate_now.py:18`) and
  `parents[2]` (`improve_guides_pipeline.py:66`, `neighbor_edits_pipeline.py:38`, and the tests).
  `tests/unit/test_stage_imports.py:51` already pins the one distinction that is deliberate,
  `_ROOT` being `pipeline/` while `_REPO` is the repository; the rest is drift.
- `_resolve()` is defined twice, at `improve_guides_pipeline.py:69` and
  `neighbor_edits_pipeline.py:41`, and a third time as `resolve()` at `run_pipeline.py:92`.

### Fix 2. Point `testpaths` at a directory that exists

*Cannot move a published number. Do first: four test classes have never run.*

- `pytest.ini` sets `testpaths = tests neighbor_drill`. There is no `neighbor_drill/` at the
  repository root; it is `pipeline/neighbor_drill/`. pytest silently ignores the missing path.
- `pipeline/neighbor_drill/test_neighbor_drill.py` is therefore never collected: 186 lines and
  four classes (`TestEnumeration`, `TestHgvs`, `TestSelection`, `TestTranslate`) covering
  `enumerate_neighbor_edits`, `build_edit_hgvs`, `evaluate_options` and `translate`, which are
  the neighbor-edit core behind the Improve analysis. `pytest --collect-only` reports 55 tests
  across four files, none of them this one.
- It is also the only test file outside `tests/`, and the only one written against `unittest`.

### Fix 3. Give the SIFT boundary one definition that both languages read

*Can move published numbers. Not done without a verified before-and-after. The safe first step
is a test asserting the literals agree, not a refactor.*

Decision 0002 was reversed, and the operative convention is the one the code ran. The R tree
implements it carefully and overridably; nothing else reads that implementation.

- `figures/ver1/_helpers.R:126-141` defines `SIFT_CUT`, `sift_tolerated()`, `sift_labels()` and
  the `SIFT_TOLERATED_STRICT` override, with the reasoning for the boundary at lines 116-124.
- Exactly one script uses it: `figures/Figure_3/03_panel_B_missense_scatter.R:32,56,57,80,82`.
- Five places hardcode the same threshold instead: `figures/Figure_3/00_test_queries.R:89`
  (`value: {_lt: 0.05}`), `figures/Figure_3/00b_test_missense_full.R:145-146`,
  `scripts/export_tables.py:140` (`_lt: 0.05`), `pipeline/neighbor_drill/core.py:88`
  (`benign_cutoff: float = 0.05`) and
  `figures/ver1/Figure_3/03_build_correctable_universe.R:97`.
- The consequence is specific: setting `SIFT_TOLERATED_STRICT=TRUE` moves one panel's quadrant
  counts and leaves every query count, the exported supplementary tables and the pipeline's own
  scorer on the old convention. The override reads as project-wide and is not.

### Fix 4. One palette, and one named home for the plotting theme

*Can change a figure's appearance. Check rendered output before and after.*

- Two colour systems are in scope simultaneously in six scripts. `figures/_palette.R` defines
  `fig_palette`, `b_fill` and `bin_gradient_spectral`; `figures/ver1/_helpers.R:9-63` defines
  `fig_colors`, `mismatch_fill`, `bin_gradient`, `bin_red_pink` and `consequence_fill`.
- `figures/Figure_4/01,04,05,06` and `figures/Figures_1_2/panel_B,panels_D_E` source both, so
  `bin_gradient` and `bin_gradient_spectral` are both bound and which one a panel uses depends
  on the variable name it happens to reference.
- `figures/_palette.R:30-32` carries an unresolved note from 2026-07-08 that the low end of the
  gradient reads wrong and may be reshuffled, which is a pending decision, not a comment.

### Fix 5. Record what `figures/ver1/` actually is, and finish `_paths.R`

*Documentation and a helper. Cannot move a number if the endpoint default is unchanged.*

- `figures/ver1/` is a live dependency of the current figure build, not an archive.
  `figures/run_all_figures.R:66` runs `ver1/00_prep_data.rmd` as the bootstrap that pulls the
  master variant table, noting "a fresh clone must run this first". Lines 76-79 and 87 run five
  more `ver1/` files as published panels, and lines 74-75 state that two of them "come from the
  earlier tree, which has no later replacement for them".
- `figures/ver1/_helpers.R` is sourced by fourteen files, eight of them outside `ver1/`, and
  supplies `theme_publication` and `save_panel` to every current figure including
  `Figure_gnomAD`. A directory named for a superseded version holds the project's shared theme.
- `figures/ver1/Figure_3/03_build_correctable_universe.R` is the only `ver1/` file nothing
  references. It is also the only one that would be safe to move to the archive repository.
- The Hasura endpoint has four conventions. Hardcoded at `figures/Figure_3/00_test_queries.R:25`,
  `figures/Figure_3/00b_test_missense_full.R:20` and `figures/Figure_4/01_treatability_bar_ver2.R:55`;
  an Rmd `params$hasura_url` with a hardcoded YAML default in four `ver1/` files;
  `Sys.getenv("ASD_HASURA_URL", ...)` at `figures/ver1/Figure_3/03_build_correctable_universe.R:36`;
  and on the Python side `os.environ["HASURA_URL"]` (`scripts/run_pipeline.py:138`) and
  `GRAPHQL_PORT` (`scripts/verify_counts.py:282`). `00_test_queries.R:26` records a previous
  rotation of that port, so this has already had to be chased by hand once.
- `.load_hasura_secret` is copied identically into six files (`figures/Figure_3/00_test_queries.R:32`,
  `figures/Figure_3/00b_test_missense_full.R:23`, `figures/ver1/00_prep_data.rmd:58`,
  `figures/ver1/Figure_1/00_panel_A_funnel.rmd:78`, `figures/ver1/Figure_1/03_panel_D_offtargets.rmd:73`,
  `figures/ver1/Figure_3/00_panel_brain_heatmap.rmd:78`), and two further ad-hoc implementations
  parse the same line with `sub()`/`grep()` at `figures/Figure_4/01_treatability_bar_ver2.R:53-54`
  and `figures/ver1/Figure_3/03_build_correctable_universe.R:33-34`.
- `figures/_paths.R` is the place both belong. It already provides `asd_env_file()` to locate the
  credentials file but nothing to read a secret out of it and nothing that names the endpoint.
  The note at `_paths.R:19-20`, that the three-line preamble is repeated because there is nowhere
  to factor it to, does not apply to either of these.

### Fix 6. Decide whether guide building is one implementation or two

*Can move published numbers. The largest item here, and the one most likely to be left alone
deliberately. Record the decision either way.*

The Improve path was forked out of phase 3 rather than shared with it, so the guide, bystander
and BLAT logic exists twice, as independent reimplementations that can drift apart silently.

- Eight function pairs: `extract_guide`/`_extract_guide` (`improve_guides_pipeline.py:75`,
  `phase3_guides.py:218`), `find_bystanders`/`_find_bystanders` (91, 268),
  `make_guide_obj`/`_make_guide_obj` (110, 482), `run_blat_chunk`/`_run_blat_chunk` (151, 889),
  `blat_all_guides`/`_blat_all_guides` (170, 919),
  `process_variant_cpu`/`_process_variant_cpu` (116, 570), `_pick_tc`/`_pick_tc` (224, 538) and
  `_prepare_guide`/`_prepare_guide_for_insert` (279, 1051).
- They are reimplementations, not copies. `find_bystanders` and `_find_bystanders` compute the
  same offsets and the same `has_u_before`/`has_u_after` flags, but only the phase 3 copy
  validates its arguments and raises. Both default `window_size` to 10 independently.
- `calculate_psl_percent_identity` is duplicated at `pipeline/helpers.py:564` and
  `pipeline/phase3_guides.py:187`, identical apart from whitespace. It decides the BLAT identity
  of every off-target hit, which Figure 2D and 2E report.
- `IDENTITY_THRESHOLDS = [100, 95, 90, 85]` at `phase3_guides.py:886` and
  `improve_guides_pipeline.py:57`; `BLAT_CHUNK_SIZE = 500` at `phase3_guides.py:878` and
  `improve_guides_pipeline.py:56`.
- Each file carries its own insert mutations: `INSERT_GUIDES` and `INSERT_BYSTANDERS` in
  `improve_guides_pipeline.py:265,272`, `INSERT_GUIDES` plus `INSERT_GUIDES_MUTATION` and
  `INSERT_BYSTANDERS_MUTATION` in `phase3_guides.py:335,1015,1034`.

### Fix 7. Delete the duplicates that are only duplicates

*Cannot move a published number: every pair below is identical, or differs only in shape.*

- `pipeline/phase3_guides.py:1166` and `:1542` both define `CDS_GROUP` to the same seven-element
  list. The second redefinition is used only by `run_and_print` at `:1545`.
- `pipeline/phase2_db.py` defines `UPSERT_SOURCE` at `:335` and again, identically, at `:2093`;
  `BATCH_READ`/`BATCH_INSERT` at `:1220-1221` and again at `:1925-1926`; and
  `READ_BATCH_SIZE`/`WRITE_BATCH_SIZE` at `:508-509`. Four batch-size conventions in one file.
  Leave the restructuring to `perf/phase2-server-side-transform`; this is only the constants.
- `pipeline/phase2_db.py:2718` hardcodes `"https://grch37.rest.ensembl.org"` while `:2450`,
  `pipeline/phase3_guides.py:50` and `improve_guides_pipeline.py:311` all read
  `os.environ["GRCH37_VEP_SERVER"]`. Changing the environment variable leaves one caller behind.
- `VEP_HEADERS` is spelled out five times: `helpers.py:645`, `phase2_db.py:2452`, `:2721`,
  `phase3_guides.py:52`, `improve_guides_pipeline.py:53`.
- `GENETIC_CODE_3LETTER` is byte-identical at `pipeline/helpers.py:618` and
  `pipeline/neighbor_drill/core.py:42`. `GENETIC_CODE` at `helpers.py:599` (RNA keys, one-letter
  values) and `phase2_db.py:999` (DNA keys, dict values) are two shapes of the same table, so a
  correction to one would have to be made twice, in two spellings.
- `scripts/run_pipeline.py` has 27 unused module-level imports of 36, including seaborn,
  matplotlib, joblib, Bio.Seq, pyfaidx, tqdm, tempfile and `multiprocessing.Pool`. It is a
  `runpy` driver and needs almost none of them; they are what is left of the stages having once
  inherited the runner's scope, which `tests/unit/test_stage_imports.py` documents.
- Four vocabularies for a missing value: `helpers.normalize_missing`,
  `phase2_db.safe_str`/`safe_float`, `export_tables._fmt`/`_num`/`_nullify`/`NULL`, and
  `allele_freq_common._NULL_TOKENS`. Worth one note given that a missing gnomAD allele frequency
  is a category in this dataset and not an absence.
- `figures/_paths.R:86` defines `asd_figure_dir <- function(n) asd_out_dir("Figures")`, which
  discards `n` and is identical to `asd_manuscript_dir()` at `:145`. Six call sites pass a figure
  number, and two of them contradict their own location:
  `figures/Figure_3/03_panel_B_missense_scatter.R:23` passes 2 and
  `figures/Figure_4/05_supp_all_lollipops_ver2.R:38` passes 3. The argument looks like it selects
  a directory, so the mismatches are invisible.

## Special cases

Recorded because the taxonomy asks for them, and because each is a requirement the design never
accounted for rather than a defect to fix one by one.

- `pipeline/phase2_db.py:1929`, `START_FROM_ID = 0  # Set to last processed ID to resume`, with
  `:2057` logging the value to paste back in. Resuming a nine-hour stage is a manual protocol
  carried out by editing the source.
- `pipeline/phase3_guides.py:653`, `VERBOSE = True  # Set to False to suppress all progress bars`.
- `figures/_paths.R:128-133`, `asd_panel()`, which falls back to a recovered artifact when no
  local regeneration exists and announces it. This is a special case that should stay: it exists
  because the migration is genuinely incremental, and it says so out loud.
- `figures/_paths.R:63-71`, `asd_env_file()` trying `.env.local` then `.env` because the repository
  has used both names. The special case goes when the names do.

## What was verified rather than read

Done after the first draft of this inventory, read-only against the live published database.

- All 41 (now 42) `# expect` annotations in `queries/queries.txt` agree with the published
  database: `scripts/verify_counts.py verify` exits 0.
- One of those annotations was never being checked. `# expect: 4644` sat three lines above
  `query DistinctSubjects_AnyEditingClass {` instead of inside it, and the parser binds only
  annotations found within a query block. The count was correct, so nothing surfaced it. Moved
  inside the block, and `tests/golden/test_published_counts.py` now fails if any annotation is
  orphaned again.
- Problem 1 is confirmed and fixed. With `PROJECT_ROOT` corrected to the repository root,
  `scripts/export_tables.py` regenerates TableS1, TableS2 and TableS3 **byte-identical** to the
  published artifacts, matching all three committed checksums. The script was correct in its
  original location; the two-repo split moved it one level deeper without changing the parent
  count. The artifacts on disk date from 2026-07-28, six weeks before the script was committed
  to this layout on 2026-09-06, which is why their checksums kept matching.
- Problem 2 is confirmed and fixed. The 16 tests in `pipeline/neighbor_drill/test_neighbor_drill.py`
  all pass; they had simply never been collected. The suite goes from 55 tests to 78.
- The fork in problem 6 is behaviourally identical on valid input. `find_bystanders` and
  `_find_bystanders` were compared on 200,000 random cases (lengths 1-40, every strand value,
  window sizes 0-20, including lowercase and N bases) with zero mismatches. They diverge only on
  invalid input: for an out-of-range `variant_idx` the phase 3 copy raises, while the Improve
  copy silently returns a wrong answer, including negative-index results for `variant_idx = -1`.
  Unifying them would therefore fix a latent bug rather than risk a number.

## The three branches merge cleanly, and no number moves

Checked on 2026-11-12 in a throwaway worktree, merging into `main` in the order
`feature/verify-bystander-stats`, `feature/structural-inventory`, `perf/phase2-server-side-transform`.

**Correction, same day.** The first version of this section argued that "a merge changes code,
not data", so no published number could move. That is true of the artifacts already on disk and
false as a safety argument. The data is a *product* of the code: the repository exists so that
phases 1-3 can rebuild the database, so code that would write something different on the next
run has broken reproducibility even while today's numbers sit untouched. The oracle does not
detect that, because it reads the database that is already populated. It confirms the published
state is intact; it says nothing about what a re-run would produce.

What the evidence below therefore covers: the merge is clean, the suite passes, and the
published artifacts and database are unchanged. What it does not cover: whether merged code
re-running the pipeline would reproduce them.

That gap narrows to exactly one branch. `feature/verify-bystander-stats` and
`feature/structural-inventory` change no file under `pipeline/` at all, so neither can alter
what a run writes. `perf/phase2-server-side-transform` changes five, at 411 insertions and 215
deletions, and is the only branch whose merge carries re-run risk.

Narrowing it further, by comparing parsed code rather than text across the two branches: of
the five files `perf/` touches under `pipeline/`, only one can change behaviour.
`phase1_preprocess.py` is byte-identical once comments are stripped, and its diff only repairs
a comment block that `main` carries twice over, mis-indented. `offline_vep.py` differs by the
indentation of a single line and parses to an identical AST. `cadd_local.py` and
`gtex_common.py` are new modules. So the re-run risk on all three branches reduces to
`pipeline/phase2_db.py`, which goes from 2,357 to 2,263 code lines, together with the two new
modules it calls.

Nothing in the repository verifies re-run equivalence today. `tests/golden/test_cds_subsample.py`
asserts intrinsic properties of a committed file and never invokes a stage;
`tests/unit/test_stage_imports.py` compares import bindings. There is no end-to-end test, which
is why this had to be argued rather than measured.

- Two conflicts, both in files that only ever gain content. `TODO.md` (add/add), resolved by
  taking this branch's version, which was built as a verified superset of the one on `perf/`.
  `tests/unit/test_oracle_parser.py` (content), where the bystander tests and the decimal and
  non-count-aggregate tests collide; the two sides share no name, so both are kept.
  `scripts/verify_counts.py` and `queries/queries.txt` auto-merged.
- 131 tests pass on the merged tree, from four separate test files that did not previously
  coexist. The suite rises from 55 before this branch to 132 collected.
- All 18 oracle operations agree, and so do all 17 artifact checksums. The merged tree reports
  exactly the published numbers, including the three queries `perf/` adds
  (`TreatableVariants_NoOffTarget` 1,923, `ClinVar_Pathogenic_SFARI1` 606 and 138,
  `CHD8_Breakdown` 156, 35 and 40).

Landing it is a separate decision and is not done here, because it is a merge to `main`, and
because of the re-run gap above the two branches that touch no pipeline file stand on different
evidence from `perf/`.

`perf/` argues its own equivalence per mechanism, which is the right shape of argument but is
not an end-to-end reproduction. `tests/unit/test_gtex_common.py` is the strongest of the three:
mean and median run across the columns of one row, so reading the matrix in chunks of genes
cannot change them, and the test states the invariant rather than sampling it.
`tests/unit/test_cadd_local.py` records that all 281,812 CADD values from the local file agreed
exactly with the previous REST run and that the file's MD5 matches the one the Methods cites,
but that comparison was made once, off-repository, and cannot be re-derived from the test. The
rewritten phase 2 ingest, which is the largest change on the branch, carries no equivalence
evidence of either kind.

Settling it needs phases 1-3 run against the scratch stack and the oracle run against *that*
database. That is blocked: `asd_adar_postgres_test` will not start, with
`PANIC: could not locate a valid checkpoint record`, so its data directory is damaged. It is on
shared storage, so a container on another host may hold the same directory and must be swept
for before anything is moved.

## Two defects this exposed in the suite itself

Both are fixed on this branch.

- `addopts` carried no marker filter, so the `integration` and `full` markers were opt-in only
  in their own descriptions. A plain `pytest` ran the oracle against the live database for
  several minutes. `addopts` now excludes them, and a command-line `-m integration` still
  overrides it.
- `.env` is deliberately not committed, so three tests failed in any fresh clone rather than
  skipping, which breaks the project's own "runs with one command on a fresh clone" standard.
  They now skip with a reason, and a tree with no `.env` reports three skips and no failures.

## Cost

The inventory is a point-in-time reading of `main` at 10945f2 plus this branch. Line numbers go
stale, and `perf/phase2-server-side-transform` will invalidate some of the `phase2_db.py`
references when it lands. The alternative, fixing as the problems were found, would have mixed
seven unrelated changes into one branch and put the published numbers at risk to save writing
this down.

Two sentences of this record were reworded on 2026-12-24, before publication. The decision is
unchanged.
