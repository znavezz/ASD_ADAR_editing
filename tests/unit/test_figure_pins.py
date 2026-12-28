"""The comparison of a rebuild checks the pinned files its figure build wrote (issue 20).

`scripts/verify/figure_pins.py` belongs to the tools that judge a rebuild, and the commit
under test may be older than the tool. So it takes the checksums and the rule that hashes a
file from the commit's own checkout, and brings nothing but the loop.
"""
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

_spec = importlib.util.spec_from_file_location("figure_pins", ROOT / "scripts" / "verify" / "figure_pins.py")
assert _spec and _spec.loader
figure_pins = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(figure_pins)

SNAPSHOT = "Work/Intermediate_tables/00_db_snapshot/df_cds.csv"
MANIFEST = "Work/Intermediate_tables/00_db_snapshot/manifest.json"

# An oracle as an earlier commit might have had it: it hashes a manifest without its time.
ORACLE = '''
import hashlib, json
def hash_file(path):
    raw = path.read_bytes()
    if path.name == "manifest.json":
        raw = json.dumps({k: v for k, v in json.loads(raw).items() if k != "pulled_at"}, sort_keys=True).encode()
    return hashlib.sha256(raw).hexdigest(), 1
'''


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture()
def commit(tmp_path: Path) -> Path:
    """A checkout that pins a snapshot, its manifest, and one table no figure build writes."""
    code = tmp_path / "code"
    (code / "scripts").mkdir(parents=True)
    (code / "scripts" / "verify_counts.py").write_text(ORACLE)
    record = code / figure_pins.RECORD
    record.parent.mkdir(parents=True)
    snapshot, manifest, table = _sha(b"id\n1\n2\n"), _sha(json.dumps({"rows": 2}, sort_keys=True).encode()), _sha(b"table")
    record.write_text(f"# checksums\n{snapshot}  3  {SNAPSHOT}\n{manifest}  1  {MANIFEST}\n"
                      f"{table}  1  Output/TableS1_Fixable_variants.csv\n")
    return code


def _build(tmp_path: Path, snapshot: bytes | None = b"id\n1\n2\n", manifest: dict | None = None) -> Path:
    built = tmp_path / "figures"
    if snapshot is not None:
        (built / SNAPSHOT).parent.mkdir(parents=True, exist_ok=True)
        (built / SNAPSHOT).write_bytes(snapshot)
    (built / MANIFEST).parent.mkdir(parents=True, exist_ok=True)
    (built / MANIFEST).write_text(json.dumps(manifest or {"rows": 2, "pulled_at": "today"}))
    return built


def test_a_build_that_wrote_what_the_commit_pins_passes(commit: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The manifest carries the time of this pull, which the commit's own rule leaves out. The
    table under Output/ is not the figure build's to write and is not asked for."""
    built = _build(tmp_path)
    assert figure_pins.judge(commit, built) == [(SNAPSHOT, "identical"), (MANIFEST, "identical")]
    assert figure_pins.main([str(commit), str(built)]) == 0
    assert capsys.readouterr().out.count("identical to the committed checksum") == 2


def test_a_file_that_differs_fails_the_check(commit: Path, tmp_path: Path) -> None:
    built = _build(tmp_path, snapshot=b"id\n1\n3\n")
    assert figure_pins.judge(commit, built) == [(SNAPSHOT, "differs"), (MANIFEST, "identical")]
    assert figure_pins.main([str(commit), str(built)]) == 1


def test_a_file_the_build_did_not_write_fails_the_check(commit: Path, tmp_path: Path) -> None:
    built = _build(tmp_path, snapshot=None)
    assert figure_pins.judge(commit, built) == [(SNAPSHOT, "missing"), (MANIFEST, "identical")]
    assert figure_pins.main([str(commit), str(built)]) == 1


def test_what_the_snapshot_holds_is_checked_through_the_manifest(commit: Path, tmp_path: Path) -> None:
    built = _build(tmp_path, manifest={"rows": 3, "pulled_at": "today"})
    assert figure_pins.judge(commit, built) == [(SNAPSHOT, "identical"), (MANIFEST, "differs")]


def test_a_commit_that_pins_nothing_the_build_writes_does_not_pass_by_default(commit: Path, tmp_path: Path) -> None:
    (commit / figure_pins.RECORD).write_text("# checksums\n")
    assert figure_pins.main([str(commit), str(_build(tmp_path))]) == 1


def test_this_checkout_pins_three_files_a_figure_build_writes() -> None:
    recorded = [line.split(None, 2)[2].strip() for line in (ROOT / figure_pins.RECORD).read_text().splitlines()
                if line.strip() and not line.startswith("#")]
    assert len([rel for rel in recorded if rel.startswith(figure_pins.WRITTEN_BY_THE_BUILD)]) == 3
