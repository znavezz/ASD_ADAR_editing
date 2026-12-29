# Figure legend

**Status: supporting analysis, not a manuscript figure** (docs/decisions/0008). The audited
draft contains no allele-frequency figure, so this panel is not built by `run_all_figures.R`.
It is kept complete, with its legend and Methods sentences, in case a reviewer asks.

Text for the manuscript. Everything here was deliberately kept off the plot itself, so the
panel carries only the data and the legend carries the qualifications.

---

**Figure X. Population allele frequency of variants amenable to ADAR-mediated RNA editing.**
Distribution of gnomAD exome allele frequency across the three editing classes: directly
correctable G>A variants (Direct Repair, n = 2,421), non-G>A nonsense variants amenable to
stop-codon recoding (Nonsense Rescue, n = 894), and non-G>A missense variants amenable to
alternative codon editing (Missense Optimization, n = 158). Bars show the proportion of each
class falling in each frequency band; bands are ordered from rarest (left) to most common
(right) and are closed below and open above, so a variant at exactly 0.001 falls in the
0.001 ≤ AF < 0.01 band. Variants not observed in gnomAD are shown separately in grey rather than as a
frequency, since absence from a population reference is evidence of rarity rather than a
missing measurement. Allele frequencies are gnomAD exomes r2.1, obtained from the Ensembl VEP
GRCh37 cache. Exome frequencies are the appropriate reference here because every analysed
variant lies in coding sequence or a splice site, and the gnomAD exome cohort (~125,700
individuals) is roughly eightfold larger than the genome cohort (~15,700). gnomAD genome
frequencies were requested but returned empty by this cache for every variant, so "absent
from gnomAD" should be read as not observed among the exome cohort. Across all three classes the
large majority of variants are absent from gnomAD or present below 0.01%: 91.6% for Direct
Repair, 97.2% for Nonsense Rescue and 92.4% for Missense Optimization. Seventeen Direct Repair
variants (0.7%) exceed a frequency of 1%, of which two exceed 5% - the threshold at which
population frequency alone is considered evidence against pathogenicity (ACMG BA1). Neither
amino acid-level class contains a variant above 1%.

---

## Numbers quoted above, for checking

| Class | n | Absent | AF < 0.0001 | 0.0001 ≤ AF < 0.001 | 0.001 ≤ AF < 0.01 | AF ≥ 0.01 | absent or AF < 0.0001 |
|---|---|---|---|---|---|---|---|
| Direct Repair | 2,421 | 1,058 | 1,160 | 144 | 42 | 17 | **91.6%** |
| Nonsense Rescue | 894 | 669 | 200 | 20 | 5 | 0 | **97.2%** |
| Missense Optimization | 158 | 93 | 53 | 8 | 4 | 0 | **92.4%** |

Of the 17 Direct Repair variants at >= 0.01, two are at >= 0.05.

From the repository root, run
`ASD_PAPER_ROOT="$PWD" Rscript figures/Figure_gnomAD/00_af_distribution.R`.
The per-band counts are written alongside the figure in `Output/Supporting_figures/`
as `Figure_gnomAD_AF_distribution_data.csv`.

## If this becomes a manuscript figure

Two sentences would belong in the Methods, since neither is visible from the panel:

  * Allele frequencies were taken from the gnomAD exome fields of the Ensembl VEP annotation
    (r2.1, GRCh37 cache). The cache declares gnomAD genome fields but returned no values for
    them: of 199,877 annotation rows inspected, 21,461 carried an exome frequency and none a
    genome frequency. Exomes are in any case the better-powered reference for coding variants.
  * Variants absent from gnomAD were retained and analysed as a distinct category; allele
    frequency was not used to filter any variant set.
