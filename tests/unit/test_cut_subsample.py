"""How the committed subsample is cut from the snapshot.

`tests/golden/test_cds_subsample.py` looks at the committed file. The code that cuts it,
`scripts/cut_subsample.py`, ran in no test: a change to it could only be seen by cutting
again from a snapshot that a clone does not have. Here it cuts from a made-up table.
"""
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import cut_subsample  # noqa: E402


def _table(rows: int = 400) -> pd.DataFrame:
    """A table with the columns the cut looks at. Row 137 alone is a start-lost variant on the
    minus strand, and row 301 alone escapes NMD."""
    number = pd.Series(range(1, rows + 1))
    table = pd.DataFrame({
        "id": number * 10, "REF": "G", "ALT": "A", "gene_strand": "+", "Consequence": "Missense", "SIFT_score": 0.5,
        "cds_position": number, "intron": None, "rs_id": "rs" + number.astype(str), "CLIN_SIG": None,
        "nmd_escaping_variant": False, "ref_codon_stop": "False", "alt_codon_stop": "False",
        "New_Consequence": "Missense", "position_in_codon": (number % 3) + 1, "sfari_gene_score": 1,
    })
    table.loc[136, ["gene_strand", "New_Consequence", "REF", "ALT"]] = ["-", "Start_lost", "C", "T"]
    table.loc[300, "nmd_escaping_variant"] = True
    return table.sample(frac=1, random_state=3).reset_index(drop=True)      # the cut must not depend on row order


def test_the_one_row_of_a_rare_kind_is_always_in_the_cut() -> None:
    sample = cut_subsample.build(_table(), 20)
    assert {1370, 3010} <= set(sample["id"]), "the only start-lost row and the only one that escapes NMD"
    assert cut_subsample.coverage_report(sample, _table()) == []


def test_the_cut_has_the_size_asked_for_and_is_sorted_by_id() -> None:
    sample = cut_subsample.build(_table(), 50)
    assert len(sample) == 50
    assert list(sample["id"]) == sorted(sample["id"]) and sample["id"].is_unique


def test_the_rest_of_the_cut_is_spread_over_the_whole_table() -> None:
    """Not the first rows: an even stride over the ids the strata did not take. The stride is
    a whole number, so the cut stops a little short of the last id."""
    sample = cut_subsample.build(_table(), 50)
    assert sample["id"].min() <= 20 and sample["id"].max() >= 3500
    gaps = sample["id"].diff().dropna()
    assert gaps.max() <= 120, "the cut leaves a stretch of the table out"


def test_two_cuts_of_one_table_are_the_same_whatever_order_its_rows_are_in() -> None:
    again = _table().sample(frac=1, random_state=11).reset_index(drop=True)
    assert cut_subsample.build(_table(), 50).to_csv(index=False) == cut_subsample.build(again, 50).to_csv(index=False)


def test_a_cut_that_misses_a_kind_the_table_has_is_reported() -> None:
    table = _table()
    without = table[table["id"] != 1370]
    assert cut_subsample.coverage_report(cut_subsample.build(without, 20), table) == [
        "fix_pattern_minus_strand", "consequence=Start_lost", "gene_strand=-"]


def test_the_check_refuses_a_committed_file_that_is_not_the_cut(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    snapshot, committed = tmp_path / "df_cds.csv", tmp_path / "cds_subsample.csv"
    _table().to_csv(snapshot, index=False)
    monkeypatch.setattr(cut_subsample, "SOURCE", snapshot)
    monkeypatch.setattr(cut_subsample, "TARGET", committed)
    monkeypatch.setattr(cut_subsample, "REPO_ROOT", tmp_path)
    assert cut_subsample.main(["--rows", "50"]) == 0
    assert cut_subsample.main(["--rows", "50", "--check"]) == 0
    committed.write_text(committed.read_text().replace("Missense", "Splice", 1))
    with pytest.raises(SystemExit, match="stale"):
        cut_subsample.main(["--rows", "50", "--check"])
