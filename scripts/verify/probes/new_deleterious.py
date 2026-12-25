"""Bystanders a run scores at CADD >= 25 with a score that differs from the published one.

Usage (on the database host): new_deleterious.py NAME. Read-only on the published database.
Evidence for docs/decisions/0011: whether a newly scored bystander reaches a published table.
"""
from __future__ import annotations

import sys

import _path  # noqa: F401
from _db import databases, published_table_variants, query

SQL = """SELECT b.variant_id, g.type, g.sequence, b.in_cds, coalesce(b.genomic_position, b.cds_position),
          coalesce(b.cadd_phred::text,'NULL'), coalesce(vg.edit_type::text,'')
       FROM bystanders b JOIN guides g ON g.id=b.guide_id
       JOIN variants_guides vg ON vg.guide_id=b.guide_id AND vg.variant_id=b.variant_id"""


def main(name: str) -> None:
    """Print every bystander that the run called `name` scores at CADD >= 25 with a score that
    differs from the published one (a published blank included), and the published tables its
    variant is in."""
    dbs = databases(name)
    p = {tuple(r[:5]): r[5] for r in query(dbs["published"], SQL)}
    r = {tuple(x[:5]): (x[5], x[6]) for x in query(dbs["run"], SQL)}
    tables = published_table_variants()
    for k in sorted(set(p) & set(r)):
        phred, edit_type = r[k]
        if p[k] != phred and phred != "NULL" and float(phred) >= 25:
            print("variant", k[0], k[1], "in_cds", k[3], "pos", k[4], "new phred", phred, edit_type,
                  "| in a published table:", [t[:7] for t, ids in tables.items() if k[0] in ids] or "none")


if __name__ == "__main__":
    main(sys.argv[1])
