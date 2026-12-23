# The values reported before the shared-guide correction

This branch keeps the repository as it was on 22 December 2026, immediately before one defect
in the analysis was corrected. The correction moved five numbers that the manuscript draft
states, each by a very small amount, and changed no conclusion. This note says which numbers
moved, why, and how the new ones were established. It is written for a reader who does not
program.

The current state of the study is the
[`main`](https://github.com/znavezz/ASD_ADAR_editing/tree/main) branch. This branch is a
reference only: nothing here is maintained, and nothing here should be used to produce new
results.

## In short

For every variant the analysis designs a guide RNA and lists the other adenosines that the guide
would also expose to editing. Those are the variant's bystanders. A bystander counts as
deleterious when its predicted effect is harmful (a CADD score of 25 or more).

Some variants have exactly the same guide sequence as another variant. For those, the analysis
attached the bystanders to the wrong variant: one variant of the pair received both sets, and
the other received none. A variant with no bystanders on record looks safe, so a few variants
were counted as free of deleterious bystanders when each in fact has one or two.

Once every variant keeps its own bystanders, three counts drop by one or two variants, and two
standard deviations change in the second decimal place.

## The five values

| What is reported | Before | After |
|---|---|---|
| Directly correctable variants with no deleterious bystander, out of 2,421 | 891 (36.8%) | **889** (36.7%) |
| Nonsense-rescue variants with no deleterious bystander, out of 894 | 404 (45.2%) | **403** (45.1%) |
| The same, counted only among the 681 nonsense-rescue variants with no off-target | 315 | **314** |
| Adenosines per directly correctable variant, mean ± standard deviation | 5.08 ± 2.30 | 5.08 ± **2.29** |
| Deleterious bystanders per directly correctable variant, mean ± standard deviation | 1.35 ± 1.47 | 1.35 ± **1.46** |

- Both percentages in the first row round to 37%, the share quoted in the text.
- The third row is a supporting count that the repository checks. The manuscript quotes 404,
  not 315.
- The two means are unchanged at two decimals. Unrounded, the mean number of adenosines goes
  from 5.0772 to 5.0797 and its standard deviation from 2.2985 to 2.2934; the mean number of
  deleterious bystanders goes from 1.3482 to 1.3474 and its standard deviation from 1.4694 to
  1.4637.

Nothing else that the manuscript counts has changed: the filtering funnel (329,279 variants
down to 9,962), the 2,421 directly correctable variants and the 1,923 of them with no
off-target, the 894 nonsense-rescue variants and the 681 of them with no off-target, and the
158 missense-optimization variants are all as before.

## The figure

The bar chart of deleterious bystanders per directly correctable variant prints a count above
each bar. (It is panel E of Figure 2 as this repository composes the figures; the decision
records cite it as Figure 1F.) Four of its six counts change:

| Deleterious bystanders | Before | After |
|---|---|---|
| 0 | 891 | **889** |
| 1 | 636 | **638** |
| 2 | 425 | 425 |
| 3 | 246 | 246 |
| 4 | 130 | **131** |
| 5 or more | 93 | **92** |

Two variants move from the first bar to the second, and one moves from the last bar to the
fifth. No other figure draws bystander counts.

## The rows of the supplementary tables that changed

Ten rows change, and only in their bystander columns. Positions are on GRCh37. "Deleterious"
is the number of listed bystanders with a CADD score of 25 or more.

**Table S1, directly correctable variants**

| Variant id | Gene | Change | Bystanders | Deleterious | Shares its guide with |
|---|---|---|---|---|---|
| 276683 | SCN2A | chr2:166,245,546 G>A | 0 to 6 | 0 to 1 | a second change at the same position (G>T) |
| 276695 | SCN2A | chr2:166,245,633 G>A | 0 to 4 | 0 to 1 | the SCN1A variant in the next row |
| 276892 | SCN1A | chr2:166,848,438 C>T | 8 to 4 | 8 to 4 | the SCN2A variant in the row above |

**Table S2, nonsense-rescue variants**

| Variant id | Gene | Change | Bystanders | Deleterious | Shares its guide with |
|---|---|---|---|---|---|
| 140685 | CHD8 | chr14:21,899,618 G>T | 0 to 8 | 0 to 0 | the next row (same position, G>C) |
| 140686 | CHD8 | chr14:21,899,618 G>C | 16 to 8 | 0 to 0 | the row above |
| 273313 | MBD5 | chr2:149,226,891 C>G | 0 to 6 | 0 to 2 | the next row (same position, C>A) |
| 273314 | MBD5 | chr2:149,226,891 C>A | 12 to 6 | 4 to 2 | the row above |
| 291768 | CSNK2A1 | chr20:468,128 G>A | 14 to 7 | 8 to 4 | a variant in the related gene CSNK2A3 |

**Table S3, missense-optimization variants**

| Variant id | Gene | Change | Bystanders | Deleterious | Shares its guide with |
|---|---|---|---|---|---|
| 332943 | CACNA2D3 | chr3:54,925,426 C>G | 2 to 1 | 2 to 1 | a second change at the same position (C>T) |
| 411414 | NSD1 | chr5:176,562,607 T>C | 0 to 7 | 0 to 1 | a second change at the same position (T>G) |

How each reported value follows from these rows:

- **891 to 889.** The two SCN2A variants 276683 and 276695 each had no bystander on record,
  and each in fact has one deleterious bystander. Both leave the group.
- **404 to 403, and 315 to 314.** The MBD5 variant 273313 had no bystander on record, in fact
  has two deleterious ones, and has no off-target. It leaves both groups.
- **The standard deviations.** Variants that had lost their bystanders regain them, and
  variants that carried a doubled set lose the copies, so the spread narrows slightly. Across
  Table S1 the total number of adenosines goes from 12,292 to 12,298, and the total number of
  deleterious bystanders from 3,264 to 3,262.

## Why it happened

A guide is the 41-nucleotide sequence around a variant. Two different variants can have the
same 41 nucleotides around them. In this study 263 variants share a guide with at least one
other variant. They form 117 groups, most of them pairs:

- two different changes at the same position, as in CHD8 and MBD5 above (19 groups);
- variants in different genes whose sequence is identical at that place, either related genes
  such as SCN1A and SCN2A or repeated sequence in the genome (96 groups);
- two positions in the same gene (2 groups).

The database stores each distinct guide once, which is as intended. The mistake was in the
step that links bystanders to variants. It looked variants up by their guide sequence, so
where several variants shared a guide, only the one handled last kept its bystanders, and it
received them once for every variant in the group.

Which variant came last depended on the order in which parallel jobs happened to finish, so it
could differ from one run of the analysis to the next. The values reported before came from a
single run in May 2026. A repeat of that run could have given slightly different values, and
that is why the defect could not be left in place.

In the May database the defect left 157 links between a variant and a guide with no
bystanders, and 128 with every bystander duplicated (694 duplicate rows), across the 140
guides those groups store. Most of the variants concerned are outside the three supplementary
tables, which is why only ten rows change.

## How the corrected values were established

1. **November 2026.** The whole analysis was rebuilt from the raw inputs four times. Every
   reported number was reproduced each time, but between 50 and 191 bystanders were attached
   to different variants from one rebuild to the next. That inconsistency exposed the defect.
2. **10 December 2026.** The defect was fixed and its effect measured against the May
   database: the five values above, and no other.
3. **21 and 22 December 2026.** With the fix in place, the analysis was rebuilt from an empty
   database three more times (the rebuilds are labelled sg18a, sg18b and sg18c in the lab's
   records). All three gave the same three supplementary tables, identical byte for byte, and
   the same five values. The first was run before the expected values were updated, so it
   shows the new values against the old expectations. The second and third were run with the
   corrected expectations and agree with them in full.
4. **21 December 2026.** The author accepted the corrected values. They were merged into
   `main` on 22 December (pull request 18), and the database from the third rebuild replaced
   the May database as the one the repository calls published.

The May database is kept, as a data directory and as a separate dump, so the earlier values
can still be derived from it.

## What this branch contains

The repository at commit `6a2e869`, the last state of `main` before the correction, plus this
note and a pointer to it at the top of the README. Its record of expected values says 891,
404 and 315, and 2.30 and 1.47, and those are the values it gives when checked against the
May database.

It should not be used to rebuild the database. Built from the raw inputs, this code can assign
the bystanders of a shared guide differently each time, which is the defect described above.

## Where to read more

On `main`:

- [Decision 0010](https://github.com/znavezz/ASD_ADAR_editing/blob/main/docs/decisions/0010-shared-guide-bystanders.md):
  the technical record of the defect, the fix and its measured effect.
- [Decision 0009](https://github.com/znavezz/ASD_ADAR_editing/blob/main/docs/decisions/0009-rebuild-from-scratch-verified.md):
  the rebuilds that exposed it.
- [Decision 0019](https://github.com/znavezz/ASD_ADAR_editing/blob/main/docs/decisions/0019-published-database-rebuilt.md):
  the replacement of the published database.
- [Issue 28](https://github.com/znavezz/ASD_ADAR_editing/issues/28): each place where the
  manuscript has to follow.
