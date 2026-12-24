# =============================================================================
# lock_r_packages.R - record, check or restore the R packages the figures need.
#
#   Rscript figures/lock_r_packages.R write     # record installed versions -> R-packages.lock
#   Rscript figures/lock_r_packages.R check     # compare installed versions with the lock
#   Rscript figures/lock_r_packages.R restore   # install the locked versions (needs `remotes`)
#
# R-packages.lock pins every package the figure scripts load, plus everything those
# depend on, at the version that produced the published figures. `restore` installs
# the directly used packages at their pinned versions with remotes::install_version()
# and then runs `check`, which reports any dependency that still differs.
#
# This is not renv: renv was not installed on the machine that made the figures, and
# installing it would change that library. The lock gives the versions; renv would add
# an isolated per-project library. See TODO.md.
# =============================================================================

DIRECT <- c("cowplot", "digest", "dplyr", "ggforce", "ggplot2", "ggrepel", "httr",
            "jsonlite", "knitr", "patchwork", "png", "rmarkdown", "scales",
            "scatterpie", "stringr", "tibble", "tidyr")
BASE   <- rownames(installed.packages(priority = "base"))

here <- local({
  a <- commandArgs(trailingOnly = FALSE)
  f <- sub("^--file=", "", a[grep("^--file=", a)])
  if (length(f)) dirname(normalizePath(f)) else "figures"
})
LOCK <- file.path(here, "R-packages.lock")

#' The packages the lock covers: those the figure scripts load (`DIRECT`) and everything
#' they depend on, import or link to, recursively, as installed in this library.
#' Returns the names sorted, without R's own base packages.
closure <- function() {
  deps <- tools::package_dependencies(DIRECT, db = installed.packages(),
                                      which = c("Depends", "Imports", "LinkingTo"),
                                      recursive = TRUE)
  sort(setdiff(unique(c(DIRECT, unlist(deps))), BASE))
}

#' Read R-packages.lock into a named vector: the locked version of each package, by name.
read_lock <- function() {
  x <- read.delim(LOCK, comment.char = "#", stringsAsFactors = FALSE)
  setNames(x$version, x$package)
}

#' Compare the installed version of every locked package with the lock and print the
#' result: the running and the locked R version, then one line per package that is missing
#' or at another version. Returns TRUE invisibly when every package matches, else FALSE.
#' A different R version is printed but does not fail the check.
check <- function() {
  want <- read_lock()
  have <- vapply(names(want), function(p)
    tryCatch(as.character(packageVersion(p)), error = function(e) NA_character_), "")
  bad <- names(want)[is.na(have) | have != want]
  cat(sprintf("R %s (locked: %s)\n", getRversion(),
              sub("^# R ", "", grep("^# R ", readLines(LOCK), value = TRUE))))
  if (!length(bad)) { cat("All", length(want), "locked packages match.\n"); return(invisible(TRUE)) }
  for (p in bad) cat(sprintf("  %-14s locked %-10s installed %s\n", p, want[[p]], have[[p]]))
  invisible(FALSE)
}

mode <- commandArgs(trailingOnly = TRUE)[1]
if (identical(mode, "write")) {
  pk <- closure()
  v  <- vapply(pk, function(p) as.character(packageVersion(p)), "")
  writeLines(c(sprintf("# R %s", getRversion()),
               "# Packages loaded by figures/ (direct = 1) and their dependencies.",
               "# Regenerate with: Rscript figures/lock_r_packages.R write"),
             LOCK)
  suppressWarnings(  # appending a header after the comment lines is intended
    write.table(data.frame(package = pk, version = v, direct = as.integer(pk %in% DIRECT)),
                LOCK, sep = "\t", quote = FALSE, row.names = FALSE, append = TRUE))
  cat("Wrote", LOCK, "with", length(pk), "packages\n")
} else if (identical(mode, "check")) {
  if (!check()) quit(status = 1)
} else if (identical(mode, "restore")) {
  want <- read_lock()
  for (p in intersect(DIRECT, names(want)))
    remotes::install_version(p, version = want[[p]], upgrade = "never", dependencies = NA)
  if (!check()) quit(status = 1)
} else {
  stop("usage: Rscript figures/lock_r_packages.R write|check|restore", call. = FALSE)
}
