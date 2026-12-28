# =============================================================================
# _theme.R - the one shared layer every figure script reads: colours, the
# publication theme, the panel saver, and the SIFT boundary.
#
#   source(asd_code("_theme.R"))
#
# This file is the merge of two that used to sit apart: figures/ver1/_helpers.R,
# which held the theme and the ver-1 palettes, and figures/_palette.R, which
# held the ver-2 Spectral palette requested on 2026-07-08. Every script that
# needed colours sourced both, so two bin gradients differing only in name were
# always in scope at once and which one a panel used depended on the variable it
# happened to reference. They are side by side here instead, with the rule below.
#
# WHICH BIN GRADIENT: `bin_gradient` is the ver-1 palette and is read only by
# figures/prep/Figure_1/03_panel_D_offtargets.rmd, which prepares the plot data.
# `bin_gradient_spectral` is the ver-2 replacement and is what the rendered
# panels use (figures/Figures_1_2/panels_D_E_offtargets.R). Both are kept
# because both are still run; neither is dead. A panel that renders for the
# manuscript uses the Spectral one.
# =============================================================================

suppressPackageStartupMessages({
  library(ggplot2)
})

# --- Color anchors (publication guide file 01) ---
fig_colors <- list(
  gtex        = "#1F77B4",  # bulk-reference (publication blue)
  single_cell = "#D4AF37",  # primary signal (gold) - also used for "G>A treatable"
  alu         = "#000000"   # Alu / inner overlay / black
)

# Mismatch-panel palette: A>G hallmark in gold, all others in soft green.
# For ASD we adapt this so G>A (the ADAR-treatable A>I-on-the-other-strand class)
# gets the gold and everything else gets the soft fill.
mismatch_fill <- c(
  "A>C" = "#AAD297", "A>G" = "#AAD297", "A>T" = "#AAD297",
  "C>A" = "#AAD297", "C>G" = "#AAD297", "C>T" = "#AAD297",
  "G>A" = "#D4AF37",  # ADAR-treatable mismatch - gold
  "G>C" = "#AAD297", "G>T" = "#AAD297",
  "T>A" = "#AAD297", "T>C" = "#AAD297", "T>G" = "#AAD297"
)

# Bin-gradient palette for off-target / bystander panels (Panel D / E).
# Six steps: green → yellow → red, conveying "safe → dangerous" as the bin
# count grows.  Used when bars are coloured by the *bin* (no consequence
# stacking), with the legend hidden (the x-axis labels are the legend).
bin_gradient <- c(
  "0"  = "#2C9E25",
  "1"  = "#9EDC3B",
  "2"  = "#FCF708",
  "3"  = "#F6A609",
  "4"  = "#DD0005",
  "5+" = "#95303E"
)

# Stacked-by-consequence palette (panel B inner colors).
# Palette agreed with the collaborators for the ASD paper - kept as named R colors
# so they are easy to swap directly during review with the collaborators.
consequence_fill <- c(
  "Missense"   = "orange",
  "Nonsense"   = "red2",
  "Splice"     = "cornflowerblue",
  "Start Lost" = "blue",
  "Synonymous" = "forestgreen",
  "Frameshift" = "grey60"     # not used in current panel B (no SNV frameshifts) - kept for completeness
)

# --- ver-2 Spectral palette ----------------------------------------------
# Requested 2026-07-08 for the panels that are now Figure 2B, 2D and 2E.

fig_palette <- c(
  red         = "#D53E4F",
  orange      = "#F46D43",
  light_orange= "#FDAE61",
  yellow      = "#FEE08B",
  pale_green  = "#E6F598",
  light_green = "#ABDDA4",
  teal_green  = "#66C2A5",
  blue        = "#3288BD"
)

# --- Panel B (ClinVar × SFARI donut, 3×3 grid) -------------------------------
# Two slices per donut: G>A (ADAR-treatable, highlighted) vs other.
# G>A gets the strong red side; "other" gets the soft yellow.
b_fill <- c(
  "G>A"   = unname(fig_palette["red"]),      # #D53E4F
  "other" = unname(fig_palette["yellow"])    # #FEE08B
)

# --- Panels D & E (off-target / bystander bin gradient, 6 bins) --------------
# Bin 0 = safe / desirable → teal-green.
# Bin 5+ = many hits / dangerous → red.
# Uses 6 of the 8 palette colours evenly (skips FDAE61 and 3288BD).
#
# NOTE 2026-07-08 (per the collaborators): the low end reads a bit off - the two green shades
# (0/1) and the pale-yellow (2) feel too close in luminance.  Leaving as-is
# for now; may swap in FDAE61 or reshuffle the bins later.
bin_gradient_spectral <- c(
  "0"  = unname(fig_palette["teal_green"]),  # safest  #66C2A5
  "1"  = unname(fig_palette["light_green"]), #         #ABDDA4
  "2"  = unname(fig_palette["pale_green"]),  #         #E6F598
  "3"  = unname(fig_palette["yellow"]),      #         #FEE08B
  "4"  = unname(fig_palette["orange"]),      #         #F46D43
  "5+" = unname(fig_palette["red"])          # worst   #D53E4F
)

