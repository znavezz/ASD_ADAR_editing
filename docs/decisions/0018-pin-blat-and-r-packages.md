# Decision 0018: BLAT and the figures' R packages are pinned, and phase 1 can be re-run

**Date:** 2026-12-22 · **Status:** accepted by the author on 2026-12-22 · **Decided by:** the author

## What was not pinned

Two things a result depends on were whatever happened to be installed:

- **BLAT.** Phase 3 and the Improve pipeline count off-targets with it, and a broken BLAT can
  exit 0 with no output, which reads as "no off-targets".
- **The R packages the figures load.** 17 packages and their 54 dependencies, at no recorded
  version.

And phase 1 could not be run twice into the same output directory: VEP refused an existing file.

## Decision

- `Resources/manifest.tsv` gains a row for BLAT: bioconda `ucsc-blat` 377, build `h199ee4e_0`,
  size 937,152 bytes, with its MD5 and SHA-256. The binary reports "Standalone BLAT v. 36x2",
  the version the Methods state. The checksum was taken from the installed binary, because the
  publisher issues none; the manifest says so.
- `helpers.check_pinned_binary()` makes phase 3 and the Improve pipeline refuse any other binary
  before searching. `ASD_ALLOW_UNPINNED_BLAT=yes` overrides it, for a host that has to use
  another build knowingly.
- `figures/R-packages.lock` records the 71 packages at their installed versions under R 4.5.3,
  and `figures/lock_r_packages.R write|check|restore` maintains it. Not `renv`, which is not
  installed on the host.
- Phase 1's VEP call gains `--force_overwrite`.
- `tests/golden/test_published_counts.py` asserts decision 0004's six derived statistics, and
  recomputes them from TableS1 when `Output/` is present.

## What changes in the frozen record

One line is added to `Resources/manifest.tsv` (the BLAT row). No count, query or artifact
checksum changes.

## Evidence

- The check accepts the pinned binary and refuses another.
- With the pinned VEP image, a second phase 1 run fails without `--force_overwrite` and succeeds
  with it, and its output is identical to the first.
- A full rebuild from an empty database with the BLAT check active on every search (2026-12-22):
  TableS1 to S3 byte-identical to the committed checksums, and the oracle agrees on every count.

## Cost

A host with a different BLAT build stops at phase 3 until the build is installed or the
override is set. The R lock records versions; it does not install them unless `restore` is run.

## Rejected

- **`renv` for the R packages.** The right tool, but not installed on the host, and adding it is
  a larger change than recording what is there.
- **Trusting BLAT's exit code.** It is 0 for the failure this guards against.
