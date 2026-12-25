"""Which variants does the shared-guide defect touch in the published database, and does it
reach a published table?

Usage (on the database host): shared_guide_impact.py. Read-only. Evidence for
docs/decisions/0010.
"""
from __future__ import annotations

from collections import defaultdict

import _path  # noqa: F401
from _db import published, published_table_variants, query

SQL = """
WITH shared AS (
  SELECT guide_id FROM variants_guides GROUP BY guide_id HAVING count(DISTINCT variant_id) > 1)
SELECT vg.guide_id, g.type, vg.variant_id, coalesce(vg.edit_type::text, ''),
       (SELECT count(*) FROM bystanders b WHERE b.guide_id = vg.guide_id AND b.variant_id = vg.variant_id),
       (SELECT count(DISTINCT coalesce(b.genomic_position, b.cds_position)) FROM bystanders b
         WHERE b.guide_id = vg.guide_id AND b.variant_id = vg.variant_id)
FROM variants_guides vg JOIN guides g ON g.id = vg.guide_id
WHERE vg.guide_id IN (SELECT guide_id FROM shared)
ORDER BY vg.guide_id, vg.variant_id"""


def main() -> None:
    """Print what the shared-guide defect did to the published database.

    Counts the guides linked to more than one variant, the variant-guide links left with no
    bystanders, and the links holding more bystander rows than distinct positions. Then, for
    each published table, lists which of its variants are among them.
    """
    groups: dict[tuple[str, str], list[tuple[str, str, int, int]]] = defaultdict(list)
    for gid, gtype, vid, edit_type, n, ndistinct in query(published(), SQL):
        groups[(gid, gtype)].append((vid, edit_type, int(n), int(ndistinct)))

    lost: set[tuple[str, str, str]] = set()
    doubled: set[tuple[str, str, str]] = set()
    unaffected = 0
    for (_, gtype), members in groups.items():
        for vid, edit_type, n, ndistinct in members:
            if n == 0:
                lost.add((vid, gtype, edit_type))
            elif n > ndistinct:
                doubled.add((vid, gtype, edit_type))
        if all(n > 0 and n == nd for _, _, n, nd in members):
            unaffected += 1

    print(f"guides shared by more than one variant: {len(groups)} "
          f"({sum(1 for k in groups if k[1] == 'pre_mRNA')} pre_mRNA, "
          f"{sum(1 for k in groups if k[1] == 'mature_mRNA')} mature_mRNA)")
    print(f"  variant-guide links with NO bystanders: {len(lost)}; with every bystander DUPLICATED: "
          f"{len(doubled)}; groups unaffected: {unaffected}")
    for table, ids in published_table_variants().items():
        l = sorted({v for v, _, _ in lost if v in ids})
        d = sorted({v for v, _, _ in doubled if v in ids})
        print(f"  {table}: {len(ids)} variants; lost bystanders: {len(l)} {l[:12]}; duplicated: {len(d)} {d[:12]}")


if __name__ == "__main__":
    main()
