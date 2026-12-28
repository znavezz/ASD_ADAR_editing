# Decision 0015: `main` is gated, and nothing that moves a published value passes without proof

**Date:** 2026-12-20 · **Status:** active · **Decided by:** the author

## The goal

This repository is the one home of the study. `main` must keep reproducing the manuscript: its
numbers, its supplementary tables and its figures. Until now that rested on care. Eighteen
branches were waiting to land, each verified by hand, and nothing would have stopped a later
change from quietly moving a count.

## Decision

Every change reaches `main` through a pull request, and a pull request is judged by what it
touches (`scripts/gate/check_pr.py`, tested in `tests/unit/test_paper_gate.py`):

| It touches | It may merge when |
|---|---|
| Code and inputs a run depends on: `pipeline/`, `scripts/`, `queries/`, `db/`, `figures/`, `Resources/`, the compose file, the environment files, `reset_db.sh` | the lab server rebuilt the study from that exact commit and posted `paper-gate/rebuild` = success |
| The frozen record of the manuscript's values: `tests/golden/oracle/`, `tests/data/golden/`, `queries/queries.txt`, `Resources/manifest.tsv`, `Resources/checksums/` | **all** of: the label `paper-values-change`; a decision record added in the same pull request whose Status is `accepted`; that record names every changed count with its new value, every changed query and every changed artifact; and the rebuild status is success for that commit |
| The checks themselves: `.github/`, `scripts/gate/`, `scripts/verify/`, `scripts/verify_counts.py`, `tests/golden/`, `pytest.ini`, `conftest.py`, `Makefile` | it carries the label `gate-change` |
| Anything else | the offline suite passes |

The offline suite runs on every pull request in the pinned environment.

A published count can be corrected, never dropped: removing one is always rejected. Rewording a
comment in `queries.txt` is not a change of values; editing a filter, an alias or an expected
number is. Prose (`*.md`) beside code needs no rebuild.

## Why two layers

GitHub's machines cannot rebuild the study. It needs 6 GB of inputs, the VEP image, BLAT and
about twelve hours. So the rebuild runs on the lab server and reports outward:

1. `make verify-rebuild` runs phases 1-3 of a commit into a throwaway stack.
2. `make verify-compare` judges it: TableS1-S3 exported from the rebuilt database must match the
   checksums committed in that commit, and the oracle must agree. It writes `verdict.json`.
3. `make verify-post` posts the commit status, and only for a passed run of exactly that commit.
   A later commit that differs in nothing a rebuild depends on can inherit it
   (`post_status.sh --same-as`), which the script checks rather than trusts.

Because the expected values are read from the commit under test, a correction passes only when a
rebuild from that commit produces exactly the new values. A number cannot be edited into
agreement: the edit and the code that produces it are proven together or not at all.

## How it is protected from the change it judges

The guard workflow runs on `pull_request_target`: GitHub takes the workflow file and
`check_pr.py` from `main`, not from the pull request. The pull request's commits are fetched as
git objects and read with `git show`; none of its code runs there. A pull request that edits the
gate is itself stopped until the owner labels it.

## What this replaces

"Changing the expected values requires a decision record in the same pull request" was the first
proposal and was rejected by the author as too weak: a record is a sentence anyone can write.
The rule above adds the owner's label, an accepted status, an exact account of every value, and
a rebuild that reproduces the new values.

## Cost

- A change to the pipeline costs a twelve-hour rebuild before it can merge (two hours with
  `rerun_phase3.sh` when only phase 3 changed).
- The rebuild status is posted with the owner's credentials. The gate proves that a rebuild
  passed only as far as that step is honest; it is a guard against accident, not against the
  owner.
- `fix/shared-guide-bystanders` (decision 0010) cannot merge until the authors accept its five
  corrected values. That is the gate working.

## Not covered yet

- **Figures.** `compare_run.sh` does not rebuild them: the figure scripts on `main` name the
  published database's port, so they cannot be pointed at a rebuilt one until
  `fix/figures-cleanup` lands. Until then `post_status.sh` refuses a commit that changes
  `figures/` unless it is told how the figures were verified, and records the answer.
- **Shared-guide bystanders** are assigned in an order parallel workers decide (decision 0010).
  A rebuild can therefore differ in TableS1-S2 from one run to the next until that fix lands.
  One rebuilt database checked with this script passed.
- The guard workflow can only be exercised once it is on `main`.

## Rejected

- **A self-hosted GitHub runner on the lab server.** On a public repository it lets a pull
  request from anyone execute code on that machine.
- **Checking only that a decision record exists.** See above.
- **Freezing values by file path alone.** It would treat a reworded comment in `queries.txt` as
  a changed number, and train everyone to apply the label without reading.

## Amended 2026-12-24: a count is read under its operation and its alias

The rule "the record names every changed count with its new value" read `counts.json` by alias
alone. Eight aliases are used by more than one operation: the three allele-frequency operations
pin the same seven, and `NonG2A_StopGained_Pass` is an alias in two. So 15 of the 48 pinned
values were overwritten by a later operation's value while the file was read, and a change to
one of them was not seen by the rule (issue 49). One of the 15 is a published value, 681. The
values themselves were protected throughout: the oracle compares every expectation with what a
rebuilt database returns. What was missing was only the demand that the record names the change.

Counts are now keyed by operation and alias. A record that changes a value whose alias other
operations use has to name the operation as well. `tests/unit/test_paper_gate.py` lists the 15
values and changes each in turn.

## Amended 2026-12-25: the comparison builds the figures

"Not covered yet" named the figures first: the comparison of a rebuild did not build them, and
`post_status.sh` asked instead for a sentence on how they had been verified. Since the figure
cleanup one variable moves a figure build to another database, and since decisions 0020 and
0023 the snapshot does not depend on which rebuild it is pulled from. So `compare_run.sh` now
builds the figures from the run's database with the figure tree of the commit under test, and
the run passes only if that build finishes and the pinned files it writes (the snapshot, its
manifest and the missense table) match the committed checksums (issue 20). The status says so.
A verdict written before this carries no such check, and for one the sentence is still asked.

What this does not check: the drawings themselves. Two builds of one commit give PNGs that are
identical byte for byte, so comparing them with a kept build is possible, but no checksum of a
PNG is committed.
