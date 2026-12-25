"""The snapshot manifest's checksum says what the snapshot holds, not how it was pulled.

`scripts/verify_counts.py` pins `manifest.json` over its content. The time and the address of
the pull were always left out. The byte size of the compressed raw answer was not, and it
follows the order in which the database returns the lists inside a row, which differs from
one rebuild of the database to the next: two builds of one commit against two rebuilds gave
872,194 and 872,190 bytes for the same 9,962 variants (docs/decisions/0023).
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import verify_counts  # noqa: E402

MANIFEST = {
    "query_sha1": "07198d18c70fa8d5e6946e0a793b925055758601",
    "n_variants": 9962,
    "n_genes": 1061,
    "n_columns": 56,
    "consequence_counts": {"Missense": 6715, "Nonsense": 1186},
    "raw_rds_bytes": 872194,
    "rds_file": "df_cds.rds",
    "csv_file": "df_cds.csv",
    "raw_rds_file": "df_raw.rds.gz",
    "pulled_at": "2026-12-23 21:18:48 UTC",
    "hasura_url": "http://localhost:8789/v1/graphql",
}


def _checksum(tmp_path: Path, **changed: object) -> str:
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps({**MANIFEST, **changed}, indent=2) + "\n")
    return verify_counts.hash_file(path)[0]


def test_how_the_raw_answer_compressed_does_not_move_the_checksum(tmp_path: Path) -> None:
    assert _checksum(tmp_path) == _checksum(tmp_path, raw_rds_bytes=872190)


def test_when_and_from_where_it_was_pulled_do_not_move_the_checksum(tmp_path: Path) -> None:
    assert _checksum(tmp_path) == _checksum(
        tmp_path, pulled_at="2026-12-24 08:00:00 UTC", hasura_url="http://localhost:8801/v1/graphql")


def test_what_the_snapshot_holds_moves_the_checksum(tmp_path: Path) -> None:
    base = _checksum(tmp_path)
    assert base != _checksum(tmp_path, n_variants=9961)
    assert base != _checksum(tmp_path, query_sha1="0" * 40)
    assert base != _checksum(tmp_path, consequence_counts={"Missense": 6714, "Nonsense": 1187})
