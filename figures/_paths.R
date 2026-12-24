# =============================================================================
# _paths.R - the one place the figure tree learns where anything lives.
#
# Every figure script used to carry absolute paths into one machine's home
# directory, so the tree ran on exactly one host and leaked that layout into
# the repository. Paths now resolve from the environment variables below and fail
# loudly when they cannot, rather than silently writing somewhere unexpected.
#
#   ASD_PAPER_ROOT   the repository root (the directory holding figures/ and Output/)
#   ASD_PAPER_OUT      where figures and tables are written   [default: $ASD_PAPER_ROOT/Output]
#   ASD_PAPER_WORK     where intermediates are written        [default: $ASD_PAPER_ROOT/Work]
#   ASD_PAPER_ARCHIVE  the recovered baseline, read only      [default: $ASD_PAPER_ROOT/Archive]
#   ASD_ENV_FILE     file holding HASURA_ADMIN_SECRET [default: $ASD_PAPER_ROOT/.env.local]
#
# Only the first is required. Source this file as:
#
#   root <- Sys.getenv("ASD_PAPER_ROOT")
#   if (!nzchar(root)) stop("ASD_PAPER_ROOT is unset -- see figures/README.md")
#   source(file.path(root, "figures", "_paths.R"))
#
# The three-line preamble is repeated rather than factored out because there is
# nowhere to factor it *to*: locating the helper is the problem it solves.
# =============================================================================

ASD_ROOT <- local({
  root <- Sys.getenv("ASD_PAPER_ROOT")
  if (!nzchar(root)) {
    stop("ASD_PAPER_ROOT is unset. Set it to the repository root:\n",
         "  export ASD_PAPER_ROOT=/path/to/repo\n",
         "See figures/README.md.", call. = FALSE)
  }
  normalizePath(root, mustWork = TRUE)
})

#' The directory an environment variable names, or `default`. A relative value is refused:
#' the notebooks and the scripts of one build run from different directories, so it would
#' name two places.
.asd_dir <- function(var, default) {
  p <- Sys.getenv(var)
  if (!nzchar(p)) return(normalizePath(default, mustWork = FALSE))
  if (!startsWith(p, "/")) {
    stop(var, " must be an absolute path, and is '", p, "'.", call. = FALSE)
  }
  normalizePath(p, mustWork = FALSE)
}

ASD_OUT <- .asd_dir("ASD_PAPER_OUT", file.path(ASD_ROOT, "Output"))

#' A path under the repository's figures/ tree.
asd_code <- function(...) file.path(ASD_ROOT, "figures", ...)

#' A path under the output tree. Creates nothing; see `asd_out_dir()`.
asd_out <- function(...) file.path(ASD_OUT, ...)

# The output tree holds what the paper delivers: the composed figures and the supplementary
# tables. Everything written on the way there (the database snapshot, cached panel data,
# single panels) goes to the work tree, so a reader of Output/ sees only deliverables
# (docs/decisions/0022).
#
# A build sent somewhere else must name both trees. With ASD_PAPER_OUT alone its working files
# would land in this checkout's own work tree, over the snapshot the oracle pins; with
# ASD_PAPER_WORK alone its figures and tables would land in this checkout's Output/.
ASD_WORK <- local({
  out <- nzchar(Sys.getenv("ASD_PAPER_OUT")); work <- nzchar(Sys.getenv("ASD_PAPER_WORK"))
  if (out != work) {
    stop(if (out) "ASD_PAPER_OUT is set and ASD_PAPER_WORK is not." else "ASD_PAPER_WORK is set and ASD_PAPER_OUT is not.",
         " Name both, or neither:\n",
         "  the figures and tables go to ASD_PAPER_OUT, the snapshot, caches and panels to ASD_PAPER_WORK.\n",
         "See figures/README.md.", call. = FALSE)
  }
  .asd_dir("ASD_PAPER_WORK", file.path(ASD_ROOT, "Work"))
})

#' A path under the work tree. Creates nothing; see `asd_work_dir()`.
asd_work <- function(...) file.path(ASD_WORK, ...)

#' A path under the work tree, with the directory created.
asd_work_dir <- function(...) {
  p <- asd_work(...)
  dir.create(p, showWarnings = FALSE, recursive = TRUE)
  p
}

#' A path under the output tree, with the directory created.
#' The composed figures and the supplementary tables are written on first use,
#' so the alternative is a `dir.create` beside every `file.path` call.
asd_out_dir <- function(...) {
  p <- asd_out(...)
  dir.create(p, showWarnings = FALSE, recursive = TRUE)
  p
}

#' The file holding HASURA_ADMIN_SECRET.
#'
#' Never committed: it is a credential. Returns the first candidate that exists,
#' because both names are in use -- `.env.example` documents `.env`, while the
#' figure tree looks for `.env.local` first. Falls back to the last
#' candidate when none exists, so the caller reports a path rather than "".
#'
#' The file may be absent: nothing fails here. A caller that needs the secret
#' asks `asd_hasura_secret()`, which the notebooks and the query scripts of the
#' build do on every run, cached or not.
asd_env_file <- function() {
  f <- Sys.getenv("ASD_ENV_FILE")
  if (nzchar(f)) return(normalizePath(f, mustWork = FALSE))
  for (name in c(".env.local", ".env")) {
    p <- file.path(ASD_ROOT, name)
    if (file.exists(p)) return(normalizePath(p))
  }
  file.path(ASD_ROOT, ".env.local")
}

