# Decision 0032 - Retire historical verification runs and release disposable stacks

**Date:** 2026-12-29 · **Scope:** #21, Remove the verification folder outside the repository

Keep the historical verification records in a private, dated archive. Decisions
0009 through 0014 rely on the original comparisons. Decisions 0020 through 0023
also rely on figure builds, comparison scripts and the offline annotation
pre-checks. Deleting those files would lose evidence. They include local settings,
so copying them into the public repository would expose private information.

The archive preserves the run names and the four detached worktrees. Its file
manifest covers regular files. Links to external inputs and disposable databases
are preserved as links. The archive is evidence, not a portable database backup.
New runs use a separate private directory configured in `verify.local.env`.

After checking the verdict, examining differences and reporting a passing result,
run `python -m scripts.verify.retire_run NAME` on the database host. Release the
stack and network even for a failed comparison. An explicit step keeps the
database accessible while unexpected differences are investigated. Keeping the
files consumes space but allows the verdict to be audited.

Use `--purge` only for a disposable full run whose files and local database may
be lost. Preserve any needed evidence elsewhere first. The command checks the
host, ownership paths, project, verdict, worktree and references from other runs.
It stops if teardown fails. Runs reusing another stack require separate review.
The historical archive is outside the configured run root.

## Verification on 2026-12-30

All 3,723 regular files matched the SHA-256 manifest recorded before the move.
All 53 symbolic links were accounted for. Four internal environment links were
made relative so that they still resolve within the archive. Git recognizes all
four archived worktrees at their original commits.

The full rebuild of `76c1830` passed the publication comparison. The default
command removed its two disposable containers and network. The local database
and run evidence remained in place. Purging was tested only on temporary data.
