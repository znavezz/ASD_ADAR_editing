"""The CDS universe is written down twice. This fails when the two copies disagree.

`queries.txt` defines it for the oracle; `figures/ver1/00_prep_data.rmd` defines it again to
pull `df_cds`, which every figure reads. Both currently select the same 9,962 variants, and
nothing but this test says they must.

The failure it exists to catch is silent: edit the consequence list in one file and the
oracle still passes, every figure still renders, and the two answer different questions.
That is how 218 and 138 came to disagree in the first place - a classification that lived in
one place and was assumed to match another.

Pure text, no database. If it fails, do not edit a list to make it pass; work out which
definition is intended and change both together.
"""
import re
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[2]
QUERIES = _REPO / "queries" / "queries.txt"
PREP_DATA = _REPO / "figures" / "ver1" / "00_prep_data.rmd"

# The four filters that together define "a CDS variant in a SFARI gene".
_CLASS_SNV = re.compile(r'class:\s*\{\s*_eq:\s*"SNV"\s*\}')
_PROTEIN_CODING = re.compile(r'biotype:\s*\{\s*name:\s*\{\s*_eq:\s*"protein_coding"\s*\}')
_SFARI = re.compile(r'quantitative_score:\s*\{\s*name:\s*\{\s*_eq:\s*"SFARI Gene Score"\s*\}')
_CONSEQUENCE_IN = re.compile(
    r'consequence:\s*\{\s*name:\s*\{\s*_in:\s*\[([^\]]*)\]', re.DOTALL
)


def _consequence_sets(text: str) -> list[frozenset[str]]:
    """Every `consequence: {name: {_in: [...]}}` list in a block, as sets of names."""
    return [
        frozenset(re.findall(r'"([^"]+)"', match))
        for match in _CONSEQUENCE_IN.findall(text)
    ]


def _named_operation(text: str, name: str) -> str:
    """The body of one GraphQL operation, by brace matching from its `query <name>`."""
    start = re.search(rf"^\s*query\s+{re.escape(name)}\s*[({{]", text, re.MULTILINE)
    assert start, f"{name} is not in queries.txt"
    depth, index = 0, start.start()
    for index in range(start.start(), len(text)):
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                break
    return text[start.start(): index + 1]


def _prep_data_query() -> str:
    """The `variants_query <- '...'` literal that pulls df_cds."""
    text = PREP_DATA.read_text()
    match = re.search(r"variants_query\s*<-\s*'(.*?)'\s*$", text, re.DOTALL | re.MULTILINE)
    assert match, "variants_query is no longer a single-quoted literal in 00_prep_data.rmd"
    return match.group(1)


@pytest.fixture(scope="module")
def oracle_universe() -> frozenset[str]:
    """The consequence list the oracle's CDSVariants step selects on."""
    body = _named_operation(QUERIES.read_text(), "VariantsAnalysis")
    cds = body.index("CDSVariants:")
    sets = _consequence_sets(body[cds:])
    assert sets, "CDSVariants no longer filters on a consequence list"
    return sets[0]


def test_the_figures_and_the_oracle_select_the_same_consequences(oracle_universe):
    figure_sets = _consequence_sets(_prep_data_query())
    assert figure_sets, "00_prep_data.rmd no longer filters on a consequence list"
    assert figure_sets[0] == oracle_universe, (
        "The CDS universe has drifted.\n"
        f"  queries.txt CDSVariants : {sorted(oracle_universe)}\n"
        f"  figures/ver1/00_prep_data.rmd : {sorted(figure_sets[0])}\n"
        "Every figure reads df_cds from the second; every published count comes from the "
        "first. Decide which is intended and change both."
    )


def test_the_universe_is_the_seven_cds_consequences(oracle_universe):
    """Pinned so a change to the universe is deliberate rather than incidental."""
    assert oracle_universe == frozenset({
        "StopGained", "Missense", "Splice", "Frameshift",
        "Synonymous", "StartLost", "StopRetained",
    })


@pytest.mark.parametrize("pattern,label", [
    (_CLASS_SNV, 'class: {_eq: "SNV"}'),
    (_PROTEIN_CODING, "protein_coding biotype"),
    (_SFARI, "SFARI Gene Score"),
])
def test_both_definitions_carry_the_other_three_filters(pattern, label):
    """The consequence list is the likeliest to drift, but it is not the only filter."""
    body = _named_operation(QUERIES.read_text(), "VariantsAnalysis")
    assert pattern.search(body[body.index("CDSVariants:"):]), f"queries.txt lost {label}"
    assert pattern.search(_prep_data_query()), f"00_prep_data.rmd lost {label}"


def test_the_queries_added_for_clinvar_and_chd8_use_that_same_universe(oracle_universe):
    """They were written to reproduce figure numbers, so they must share the figure's set."""
    text = QUERIES.read_text()
    for name in ("ClinVar_Pathogenic_SFARI1", "CHD8_Breakdown"):
        sets = _consequence_sets(_named_operation(text, name))
        universe_sets = [s for s in sets if len(s) > 1]
        assert universe_sets, f"{name} no longer filters on a consequence list"
        for found in universe_sets:
            assert found == oracle_universe, (
                f"{name} selects {sorted(found)}, but the CDS universe is "
                f"{sorted(oracle_universe)}."
            )
