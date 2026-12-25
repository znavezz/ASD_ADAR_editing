# The protein domains drawn in the lollipop figures (Figure 4B, Figure S1), from a pinned table.
#
# The scripts used to ask the UniProt web service: one of them on every build, the other two
# through a cache in the work tree that held whatever the service had answered on the day it
# was filled. The table beside this file, uniprot_domains.tsv, is tracked instead, so a build
# asks nothing and draws the same domains everywhere. 00_fetch_uniprot_domains.R writes it.

#' Protein length and domains of each gene, read from the pinned table.
#'
#' Returns a named list with one entry per gene, `list(domain_df, p_length)`: `domain_df` has
#' `domain_name`, `start` and `end` in amino acids, in the table's order, and `p_length` is the
#' length of the protein. Stops when a gene is not in the table, because the figures ask no web
#' service: add the gene with 00_fetch_uniprot_domains.R first.
uniprot_domains <- function(genes) {
  path  <- asd_code("Figure_4", "uniprot_domains.tsv")
  table <- read.delim(path, comment.char = "#", quote = "", stringsAsFactors = FALSE,
                      check.names = FALSE)
  missing <- setdiff(genes, table$gene)
  if (length(missing)) {
    stop("No UniProt domains are pinned for: ", paste(missing, collapse = ", "), ".\n",
         "  Add them with: Rscript figures/Figure_4/00_fetch_uniprot_domains.R ",
         paste(missing, collapse = " "), call. = FALSE)
  }
  lapply(setNames(genes, genes), function(gene) {
    rows     <- table[table$gene == gene, , drop = FALSE]
    features <- rows[nzchar(rows$domain_name), , drop = FALSE]   # a gene with none keeps one empty row
    list(domain_df = data.frame(domain_name = features$domain_name,
                                start = as.numeric(features$start),
                                end   = as.numeric(features$end),
                                stringsAsFactors = FALSE),
         p_length = as.integer(rows$protein_length[1]))
  })
}
