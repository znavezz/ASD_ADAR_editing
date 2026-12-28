"""Why does a variant's set of bystanders change between runs? Probe one variant.

Usage (on the database host): swap_probe.py NAME VARIANT_ID. Read-only on the published
database. The probe that found the shared-guide defect (docs/decisions/0010).
"""
from __future__ import annotations

import sys

import _path  # noqa: F401
from _db import databases, query_text


def main(name: str, variant_id: int) -> None:
    """Print five views of one variant, each from the published database and from the run.

    The variant itself, its guides, its bystanders per guide type, the other variants whose
    guide has the same sequence, and the bystanders stored under its guides, counted per
    variant they are filed under.
    """
    v = variant_id
    probes = {
        "variant": f"SELECT v.id, c.chr, c.start, v.ref, v.alt, g.strand, g.symbol FROM variants v JOIN coordinates c ON c.id=v.coordinate_id JOIN genes g ON g.ensg=v.gene_ensg WHERE v.id={v}",
        "its guides (type, variant_idx, sequence)": f"SELECT gu.type, vg.variant_idx, vg.edit_type, left(gu.sequence, 45) FROM variants_guides vg JOIN guides gu ON gu.id=vg.guide_id WHERE vg.variant_id={v} ORDER BY 1",
        "bystanders per guide type": f"SELECT gu.type, count(*), min(coalesce(b.genomic_position,b.cds_position)), max(coalesce(b.genomic_position,b.cds_position)) FROM bystanders b JOIN guides gu ON gu.id=b.guide_id WHERE b.variant_id={v} GROUP BY 1 ORDER BY 1",
        "other variants on the same guide sequence": f"SELECT vg2.variant_id, gu.type FROM variants_guides vg JOIN guides gu ON gu.id=vg.guide_id JOIN guides gu2 ON gu2.sequence=gu.sequence AND gu2.type=gu.type JOIN variants_guides vg2 ON vg2.guide_id=gu2.id WHERE vg.variant_id={v} AND vg2.variant_id<>{v} ORDER BY 1",
        "bystanders whose guide is this variant's but variant_id is not": f"SELECT b.variant_id, gu.type, count(*) FROM bystanders b JOIN guides gu ON gu.id=b.guide_id WHERE b.guide_id IN (SELECT guide_id FROM variants_guides WHERE variant_id={v}) GROUP BY 1,2 ORDER BY 1",
    }
    for label, sql in probes.items():
        for which, db in databases(name).items():
            out = query_text(db, sql, sep=" | ").strip()
            print(f"-- {label} [{which}]\n   " + (out.replace("\n", "\n   ") or "(none)"))


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]))
