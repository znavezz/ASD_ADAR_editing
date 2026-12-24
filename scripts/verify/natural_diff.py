"""Compare guides, guide links, bystanders and bystander consequences by what they are, not by id.

Usage (on the database host): natural_diff.py NAME

Serial ids depend on insertion order, which parallel inserts do not fix, so rows are keyed on
their content: a guide link by (variant, guide type, guide sequence); a bystander by that plus
its position; a bystander consequence by that plus the consequence name. Read-only on the
published database.
"""
from __future__ import annotations

import sys
from collections import Counter

from _db import databases, query

# name -> (SQL, number of leading key columns, names of the remaining columns)
SETS: dict[str, tuple[str, int, list[str]]] = {
    "variants_guides": ("""SELECT vg.variant_id, g.type, g.sequence, vg.variant_idx, coalesce(vg.edit_type::text,'NULL'),
                                  coalesce(vg.rescue_sift::text,'NULL'), g.hits_85, g.hits_90, g.hits_95, g.hits_100
                           FROM variants_guides vg JOIN guides g ON g.id = vg.guide_id""", 3,
                        ["variant_idx", "edit_type", "rescue_sift", "hits_85", "hits_90", "hits_95", "hits_100"]),
    "bystanders": ("""SELECT b.variant_id, g.type, g.sequence, b.in_cds, coalesce(b.genomic_position, b.cds_position),
                             coalesce(b.cds_position::text,'NULL'), coalesce(b.genomic_position::text,'NULL'),
                             coalesce(b.am_pathogenicity::text,'NULL'), coalesce(b.am_class,'NULL'),
                             coalesce(b.sift_score::text,'NULL'), coalesce(b.sift_prediction,'NULL'),
                             coalesce(rc.nt1::text||rc.nt2::text||rc.nt3::text,'NULL'), coalesce(ac.nt1::text||ac.nt2::text||ac.nt3::text,'NULL'),
                             coalesce(b.cadd_raw::text,'NULL'), coalesce(b.cadd_phred::text,'NULL'),
                             b.has_u_before, b.has_u_after
                      FROM bystanders b JOIN guides g ON g.id = b.guide_id
                      LEFT JOIN codons rc ON rc.id = b.ref_codon_id LEFT JOIN codons ac ON ac.id = b.alt_codon_id""", 5,
                   ["cds_position", "genomic_position", "am_pathogenicity", "am_class", "sift_score",
                    "sift_prediction", "ref_codon", "alt_codon", "cadd_raw", "cadd_phred", "has_u_before", "has_u_after"]),
    "bystanders_consequences": ("""SELECT b.variant_id, g.type, g.sequence, b.in_cds, coalesce(b.genomic_position, b.cds_position), c.name
                                   FROM bystanders_consequences bc JOIN bystanders b ON b.id = bc.bystander_id
                                   JOIN guides g ON g.id = b.guide_id JOIN consequences c ON c.id = bc.consequence_id""", 6, []),
}


def main(name: str) -> None:
    """Print, for each set in SETS, how the run called `name` differs from the published database.

    Rows are matched on the set's key columns. One summary line per set (rows and duplicate
    keys on each side, matched rows, rows found on one side only), then one line per differing
    column with examples. Where a key is duplicated, the last row read stands for it.
    """
    dbs = databases(name)
    for label, (sql, nkey, cols) in SETS.items():
        data: dict[str, tuple[dict[tuple[str, ...], list[str]], int, int]] = {}
        for which, db in dbs.items():
            rows = query(db, sql)
            keyed = Counter(tuple(r[:nkey]) for r in rows)
            dups = sum(n - 1 for n in keyed.values() if n > 1)
            data[which] = ({tuple(r[:nkey]): r[nkey:] for r in rows}, len(rows), dups)
        (p, pn, pd), (r, rn, rd) = data["published"], data["run"]
        only_p, only_r = set(p) - set(r), set(r) - set(p)
        diff: Counter[str] = Counter()
        examples: dict[str, list[tuple[object, ...]]] = {}
        for k in set(p) & set(r):
            for i, c in enumerate(cols):
                if p[k][i] != r[k][i]:
                    diff[c] += 1
                    examples.setdefault(c, []).append((k[0], k[1], k[3:], p[k][i], r[k][i]))
        print(f"== {label}: published {pn:,} rows ({pd} duplicate keys), run {rn:,} ({rd}); "
              f"matched {len(set(p) & set(r)):,}, only published {len(only_p):,}, only run {len(only_r):,}")
        for c, n in diff.most_common():
            print(f"   {c:18s} differs in {n:,} matched rows, e.g. {examples[c][:3]}")
        for side, keys in (("only published", only_p), ("only run", only_r)):
            if keys:
                print(f"   {side}: e.g. {[(k[0], k[1], k[3:]) for k in sorted(keys)[:4]]}")


if __name__ == "__main__":
    main(sys.argv[1])
