"""For a run: of the bystander fields that differ from published, how many were blank before?

Usage (on the database host): direction_check.py NAME. Read-only on the published database.
Evidence for docs/decisions/0011 and 0014: a field that only ever goes blank -> value is an
annotation source filling a gap, not changing an answer.
"""
from __future__ import annotations

import sys

import _path  # noqa: F401
from _db import databases, query

SQL = """SELECT b.variant_id, g.type, g.sequence, b.in_cds, coalesce(b.genomic_position, b.cds_position),
          coalesce(rc.nt1::text||rc.nt2::text||rc.nt3::text,'NULL'), coalesce(b.sift_score::text,'NULL'),
          coalesce(b.cadd_phred::text,'NULL'), coalesce(b.am_pathogenicity::text,'NULL')
       FROM bystanders b JOIN guides g ON g.id=b.guide_id LEFT JOIN codons rc ON rc.id=b.ref_codon_id"""


def main(name: str) -> None:
    """Print, for four bystander fields, which way the run called `name` differs from published.

    For the reference codon, SIFT, CADD and AlphaMissense: how many matched bystanders went
    from blank to a value, from a value to blank, and from one value to another. Then how many
    of the bystanders that gained a CADD score reach PHRED 25.
    """
    dbs = databases(name)
    p = {tuple(r[:5]): r[5:] for r in query(dbs["published"], SQL)}
    r = {tuple(x[:5]): x[5:] for x in query(dbs["run"], SQL)}
    shared = set(p) & set(r)
    for i, field in enumerate(["ref_codon", "sift_score", "cadd_phred", "am_pathogenicity"]):
        d = [(p[k][i], r[k][i]) for k in shared if p[k][i] != r[k][i]]
        filled = sum(1 for a, _ in d if a == "NULL")
        cleared = sum(1 for _, b in d if b == "NULL")
        print(f"  {field:16s} differ {len(d):4d}: blank->value {filled}, value->blank {cleared}, "
              f"value->other value {len(d) - filled - cleared}")
    cadd = [float(r[k][2]) for k in shared if p[k][2] == "NULL" and r[k][2] != "NULL"]
    print(f"  newly scored CADD >= 25: {sum(1 for c in cadd if c >= 25)}")


if __name__ == "__main__":
    main(sys.argv[1])
