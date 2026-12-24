"""Would reading bystander CADD from the local file change any published value?

Usage (on the database host): bystander_cadd_check.py [--nulls-only]

Read-only on the published database. Looks every published bystander up in the local CADD
file and counts agreement; with --nulls-only it looks at the bystanders the published database
has no score for, and lists the ones the file does score. Evidence for docs/decisions/0011.
Needs pipeline/cadd_local.py (feature/land-perf onwards) and CADD_FILE, and TABIX_BIN when
tabix is not on PATH, in the main checkout's .env.test.
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

import _path  # noqa: F401
from _db import load_env, main_checkout, published, query

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "pipeline"))
try:
    import cadd_local  # noqa: E402
except ImportError:
    sys.exit("pipeline/cadd_local.py is not in this checkout: run this from feature/land-perf or later")

SQL = """
SELECT b.id, c.chr, b.genomic_position, g.strand, b.cadd_raw, b.cadd_phred
FROM bystanders b
JOIN variants v    ON v.id = b.variant_id
JOIN coordinates c ON c.id = v.coordinate_id
JOIN genes g       ON g.ensg = v.gene_ensg
WHERE b.genomic_position IS NOT NULL"""
DETAIL = """SELECT b.id, b.variant_id, gu.type, vg.edit_type, b.in_cds, c.chr, b.genomic_position, g.strand
FROM bystanders b JOIN guides gu ON gu.id = b.guide_id
JOIN variants_guides vg ON vg.guide_id = b.guide_id AND vg.variant_id = b.variant_id
JOIN variants v ON v.id = b.variant_id JOIN coordinates c ON c.id = v.coordinate_id JOIN genes g ON g.ensg = v.gene_ensg
WHERE b.id IN ({ids}) ORDER BY b.id"""
ALLELES = {"+": ("A", "G"), "-": ("T", "C")}   # an A-to-I edit, on the gene's strand
DELETERIOUS_PHRED = 25.0


def main(nulls_only: bool) -> None:
    """Look the published bystanders up in the local CADD file and print how the two compare.

    Counts the bystanders whose stored and local scores are identical, different, present on
    one side only or missing on both, and how many deleterious calls (PHRED >= 25) would flip.
    With `nulls_only`, only bystanders stored without a score are looked up, and the ones the
    file does score are listed.
    """
    env = load_env(main_checkout() / ".env.test")
    db = published()
    rows = query(db, SQL + (" AND b.cadd_phred IS NULL" if nulls_only else ""))
    print(f"published bystanders with a genomic position{' and no CADD' if nulls_only else ''}: {len(rows):,}")

    lookups: list[tuple[int, str, int, str, str]] = []
    stored: dict[int, tuple[float | None, float | None]] = {}
    for bid, chrom, pos, strand, raw, phred in rows:
        ref, alt = ALLELES[strand]
        lookups.append((int(bid), chrom, int(pos), ref, alt))
        stored[int(bid)] = (float(raw) if raw else None, float(phred) if phred else None)
    local = cadd_local.lookup_cadd(lookups, cadd_local.tabix_runner(env["CADD_FILE"], env.get("TABIX_BIN", "tabix")))

    verdict: Counter[str] = Counter()
    examples: list[tuple[object, ...]] = []
    for bid, (s_raw, s_phred) in stored.items():
        hit = local.get(bid)
        if s_phred is None and hit is None:
            verdict["both missing"] += 1
        elif hit is None:
            verdict["stored, not in local file"] += 1
        elif s_phred is None or s_raw is None:
            verdict["local only (stored NULL)"] += 1
        elif abs(hit["cadd_phred"] - s_phred) < 1e-9 and abs(hit["cadd_raw"] - s_raw) < 1e-9:
            verdict["identical"] += 1
        else:
            verdict["DIFFERENT"] += 1
            if len(examples) < 5:
                examples.append((bid, s_raw, s_phred, hit))
    for k, v in verdict.most_common():
        print(f"  {k:28s} {v:,}")
    for e in examples:
        print("  example:", e)
    flips = sum(1 for bid, (_, sp) in stored.items() if bid in local and sp is not None
                and (sp >= DELETERIOUS_PHRED) != (local[bid]["cadd_phred"] >= DELETERIOUS_PHRED))
    print(f"bystanders whose deleterious call (phred >= {DELETERIOUS_PHRED:g}) would flip: {flips}")

    if nulls_only:
        ids = [bid for bid in stored if bid in local]
        print("id\tvariant\tguide\tedit_type\tin_cds\tchr\tpos\tstrand\tlocal_phred")
        for row in query(db, DETAIL.format(ids=",".join(map(str, ids)) or "0")):
            print("\t".join(row) + "\t" + str(local[int(row[0])]["cadd_phred"]))


if __name__ == "__main__":
    main("--nulls-only" in sys.argv[1:])
