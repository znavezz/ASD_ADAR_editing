root <- Sys.getenv("ASD_PAPER_ROOT")
if (!nzchar(root)) stop("ASD_PAPER_ROOT is unset -- see figures/README.md")
source(file.path(root, "figures", "_paths.R"))

# =============================================================================
# gnomAD allele-frequency distribution across the three ADAR editing classes.
#
# Rarity is a MAGNITUDE, so the measured bands use one hue, light to dark.
# "Absent from gnomAD" is held out in neutral grey because it is a CATEGORY,
# not a magnitude: 43.7% of the Direct Repair set has no gnomAD row at all, and
# absence from a population reference is the strongest rarity evidence there is
# (ACMG PM2). Treating it as a low number - or filtering it away - would invert
# the biology for nearly half the data.
#
# Uses gnomade_af (gnomAD exomes r2.1), NOT MAX_AF: MAX_AF is VEP's maximum over
# 1000G/ESP/gnomAD and is not a gnomAD value. gnomADg is NULL for every variant,
# since the GRCh37 cache carries exomes only.
# =============================================================================

suppressPackageStartupMessages({
  library(ggplot2); library(dplyr); library(scales)
})
source(asd_code("_theme.R"))   # theme_publication

# The counts are the oracle's: the three GnomadAF operations of queries/queries.txt, as
# pinned in tests/golden/oracle/counts.json and checked against the database by
# `scripts/verify_counts.py verify`. The figure used to read a table kept by hand in the work
# tree, which no script wrote; reading the pinned counts needs no database and no such file.
counts  <- jsonlite::fromJSON(file.path(ASD_ROOT, "tests", "golden", "oracle", "counts.json"))$results
CLASSES <- c("Direct Repair"         = "GnomadAF_DirectRepair",
             "Nonsense Rescue"       = "GnomadAF_NonsenseRescue",
             "Missense Optimization" = "GnomadAF_MissenseOptimization")
ALIASES <- c("Absent from gnomAD" = "Absent",
             "< 0.0001"           = "AF_below_1e4",
             "0.0001 - 0.001"     = "AF_1e4_to_1e3",
             "0.001 - 0.01"       = "AF_1e3_to_1e2",
             "0.01 - 0.05"        = "AF_1e2_to_5e2",
             ">= 0.05"            = "AF_5e2_plus")
d <- bind_rows(lapply(names(CLASSES), function(editing_class) {
  found <- counts[[CLASSES[[editing_class]]]]$counts
  n     <- as.integer(unlist(found[ALIASES]))
  stopifnot(!anyNA(n), sum(n) == found$Total)   # the bands partition the class
  data.frame(editing_class = editing_class, band = names(ALIASES), n = n,
             total = as.integer(found$Total), stringsAsFactors = FALSE)
}))

# Collapse the two highest bands: >=1% is the threshold that carries meaning
# (ACMG BS1), and separating 1-5% from >=5% produced slivers too small to read.
# The >=5% count is called out in the caption instead.
BAND_LABEL <- c(
  "Absent from gnomAD" = "Absent from gnomAD",
  "< 0.0001"           = "AF < 0.0001",
  "0.0001 - 0.001"     = "0.0001 \u2264 AF < 0.001",
  "0.001 - 0.01"       = "0.001 \u2264 AF < 0.01",
  "0.01 - 0.05"        = "AF \u2265 0.01",
  ">= 0.05"            = "AF \u2265 0.01"
)

d <- d %>%
  mutate(band = unname(BAND_LABEL[band])) %>%
  group_by(editing_class, band, total) %>%
  summarise(n = sum(n), .groups = "drop") %>%
  mutate(pct = 100 * n / total)

# Each band is closed below and open above, matching the _gte/_lt pairs in
# queries.txt, so the labels state it rather than leaving it to be inferred.
BANDS <- c("Absent from gnomAD",
           "AF < 0.0001",
           "0.0001 \u2264 AF < 0.001",
           "0.001 \u2264 AF < 0.01",
           "AF \u2265 0.01")
af_fill <- setNames(c("#9E9E9E", "#BDD7E7", "#6BAED6", "#3182BD", "#08519C"), BANDS)
CLASS_ORDER <- c("Missense Optimization", "Nonsense Rescue", "Direct Repair")

d <- d %>%
  mutate(band = factor(band, levels = BANDS),
         editing_class = factor(editing_class, levels = CLASS_ORDER))

lab <- d %>% filter(pct >= 4)
n_by_class <- d %>% distinct(editing_class, total)

p <- ggplot(d, aes(x = pct, y = editing_class, fill = band)) +
  geom_col(width = 0.62, colour = "white", linewidth = 0.9,
           position = position_stack(reverse = TRUE)) +
  geom_text(data = lab, aes(label = sprintf("%.0f%%", pct)),
            position = position_stack(vjust = 0.5, reverse = TRUE),
            colour = ifelse(lab$band %in% BANDS[4:5], "white", "grey15"),
            size = 3.1, fontface = "bold") +
  scale_fill_manual(values = af_fill, name = NULL,
                    guide = guide_legend(nrow = 1)) +
  scale_x_continuous(labels = function(x) paste0(x, "%"),
                     expand = expansion(mult = c(0, 0.02))) +
  scale_y_discrete(labels = function(v) {
    tot <- n_by_class$total[match(v, as.character(n_by_class$editing_class))]
    paste0(v, "\n(n = ", trimws(format(tot, big.mark = ",")), ")")
  }) +
  labs(
    title = "gnomAD allele frequency of variants amenable to ADAR-mediated editing",
    x = "Share of variants in the class", y = NULL
  ) +
  theme_publication(base_size = 12) +
  theme(
    legend.position    = "top",
    legend.text        = element_text(size = 9),
    panel.grid.major.y = element_blank(),
    panel.grid.major.x = element_line(colour = "grey92", linewidth = 0.3),
    axis.text.y        = element_text(face = "bold", lineheight = 1.05),
    plot.title         = element_text(face = "bold", size = 12.5, hjust = 0),
    legend.margin      = margin(b = 4),
    axis.title.x       = element_text(size = 10, colour = "grey25")
  )

# A supporting figure, not one of the manuscript's (docs/decisions/0008), so it is kept out of
# Output/Figures/, which holds one file per manuscript figure.
OUT <- asd_out_dir("Supporting_figures")
ggsave(file.path(OUT, "Figure_gnomAD_AF_distribution.png"), p,
       width = 9.5, height = 4.2, dpi = 300, bg = "white")
# cairo_pdf, as the rest of the suite uses: the default pdf device cannot
# embed the bold face this theme asks for and errors with "invalid font type".
ggsave(file.path(OUT, "Figure_gnomAD_AF_distribution.pdf"), p,
       width = 9.5, height = 4.2, bg = "white", device = cairo_pdf)
write.csv(d %>% arrange(editing_class, band) %>% select(editing_class, band, n, total, pct),
          file.path(OUT, "Figure_gnomAD_AF_distribution_data.csv"), row.names = FALSE)

cat("wrote to", OUT, "\n")
print(d %>% arrange(editing_class, band) %>% as.data.frame())