#' The Hasura GraphQL endpoint the figure scripts read from.
#'
#' One definition, because the port has moved before (it was rotated to 8789 on
#' 2026-05-11) and four spellings of it had to be chased by hand. $ASD_HASURA_URL
#' overrides it. The default is the published stack; from a host other than the
#' database host, run scripts/db_tunnel.sh first so that localhost reaches it.
asd_hasura_url <- function() {
  u <- Sys.getenv("ASD_HASURA_URL")
  if (nzchar(u)) u else "http://localhost:8789/v1/graphql"
}

#' HASURA_ADMIN_SECRET, read from the credentials file without echoing it.
#'
#' An existing HASURA_ADMIN_SECRET in the environment wins. Otherwise the first
#' `HASURA_ADMIN_SECRET=` line of `env_file` is loaded into the environment, so
#' later code can keep reading Sys.getenv(). Stops if neither has one.
asd_hasura_secret <- function(env_file = asd_env_file()) {
  if (!nzchar(Sys.getenv("HASURA_ADMIN_SECRET")) && file.exists(env_file)) {
    for (l in readLines(env_file, warn = FALSE)) {
      l <- trimws(l)
      if (l == "" || startsWith(l, "#")) next
      m <- regmatches(l, regexec("^HASURA_ADMIN_SECRET=\"?([^\"]*)\"?$", l))[[1]]
      if (length(m) == 2) { Sys.setenv(HASURA_ADMIN_SECRET = m[2]); break }
    }
  }
  s <- Sys.getenv("HASURA_ADMIN_SECRET")
  if (!nzchar(s)) stop("HASURA_ADMIN_SECRET is not set and not in ", env_file, call. = FALSE)
  invisible(s)
}

# --- Output layout ----------------------------------------------------------
# One scheme for the whole tree, so a reader can find a figure without knowing
# which script wrote it. Composed figures are numbered as the manuscript numbers
# them; panel intermediates are not, because their filenames carry the v1 panel
# lettering and renaming them would orphan every cached .rds (see figures/README.md).
#
# Under the output tree:
#   Figures/                the composed figures, as .pdf/.png/.rds
#   Supp_Tables/            per-figure supplementary tables
# Under the work tree:
#   Figures_build/panels/   individual panels, for review
#   Intermediate_tables/    the database snapshot, cached .rds and Source_data_*.csv per panel

#' Where individual panel PDFs/PNGs go.
asd_panels_dir <- function() asd_work_dir("Figures_build", "panels")

#' Where a panel's cached .rds and source-data CSV go.
asd_intermediate_dir <- function(name = "panels") {
  asd_work_dir("Intermediate_tables", name)
}

#' Where a figure's supplementary tables go.
asd_supp_tables_dir <- function(name) asd_out_dir("Supp_Tables", name)

#' The database snapshot every panel reads.
asd_db_snapshot <- function(...) asd_work("Intermediate_tables", "00_db_snapshot", ...)

#' Use a caller-supplied override when there is one, else the default.
#'
#' The rmds keep their path `params` so a caller can still override them, but
#' the YAML defaults are empty rather than one machine's layout.
asd_param_path <- function(value, default) {
  if (is.null(value) || !nzchar(value)) default else normalizePath(value, mustWork = FALSE)
}

# --- Recovered source artifacts -------------------------------------------
# The published figures were produced in a separate working tree, whose data
# artifacts are recovered under <archive>/source/. `asd_source()` is that tree;
# `asd_source_v1()` is the earlier tree it in turn reads from. Both are inputs
# only -- nothing regenerates into them, so the published composites they carry
# stay available as the comparison baseline.
ASD_ARCHIVE <- .asd_dir("ASD_PAPER_ARCHIVE", file.path(ASD_ROOT, "Archive"))

#' A path under the archive: what earlier runs left and nothing regenerates.
asd_archive <- function(...) file.path(ASD_ARCHIVE, ...)

#' A path under the recovered tree the published figures were produced in
#' (`<archive>/source`). Read only.
asd_source <- function(...) asd_archive("source", ...)

#' A path under the earlier recovered tree, which that one reads from
#' (`<archive>/source/ver1`). Read only.
asd_source_v1 <- function(...) asd_archive("source", "ver1", ...)

#' A panel intermediate: the locally regenerated one if it exists, else the
#' recovered source artifact.
#'
#' The migration is incremental -- some panels have a regeneration script in the
#' migrated tree and some are inherited from the earlier one. This resolves to
#' whichever exists and *announces the fallback*, so a run states plainly which
#' panels it rebuilt and which it merely reused. A composite that silently mixes
#' the two is how a figure comes to disagree with the code that claims to draw it.
asd_panel <- function(name, recovered_dir) {
  fresh <- file.path(asd_intermediate_dir(), name)
  if (file.exists(fresh)) return(fresh)
  message("  [inherited] ", name, " -- no local regeneration yet")
  file.path(recovered_dir, name)
}

# --- The manuscript view ---------------------------------------------------
# `Figures/` is what a reader opens: one file per manuscript figure, named as the
# manuscript names it, and nothing else. Panels and intermediates stay on disk, because
# reproducing a figure needs them, but in the work tree.
#
# The separation is deliberate: a directory that mixes "the figure" with forty
# intermediates is one where nobody can tell which file went into the paper.

#' The clean, manuscript-facing figure directory.
asd_manuscript_dir <- function() asd_out_dir("Figures")
