# The protein domains drawn in the lollipop figures (Figure 4B, Figure S1).
#
# The genes of the published figures are in the table beside this file, uniprot_domains.tsv,
# which is tracked: a build asks nothing for them and draws the same domains everywhere. The
# scripts used to ask the UniProt web service instead, one of them on every build and the other
# two through a cache in the work tree that held whatever the service had answered on the day
# it was filled.
#
# The genes drawn are taken from the data, so the list can change. A gene the table does not
# hold is fetched from UniProt during the build, and the build names it and gives the command
# that pins it (docs/decisions/0024). 00_fetch_uniprot_domains.R writes the table.

UNIPROT_SEARCH   <- "https://rest.uniprot.org/uniprotkb/search"
UNIPROT_FEATURES <- c("Domain", "Region", "Zinc finger", "Motif", "Repeat")

#' One gene's reviewed human UniProtKB entry, as rows of the pinned table.
#'
#' Asks the service for the entry found by exact gene name and keeps its features of the types
#' in `UNIPROT_FEATURES`, in the entry's order. A feature is named by its description, or by its
#' type when it has none, without the word "domain". Returns a data frame with the table's
#' columns (`gene`, `accession`, `entry_version`, `protein_length`, `domain_name`, `start`,
#' `end`), one row per feature; a gene with no such feature keeps one row with an empty name.
#' Stops unless exactly one entry answers. Needs `httr` and `jsonlite` attached.
uniprot_fetch <- function(gene) {
  url <- modify_url(UNIPROT_SEARCH,
                    query = list(query = paste0("gene_exact:", gene,
                                                " AND organism_id:9606 AND reviewed:true"),
                                 format = "json"))
  resp <- GET(url, timeout(30))
  stop_for_status(resp)
  entry <- fromJSON(content(resp, "text", encoding = "UTF-8"), flatten = FALSE)$results
  if (length(entry$primaryAccession) != 1) {
    stop(gene, ": ", length(entry$primaryAccession), " reviewed human entries, expected one",
         call. = FALSE)
  }
  features <- entry$features[[1]]
  kept     <- features$type %in% UNIPROT_FEATURES
  named    <- !is.na(features$description) & features$description != ""
  name     <- gsub(" domain", "", ifelse(named, features$description, features$type)[kept],
                   ignore.case = TRUE)
  start    <- as.integer(features$location$start$value)[kept]
  end      <- as.integer(features$location$end$value)[kept]
  if (!length(name)) { name <- ""; start <- end <- NA_integer_ }
  data.frame(gene = gene, accession = entry$primaryAccession,
             entry_version = as.integer(entry$entryAudit$entryVersion),
             protein_length = as.integer(entry$sequence$length),
             domain_name = name, start = start, end = end, stringsAsFactors = FALSE)
}

#' Protein length and domains of each gene: from the pinned table, or from UniProt for a gene
#' the table does not hold.
#'
#' Returns a named list with one entry per gene, `list(domain_df, p_length)`: `domain_df` has
#' `domain_name`, `start` and `end` in amino acids, in the table's order, and `p_length` is the
#' length of the protein. No request is made for a gene of the table. The others are fetched,
#' one request each, and a message names them with the entry each came from; the build stops
#' when the service has no single reviewed human entry for one of them.
uniprot_domains <- function(genes) {
  path  <- asd_code("Figure_4", "uniprot_domains.tsv")
  table <- read.delim(path, comment.char = "#", quote = "", stringsAsFactors = FALSE,
                      check.names = FALSE)
  missing <- setdiff(genes, table$gene)
  if (length(missing)) {
    suppressPackageStartupMessages({ library(httr); library(jsonlite) })
    fetched <- do.call(rbind, lapply(missing, function(gene) { Sys.sleep(0.4); uniprot_fetch(gene) }))
    entries <- unique(fetched[c("gene", "accession", "entry_version")])
    message("UniProt domains fetched during this build, for genes not in the pinned table: ",
            paste0(entries$gene, " (", entries$accession, ", entry version ", entries$entry_version, ")",
                   collapse = ", "), ".\n",
            "  The figure shows what the service answered today. To pin them:\n",
            "  Rscript figures/Figure_4/00_fetch_uniprot_domains.R ", paste(missing, collapse = " "))
    table <- rbind(table, fetched)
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
