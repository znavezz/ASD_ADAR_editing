"""The snapshot every figure reads is pulled in a stated order.

`figures/prep/00_prep_data.rmd` pulls `df_cds` with one GraphQL query, and that query used to
name no order. Postgres then returns rows in whatever order they sit on disk, and a rebuild of
the database changes that: the database that replaced the May one on 2026-12-22 returned the
same 9,962 rows in another order. No value changed, but the checksum of `df_cds.csv` did, and
so did which of two overlapping points is drawn on top in Figure S1 (docs/decisions/0020).

Pure text, no database.
"""
import re
from pathlib import Path

PREP_DATA = Path(__file__).resolve().parents[2] / "figures" / "prep" / "00_prep_data.rmd"


def _variants_arguments() -> str:
    """The argument list of the top-level `variants(...)` selection in the snapshot query."""
    text = PREP_DATA.read_text()
    query = re.search(r"variants_query\s*<-\s*'(.*?)'\s*$", text, re.DOTALL | re.MULTILINE)
    assert query, "variants_query is no longer a single-quoted literal in 00_prep_data.rmd"
    body = query.group(1)
    start = body.index("variants(") + len("variants(")
    depth = 1
    for index in range(start, len(body)):
        depth += {"(": 1, ")": -1}.get(body[index], 0)
        if depth == 0:
            return body[start:index]
    raise AssertionError("unbalanced parentheses in variants_query")


def test_the_snapshot_query_orders_its_rows_by_variant_id() -> None:
    assert re.search(r"order_by:\s*\{\s*id:\s*asc\s*\}", _variants_arguments()), (
        "the df_cds query names no order, so the snapshot's row order is whatever the database "
        "returns, and it changes when the database is rebuilt"
    )
