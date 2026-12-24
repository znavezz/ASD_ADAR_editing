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


FIGURES = PREP_DATA.parents[1]
ROW_SELECTION = re.compile(r"(?<![\w.])(variants|genes)\(")


def _row_selections(text: str) -> list[tuple[str, str]]:
    """Every `variants(...)` or `genes(...)` selection in the text, with its argument list.

    Those are the selections that return rows. The aggregates and the lists nested inside a
    row have other names (`variants_aggregate`, `variants_consequences`)."""
    found = []
    for match in ROW_SELECTION.finditer(text):
        depth, start = 1, match.end()
        for index in range(start, len(text)):
            depth += {"(": 1, ")": -1}.get(text[index], 0)
            if depth == 0:
                found.append((match.group(1), text[start:index]))
                break
    return found


def test_a_selection_is_found_with_its_arguments() -> None:
    text = 'q <- "{ variants(where: {a: {_in: [1]}}, limit: 5) { id } genes(order_by: {ensg: asc}) { ensg } }"'
    assert _row_selections(text) == [("variants", "where: {a: {_in: [1]}}, limit: 5"), ("genes", "order_by: {ensg: asc}")]
    assert _row_selections("variants_aggregate(where: {}) variants_consequences(where: {})") == []


def test_every_query_of_the_figure_tree_that_returns_rows_names_an_order() -> None:
    """The same reason as for the snapshot, for every other pull: with no order the rows come
    back as they sit on disk, and the source-data files written from them change their row
    order with every rebuild of the database."""
    unordered = []
    sources = sorted(p for p in FIGURES.rglob("*") if p.suffix in (".R", ".rmd"))
    assert len(sources) > 20
    selections = 0
    for path in sources:
        for name, arguments in _row_selections(path.read_text()):
            selections += 1
            if "order_by" not in arguments:
                unordered.append(f"{path.relative_to(FIGURES)}: {name}(...)")
    assert selections >= 9, "the scan no longer finds the figure tree's queries"
    assert not unordered, f"these selections name no order: {unordered}"
