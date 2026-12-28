"""The snapshot every figure reads is pulled in a stated order.

`figures/prep/00_prep_data.rmd` pulls `df_cds` with one GraphQL query, and that query used to
name no order. Postgres then returns rows in whatever order they sit on disk, and a rebuild of
the database changes that: the database that replaced the May one on 2026-12-22 returned the
same 9,962 rows in another order. No value changed, but the checksum of `df_cds.csv` did, and
so did which of two overlapping points is drawn on top in Figure S1 (docs/decisions/0020).

The lists inside a row are the same story one level down. A variant's papers and its ClinVar
values are joined into one cell of `df_cds.csv` in the order they arrive, and nothing named
that order either: three databases happened to return them alike, while a variant's
consequence terms came back in another order from one of them (docs/decisions/0023).

Pure text, no database.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PREP_DATA = ROOT / "figures" / "prep" / "00_prep_data.rmd"


def _snapshot_query() -> str:
    text = PREP_DATA.read_text()
    query = re.search(r"variants_query\s*<-\s*'(.*?)'\s*$", text, re.DOTALL | re.MULTILINE)
    assert query, "variants_query is no longer a single-quoted literal in 00_prep_data.rmd"
    return query.group(1)


def _variants_arguments() -> str:
    """The argument list of the top-level `variants(...)` selection in the snapshot query."""
    body = _snapshot_query()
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


def _lists_of_a_row() -> set[str]:
    """The name of every list a row can carry: the array relationships Hasura tracks."""
    found: set[str] = set()

    def walk(node: object) -> None:
        if isinstance(node, dict):
            found.update(r["name"] for r in node.get("array_relationships", []))
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(json.loads((ROOT / "db" / "hasura_metadata.json").read_text()))
    return found


def _selections(text: str, names: set[str]) -> list[tuple[str, str]]:
    """Every selection of one of `names` in the text, with its argument list ("" when it has none).

    A selection is the name followed by its arguments in parentheses, or straight by the opening
    brace of what it selects. The same name followed by a colon is a filter on that list inside
    a `where`, and an alias is the name before the colon, not after it. Parentheses that do not
    open with an argument name and a colon are prose ("variants (the treatable ones)")."""
    found = []
    for match in re.finditer(r"(?<![\w.])(" + "|".join(sorted(names, key=len, reverse=True)) + r")\s*([({])", text):
        if match.group(2) == "{":
            found.append((match.group(1), ""))
            continue
        depth, start = 1, match.end()
        for index in range(start, len(text)):
            depth += {"(": 1, ")": -1}.get(text[index], 0)
            if depth == 0:
                if re.match(r"\s*\w+\s*:", text[start:index]):
                    found.append((match.group(1), text[start:index]))
                break
    return found


def test_a_selection_is_found_with_its_arguments() -> None:
    text = 'q <- "{ variants(where: {a: {_in: [1]}}, limit: 5) { id } genes (order_by: {ensg: asc}) { ensg } variants { id } }"'
    assert _selections(text, {"variants", "genes"}) == [
        ("variants", "where: {a: {_in: [1]}}, limit: 5"), ("genes", "order_by: {ensg: asc}"), ("variants", "")]
    assert _selections("# the variants (treatable ones) of these genes (from the cache)", {"variants", "genes"}) == []
    assert _selections("variants_aggregate(where: {}) variants_consequences(where: {})", {"variants", "genes"}) == []
    filtered = "variants(where: {variants_papers: {paper_id: {_eq: 1}}}) { mine: variants_papers { paper_id } }"
    assert _selections(filtered, {"variants_papers"}) == [("variants_papers", "")], "a filter is not a selection"


def test_every_list_inside_a_snapshot_row_names_an_order() -> None:
    """Seven lists come back inside each row. Two of them reach `df_cds.csv` in the order they
    arrive (`paper_keys`, `CLIN_SIG`), and the raw answer holds all seven as they arrive."""
    lists = [found for found in _selections(_snapshot_query(), _lists_of_a_row()) if found[0] != "variants"]  # the rows themselves
    assert sorted(name for name, _ in lists) == [
        "genes_qualitative_scores", "genes_quantitative_scores", "variants_consequences", "variants_papers",
        "variants_qualitative_scores", "variants_quantitative_scores", "variants_subjects"]
    unordered = [name for name, arguments in lists if "order_by" not in arguments]
    assert not unordered, f"these lists of the snapshot query name no order: {unordered}"


def test_every_query_of_the_figure_tree_that_returns_rows_names_an_order() -> None:
    """The same reason as for the snapshot, for every other pull: with no order the rows come
    back as they sit on disk, and the source-data files written from them change their row
    order with every rebuild of the database."""
    unordered = []
    sources = sorted(p for p in FIGURES.rglob("*") if p.suffix in (".R", ".rmd"))
    assert len(sources) > 20
    selections = 0
    for path in sources:
        for name, arguments in _selections(path.read_text(), {"variants", "genes"}):
            selections += 1
            if "order_by" not in arguments:
                unordered.append(f"{path.relative_to(FIGURES)}: {name}(...)")
    assert selections == 10, "the scan finds another number of row selections than the figure tree holds"
    assert not unordered, f"these selections name no order: {unordered}"


def test_the_heatmap_orders_the_tissues_of_each_gene() -> None:
    """Its rows are genes, and each carries the list the heatmap is drawn from."""
    heatmap = (FIGURES / "prep" / "Figure_3" / "00_panel_brain_heatmap.rmd").read_text()
    assert [arguments for _, arguments in _selections(heatmap, {"gene_expressions"}) if "order_by" not in arguments] == []
    assert _selections(heatmap, {"gene_expressions"}), "the heatmap no longer asks for gene_expressions"
