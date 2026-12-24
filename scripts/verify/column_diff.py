"""Which columns differ between a verification run and the published database, and in how many rows.

Usage (on the database host): column_diff.py NAME TABLE [TABLE ...]

Read-only on the published database. Rows are matched on `id` where both sides assign the same
ids, else on the columns given in KEYS below.
"""
from __future__ import annotations

import sys
from collections import Counter

from _db import databases, query, query_text

KEYS: dict[str, list[str]] = {
    "variants_guides": ["variant_id", "guide_id"],
    "bystanders_consequences": ["bystander_id", "consequence_id"],
}


def main(name: str, tables: list[str]) -> None:
    """Print, for each table, how the run called `name` differs from the published database.

    One summary line per table (rows on each side, rows found on one side only), then one
    line per differing column with the number of matched rows that differ and two examples.
    Every value is compared as text, with NULL spelled out.
    """
    dbs = databases(name)
    for t in tables:
        cols = query_text(dbs["published"], "SELECT column_name FROM information_schema.columns "
                          f"WHERE table_schema='public' AND table_name='{t}' ORDER BY ordinal_position").split()
        key = KEYS.get(t, ["id"])
        rows: dict[str, dict[tuple[str, ...], dict[str, str]]] = {}
        for which, db in dbs.items():
            select = ", ".join(f"coalesce({c}::text, 'NULL')" for c in cols)
            rows[which] = {}
            for line in query(db, f"SELECT {select} FROM public.{t}"):
                values = dict(zip(cols, line))
                rows[which][tuple(values[k] for k in key)] = values
        p, r = rows["published"], rows["run"]
        only_p, only_r = set(p) - set(r), set(r) - set(p)
        diff: Counter[str] = Counter()
        examples: dict[str, list[tuple[object, ...]]] = {}
        for k in set(p) & set(r):
            for c in cols:
                if p[k][c] != r[k][c]:
                    diff[c] += 1
                    examples.setdefault(c, []).append((k, p[k][c], r[k][c]))
        print(f"== {t}: {len(p):,} published / {len(r):,} run rows; only published {len(only_p):,}, only run {len(only_r):,}")
        for c, n in diff.most_common():
            print(f"   {c:28s} differs in {n:,} rows   e.g. {examples[c][:2]}")
        if only_r:
            print(f"   e.g. only in run: {[r[k] for k in list(only_r)[:2]]}")
        if only_p:
            print(f"   e.g. only published: {[p[k] for k in list(only_p)[:2]]}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
