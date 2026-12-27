root <- Sys.getenv("ASD_PAPER_ROOT")
if (!nzchar(root)) stop("ASD_PAPER_ROOT is unset -- see figures/README.md")
source(file.path(root, "figures", "_paths.R"))

# =============================================================================
# Write figures/Figure_4/uniprot_domains.tsv, the pinned table of protein lengths
# and domains that the lollipop figures draw (Figure 4B, Figure S1).
#
#   Rscript figures/Figure_4/00_fetch_uniprot_domains.R            # refresh the genes in the table
#   Rscript figures/Figure_4/00_fetch_uniprot_domains.R GENE ...   # and add these genes after them
#
# Needs network access. The figure build does not run it: it reads the table, and
# asks the service itself only for a gene the table does not hold, naming that gene
# and this command. Run it by hand to pin such a gene, and look at the diff before
# committing: the table is what the figures show.
#
# For each gene it takes the one reviewed human UniProtKB entry found by exact
# gene name and keeps its features of type Domain, Region, Zinc finger, Motif and
# Repeat (uniprot_fetch() in _uniprot.R, the request the build makes too). The
# accession and the entry version are written so that a row can be traced to the
# record it came from.
# =============================================================================

suppressPackageStartupMessages({ library(httr); library(jsonlite) })
source(asd_code("Figure_4", "_uniprot.R"))   # uniprot_fetch()

TABLE <- asd_code("Figure_4", "uniprot_domains.tsv")

# The genes already in the table come first, in its order, so that naming a gene adds it and
# leaves the others in place.
pinned <- if (file.exists(TABLE)) {
  read.delim(TABLE, comment.char = "#", quote = "", stringsAsFactors = FALSE)$gene
} else character()
genes <- unique(c(pinned, commandArgs(trailingOnly = TRUE)))
if (!length(genes)) stop("No table yet: name the genes on the command line.", call. = FALSE)

rows <- do.call(rbind, lapply(genes, function(gene) { Sys.sleep(0.4); uniprot_fetch(gene) }))
stopifnot(!any(grepl("\t|#", rows$domain_name)))

header <- c(
  "# Protein lengths and domains of the genes drawn in Figure 4B and Figure S1, from UniProtKB.",
  "# One reviewed human entry per gene, found by exact gene name. Features kept: Domain, Region,",
  "# Zinc finger, Motif, Repeat, in the entry's order. A feature without a description is named by",
  "# its type, and the word \"domain\" is dropped from a name. Positions are in amino acids.",
  "# Written by 00_fetch_uniprot_domains.R: do not edit by hand.")
con <- file(TABLE, "w")
writeLines(header, con)
write.table(rows, con, sep = "\t", quote = FALSE, row.names = FALSE, na = "")
close(con)
cat("wrote", TABLE, ":", length(genes), "genes,", nrow(rows), "rows\n")
