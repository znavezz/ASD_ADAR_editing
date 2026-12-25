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
# Needs network access, and is the only R script of the figure tree that asks a web
# service. The figure build does not run it: it reads the table. Run it by hand
# when a gene has to be added, and look at the diff before committing: the table
# is what the figures show.
#
# For each gene it takes the one reviewed human UniProtKB entry found by exact
# gene name and keeps its features of type Domain, Region, Zinc finger, Motif and
# Repeat. A feature is named by its description, or by its type when it has none,
# without the word "domain". The accession and the entry version are written so
# that a row can be traced to the record it came from.
# =============================================================================

suppressPackageStartupMessages({ library(httr); library(jsonlite); library(dplyr) })

TABLE <- asd_code("Figure_4", "uniprot_domains.tsv")

# The genes already in the table come first, in its order, so that naming a gene adds it and
# leaves the others in place.
pinned <- if (file.exists(TABLE)) {
  read.delim(TABLE, comment.char = "#", quote = "", stringsAsFactors = FALSE)$gene
} else character()
genes <- unique(c(pinned, commandArgs(trailingOnly = TRUE)))
if (!length(genes)) stop("No table yet: name the genes on the command line.", call. = FALSE)

#' One gene's reviewed human entry as rows of the table. Stops unless exactly one entry answers.
fetch_gene <- function(gene) {
  url <- modify_url("https://rest.uniprot.org/uniprotkb/search",
                    query = list(query = paste0("gene_exact:", gene,
                                                " AND organism_id:9606 AND reviewed:true"),
                                 format = "json"))
  resp <- GET(url, timeout(30))
  stop_for_status(resp)
  parsed <- fromJSON(content(resp, "text", encoding = "UTF-8"), flatten = FALSE)
  if (length(parsed$results$primaryAccession) != 1) {
    stop(gene, ": ", length(parsed$results$primaryAccession), " reviewed human entries, expected one",
         call. = FALSE)
  }
  features <- parsed$results$features[[1]] %>%
    filter(type %in% c("Domain", "Region", "Zinc finger", "Motif", "Repeat")) %>%
    mutate(domain_name = ifelse(!is.na(description) & description != "", description, type),
           start = as.integer(location$start$value),
           end   = as.integer(location$end$value)) %>%
    select(domain_name, start, end)
  features$domain_name <- gsub(" domain", "", features$domain_name, ignore.case = TRUE)
  if (!nrow(features)) features <- data.frame(domain_name = "", start = NA_integer_, end = NA_integer_)
  cbind(gene = gene,
        accession = parsed$results$primaryAccession[1],
        entry_version = parsed$results$entryAudit$entryVersion[1],
        protein_length = as.integer(parsed$results$sequence$length[1]),
        features, stringsAsFactors = FALSE)
}

rows <- bind_rows(lapply(genes, function(gene) { Sys.sleep(0.4); fetch_gene(gene) }))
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
