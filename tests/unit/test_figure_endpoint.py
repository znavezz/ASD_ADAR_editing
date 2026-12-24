"""The figure tree names its database endpoint in one place.

`figures/_paths.R` defines it (`asd_hasura_url()`, overridden by `ASD_HASURA_URL`). Four
notebooks kept a copy of the address in their own header and read that instead, so pointing a
build at another database moved the scripts and left the snapshot, the funnel, the heatmap and
the off-target panels on the default one: half of a build from each database, with nothing to
say so.

Pure text. The notebooks are R and are not executed by this suite.
"""
from pathlib import Path

FIGURES = Path(__file__).resolve().parents[2] / "figures"
SOURCES = [p for p in FIGURES.rglob("*") if p.suffix.lower() in (".r", ".rmd", ".py", ".sh")]


def test_the_address_is_written_in_the_path_helper_only() -> None:
    assert len(SOURCES) > 20
    elsewhere = [str(p.relative_to(FIGURES)) for p in SOURCES
                 if p.name != "_paths.R" and ("8789" in p.read_text() or "/v1/graphql" in p.read_text())]
    assert not elsewhere, f"these name a database address of their own: {elsewhere}"


def test_a_notebook_without_an_address_of_its_own_uses_the_shared_one() -> None:
    notebooks = [p for p in SOURCES if p.suffix.lower() == ".rmd" and "hasura_url" in p.read_text()]
    assert len(notebooks) == 4, [p.name for p in notebooks]
    for path in notebooks:
        assert "asd_hasura_url()" in path.read_text(), f"{path.name} does not fall back to asd_hasura_url()"