# --- Publication theme (publication guide file 01) ---
#' The ggplot theme every panel shares: `theme_classic()` with all text, axis lines and
#' ticks in black and no background fill on the plot, panel, legend or facet strips.
#'
#' `x_angle` rotates the x tick labels: centred when it is 0, right-aligned otherwise.
#' `y_bold` sets the y-axis title in bold. The font defaults to Nimbus Sans.
theme_publication <- function(base_size = 12,
                              base_family = "Nimbus Sans",
                              x_angle = 0,
                              y_bold = TRUE) {
  ggplot2::theme_classic(base_size = base_size, base_family = base_family) +
    ggplot2::theme(
      text              = ggplot2::element_text(color = "black", family = base_family),
      axis.text         = ggplot2::element_text(color = "black"),
      axis.title        = ggplot2::element_text(color = "black"),
      axis.title.y      = ggplot2::element_text(
        color = "black", face = if (y_bold) "bold" else "plain"),
      axis.line         = ggplot2::element_line(color = "black"),
      axis.ticks        = ggplot2::element_line(color = "black"),
      axis.text.x       = ggplot2::element_text(
        color = "black", angle = x_angle,
        hjust = if (x_angle == 0) 0.5 else 1,
        vjust = if (x_angle == 0) 0.5 else 1),
      legend.text       = ggplot2::element_text(color = "black"),
      legend.title      = ggplot2::element_text(color = "black"),
      plot.title        = ggplot2::element_text(color = "black"),
      plot.subtitle     = ggplot2::element_text(color = "black"),
      strip.text        = ggplot2::element_text(color = "black"),
      strip.background  = ggplot2::element_blank(),
      plot.background   = ggplot2::element_blank(),
      panel.background  = ggplot2::element_blank(),
      legend.background = ggplot2::element_blank(),
      legend.key        = ggplot2::element_blank()
    )
}

# --- Dual save: cairo_pdf + ggplot RDS (publication guide file 01) ---
# RDS lets a composer rebuild composites without re-running upstream R.
#' Save a panel as `<panel_id>.pdf` in `pdf_dir` (cairo PDF, transparent background) and
#' as the plot object `<panel_id>_ggplot.rds` in `rds_dir`, creating both directories.
#' `width` and `height` are in inches. Returns the two paths invisibly, as
#' `list(pdf, rds)`.
save_panel <- function(p, panel_id, pdf_dir, rds_dir,
                       width = 8, height = 6) {
  dir.create(pdf_dir, showWarnings = FALSE, recursive = TRUE)
  dir.create(rds_dir, showWarnings = FALSE, recursive = TRUE)

  pdf_file <- file.path(pdf_dir, paste0(panel_id, ".pdf"))
  rds_file <- file.path(rds_dir, paste0(panel_id, "_ggplot.rds"))

  ggplot2::ggsave(pdf_file, p,
                  width = width, height = height,
                  device = cairo_pdf,
                  bg = "transparent")
  saveRDS(p, rds_file)
  message("Saved panel: ", pdf_file)
  message("           : ", rds_file)
  invisible(list(pdf = pdf_file, rds = rds_file))
}

# --- SIFT boundary --------------------------------------------------------
# Whether a score of exactly 0.05 counts as tolerated is a convention, not a
# measurement. Ensembl reports SIFT to two decimal places, so a stored 0.05 is
# any true value in [0.045, 0.055), and this run's own raw VEP output contains
# both SIFT=deleterious(0.05) and SIFT=tolerated(0.05) -- VEP does not apply one
# reading consistently either. 750 variants sit exactly on the boundary.
#
# Defined once here so the comparison and the printed threshold cannot drift
# apart. The default reproduces the published figures exactly; set
# SIFT_TOLERATED_STRICT=TRUE to treat 0.05 as deleterious instead, which is the
# reading the Methods sentence describes.
SIFT_CUT <- 0.05

#' TRUE when the environment variable SIFT_TOLERATED_STRICT is TRUE, 1 or YES (in any
#' case), which makes a score of exactly `SIFT_CUT` deleterious. FALSE otherwise,
#' including when it is unset.
sift_strict_default <- function() {
  toupper(Sys.getenv("SIFT_TOLERATED_STRICT", "FALSE")) %in% c("TRUE", "1", "YES")
}

#' TRUE where `x` counts as tolerated under the active convention.
sift_tolerated <- function(x, strict = sift_strict_default()) {
  if (isTRUE(strict)) x > SIFT_CUT else x >= SIFT_CUT
}

#' The GraphQL filter for a deleterious SIFT score, under the active convention.
#' The R figures honour SIFT_TOLERATED_STRICT through this and `sift_tolerated()`.
#' The Python side (export_tables.py, neighbor_drill) and queries/queries.txt keep the
#' published convention as literals; tests/unit/test_sift_boundary.py fails if any of
#' those literals stops matching SIFT_CUT.
sift_gql_deleterious <- function(strict = sift_strict_default()) {
  sprintf("value: {%s: %s}", if (isTRUE(strict)) "_lte" else "_lt", SIFT_CUT)
}

#' Axis/bin labels that must agree with `sift_tolerated()`, since panels print
#' the threshold rather than merely using it.
sift_labels <- function(strict = sift_strict_default()) {
  if (isTRUE(strict)) list(tolerated = "SIFT>0.05",  deleterious = "SIFT\u22640.05")
  else                list(tolerated = "SIFT\u22650.05", deleterious = "SIFT<0.05")
}
