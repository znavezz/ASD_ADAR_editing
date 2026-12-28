# Decision 0026: the treatability bars count every gene-sense G>A variant, synonymous ones included

**Date:** 2026-12-25 (recorded; the decision is as old as the panel) · **Status:** active · **Decided by:** the authors

## Why this is written down

A check before publication found that Figure 4A, right, and the text use two sets for "direct
repair" (issue 64). The text counts 2,421 variants: gene-sense G>A changes that are missense,
nonsense or splice. `figures/Figure_4/01_treatability_bar.R` puts every gene-sense G>A row of
the snapshot into the class "Direct Repair", 2,650 in all: the 2,421, and with them 228
synonymous variants and one start-lost. Asked whether the panel should be restricted, the
author answered that the wider set is what the authors chose.

## Decision

The panel stays as it is drawn. A synonymous G>A variant is counted as directly repairable on
purpose: a change that keeps the amino acid can still alter regulation at the level of the
sequence, and the same edit reverts it.

## What it means for a reader of the panel

| | all genes | the 20 genes drawn |
|---|---|---|
| gene-sense G>A variants, drawn as "Direct Repair" | 2,650 | 435 |
| of these: missense, nonsense or splice, the set the text counts | 2,421 | 426 |
| of these: synonymous | 228 | 9 |
| of these: start-lost | 1 | 0 |

The nine are in WDFY3 (2), ANK2, DSCAM, ARID1B, MED13L, POGZ, SHANK2 and TSC2 (1 each). Each
bar's full length is every row of the gene in the snapshot, the 42 synonymous ones of the
twenty genes included; 631 of the 1,660 variants drawn are in one of the three treatable
classes.

## Cost

- The class of the panel and the count of the text differ by 229 variants. The legend should
  say what the panel counts; the manuscript is not changed here.

## Rejected

- **Restricting the panel to the three consequence classes of the text.** It would move nine
  variants out of "Direct Repair" in the twenty genes and would not be what the authors mean.
