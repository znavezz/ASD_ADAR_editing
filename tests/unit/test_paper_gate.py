"""The paper gate's rules, tested as rules: which pull requests may reach `main`.

`scripts/gate/check_pr.py` decides. These tests build pull requests by hand, so they run offline
and need no git history. docs/decisions/0015 states the rules in prose.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts" / "gate"))

import check_pr  # noqa: E402
from check_pr import GATE_LABEL, VALUES_LABEL, PullRequest, evaluate  # noqa: E402

ACCEPTED = (
    "# Decision 0099: corrected count\n\n**Date:** 2026-01-01 · **Status:** accepted by the "
    "authors · **Decided by:** the authors\n\n"
    "`TreatableVariants_NoDeleteriousBystander` moves from 891 to 889. "
    "TableS1_Fixable_variants.csv is regenerated.\n"
)
PROPOSED = ACCEPTED.replace("accepted by the authors", "proposed: awaiting the authors")
COUNTS = "tests/golden/oracle/counts.json"
ARTIFACTS = "tests/golden/oracle/artifacts.sha256"
ALIAS = "TreatableVariants_NoDeleteriousBystander"


def values_pr(**overrides: object) -> PullRequest:
    """A pull request that moves one published count, with every piece of evidence in place."""
    base: dict[str, object] = dict(
        changed=("pipeline/helpers.py", COUNTS, ARTIFACTS, "docs/decisions/0099-corrected-count.md"),
        labels=frozenset({VALUES_LABEL}),
        rebuild_status="success",
        counts_base={("Q", ALIAS): 891, ("Q", "TotalVariants"): 329279},
        counts_head={("Q", ALIAS): 889, ("Q", "TotalVariants"): 329279},
        artifacts_base={"Output/TableS1_Fixable_variants.csv": "aaa"},
        artifacts_head={"Output/TableS1_Fixable_variants.csv": "bbb"},
        decisions_added={"docs/decisions/0099-corrected-count.md": ACCEPTED},
    )
    base.update(overrides)
    return PullRequest(**base)  # type: ignore[arg-type]


def test_documentation_only_passes() -> None:
    assert evaluate(PullRequest(changed=("README.md", "TODO.md", "docs/decisions/0099-x.md"))) == []


@pytest.mark.parametrize("path", [
    "pipeline/phase2_db.py", "scripts/export_tables.py", "figures/_theme.R", "db/schema.sql",
    "docker-compose.yml", "environment.lock.txt", "reset_db.sh",
])
def test_code_a_run_depends_on_needs_a_rebuild(path: str) -> None:
    assert evaluate(PullRequest(changed=(path,)))
    assert evaluate(PullRequest(changed=(path,), rebuild_status="failure"))
    assert evaluate(PullRequest(changed=(path,), rebuild_status="success")) == []


@pytest.mark.parametrize("path", [
    ".github/workflows/paper-gate-guard.yml", "scripts/gate/check_pr.py",
    "scripts/verify/compare_run.sh", "scripts/verify_counts.py",
    "tests/golden/test_published_counts.py", "pytest.ini", "conftest.py", "Makefile",
])
def test_the_checks_change_only_with_the_gate_label(path: str) -> None:
    assert evaluate(PullRequest(changed=(path,), rebuild_status="success"))
    assert evaluate(PullRequest(changed=(path,), labels=frozenset({GATE_LABEL}))) == []


def test_a_fully_evidenced_value_change_passes() -> None:
    assert evaluate(values_pr()) == []


@pytest.mark.parametrize("overrides", [
    {"labels": frozenset()},
    {"rebuild_status": None},
    {"rebuild_status": "failure"},
    {"decisions_added": {}},
    {"decisions_added": {"docs/decisions/0099-corrected-count.md": PROPOSED}},
    {"decisions_added": {"docs/decisions/0099-corrected-count.md": ACCEPTED.replace("889", "888")}},
    {"decisions_added": {"docs/decisions/0099-corrected-count.md": ACCEPTED.replace(ALIAS, "it")}},
    {"decisions_added": {"docs/decisions/0099-corrected-count.md": ACCEPTED.replace("TableS1_", "T_")}},
    {"counts_head": {("Q", ALIAS): 889, ("Q", "TotalVariants"): 329278}},
    {"counts_head": {("Q", "TotalVariants"): 329279}},
])
def test_a_value_change_missing_any_evidence_is_rejected(overrides: dict[str, object]) -> None:
    assert evaluate(values_pr(**overrides))


def test_values_cannot_ride_in_on_the_gate_label() -> None:
    pr = values_pr(labels=frozenset({GATE_LABEL}))
    assert any(VALUES_LABEL in f for f in evaluate(pr))


def test_thousands_separators_do_not_matter() -> None:
    record = ACCEPTED.replace("891 to 889", "329,279 to 329_278").replace(ALIAS, "TotalVariants")
    pr = values_pr(
        counts_base={("Q", "TotalVariants"): 329279}, counts_head={("Q", "TotalVariants"): 329278},
        decisions_added={"docs/decisions/0099-corrected-count.md": record},
    )
    assert evaluate(pr) == []


QUERY = '''query Treatable {
  # how many variants ADAR could repair directly
  variants_aggregate(where: {note: {_eq: "a#b"}}) { aggregate { count } }
  # expect: 2421
}
'''


def test_rewording_a_comment_in_queries_is_not_a_value_change() -> None:
    reworded = QUERY.replace("how many variants", "the number of variants")
    assert check_pr.parse_query_file(QUERY) == check_pr.parse_query_file(reworded)
    pr = PullRequest(changed=("queries/queries.txt",),
                     queries_base=check_pr.parse_query_file(QUERY),
                     queries_head=check_pr.parse_query_file(reworded))
    assert evaluate(pr) == []


@pytest.mark.parametrize("edit", [("2421", "2420"), ('"a#b"', '"a#c"'), ("count", "sum")])
def test_editing_what_a_query_asks_or_expects_is_a_value_change(edit: tuple[str, str]) -> None:
    moved = QUERY.replace(*edit)
    pr = PullRequest(changed=("queries/queries.txt",), rebuild_status="success",
                     queries_base=check_pr.parse_query_file(QUERY),
                     queries_head=check_pr.parse_query_file(moved))
    assert any(VALUES_LABEL in f for f in evaluate(pr))


def test_prose_beside_code_needs_no_rebuild() -> None:
    assert evaluate(PullRequest(changed=("figures/README.md", "pipeline/NOTES.md"))) == []


def test_path_classes_do_not_overlap_by_accident() -> None:
    assert check_pr.is_values(COUNTS) and not check_pr.is_gate(COUNTS)
    assert check_pr.is_values("queries/queries.txt") and not check_pr.needs_rebuild("README.md")
    assert check_pr.is_gate("scripts/verify/new_run.sh")
    assert not check_pr.needs_rebuild("scripts/verify/new_run.sh")
    assert check_pr.needs_rebuild("scripts/run_pipeline.py")


def test_parsers_read_the_committed_files() -> None:
    counts = check_pr.parse_counts((REPO_ROOT / COUNTS).read_text())
    assert counts[("VariantsAnalysis", "TotalVariants")] == 329_279
    artifacts = check_pr.parse_artifacts((REPO_ROOT / ARTIFACTS).read_text())
    assert "Output/TableS1_Fixable_variants.csv" in artifacts
    assert all(len(sha) == 64 for sha in artifacts.values())


# The fifteen pinned values that share their alias with a later operation of counts.json. Read
# by alias alone, each was overwritten by that later one, so a change to it was never seen.
SHADOWED = [
    ("GnomadAF_DirectRepair", "Absent", 1058), ("GnomadAF_DirectRepair", "AF_below_1e4", 1160),
    ("GnomadAF_DirectRepair", "AF_1e4_to_1e3", 144), ("GnomadAF_DirectRepair", "AF_1e3_to_1e2", 42),
    ("GnomadAF_DirectRepair", "AF_1e2_to_5e2", 15), ("GnomadAF_DirectRepair", "AF_5e2_plus", 2),
    ("GnomadAF_DirectRepair", "Total", 2421),
    ("GnomadAF_MissenseOptimization", "Absent", 93), ("GnomadAF_MissenseOptimization", "AF_below_1e4", 53),
    ("GnomadAF_MissenseOptimization", "AF_1e4_to_1e3", 8), ("GnomadAF_MissenseOptimization", "AF_1e3_to_1e2", 4),
    ("GnomadAF_MissenseOptimization", "AF_1e2_to_5e2", 0), ("GnomadAF_MissenseOptimization", "AF_5e2_plus", 0),
    ("GnomadAF_MissenseOptimization", "Total", 158),
    ("NonG2A_StopGained_0offTarget_Pass", "NonG2A_StopGained_Pass", 681),
]


def _committed_counts(change: tuple[str, str, int] | None = None) -> dict[tuple[str, str], int]:
    """counts.json as the gate reads it, with one value replaced when `change` names it."""
    data = json.loads((REPO_ROOT / COUNTS).read_text())
    if change:
        operation, alias, value = change
        data["results"][operation]["counts"][alias] = value
    return check_pr.parse_counts(json.dumps(data))


def test_every_pinned_value_is_read_under_its_operation_and_its_alias() -> None:
    counts = _committed_counts()
    assert len(counts) == 48
    for operation, alias, value in SHADOWED:
        assert counts[(operation, alias)] == value
    assert counts[("NonG2A_StopGained_Pass", "NonG2A_StopGained_Pass")] == 894


@pytest.mark.parametrize("operation,alias,value", SHADOWED)
def test_a_change_to_a_value_that_shares_its_alias_is_seen(operation: str, alias: str, value: int) -> None:
    """The accepted record here names another count, so the rule has to fire for this one."""
    pr = values_pr(changed=(COUNTS, "docs/decisions/0099-corrected-count.md"),
                   counts_base=_committed_counts(), counts_head=_committed_counts((operation, alias, value + 1)),
                   artifacts_base={}, artifacts_head={})
    failures = evaluate(pr)
    assert len(failures) == 1 and f"`{alias}` of `{operation}`" in failures[0], failures


def test_a_shared_alias_has_to_be_named_with_its_operation() -> None:
    """`Absent` is the alias of three operations: a record that says only "Absent is now 1,059" names none of them."""
    def judged(record: str) -> list[str]:
        return evaluate(values_pr(
            changed=(COUNTS, "docs/decisions/0099-corrected-count.md"), artifacts_base={}, artifacts_head={},
            counts_base=_committed_counts(), counts_head=_committed_counts(("GnomadAF_DirectRepair", "Absent", 1059)),
            decisions_added={"docs/decisions/0099-corrected-count.md": record}))
    record = ACCEPTED.replace(f"`{ALIAS}` moves from 891 to 889", "`Absent` moves from 1,058 to 1,059")
    assert judged(record)
    assert judged(record.replace("`Absent`", "`Absent` of `GnomadAF_DirectRepair`")) == []


def _own_settings_only() -> dict[str, str]:
    """An environment in which git reads the repository's own configuration and no other."""
    return {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def _base_repo(path: Path) -> Path:
    """A throwaway repository with one base commit, to exercise the git layer."""
    def git(*args: str) -> None:
        subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True, env=_own_settings_only())
    path.mkdir(parents=True, exist_ok=True)
    git("init", "-q", "-b", "main")
    git("config", "user.email", "gate@example.invalid")
    git("config", "user.name", "gate test")
    (path / "tests/golden/oracle").mkdir(parents=True)
    (path / "pipeline").mkdir()
    (path / COUNTS).write_text(json.dumps({"results": {"Q": {"counts": {ALIAS: 891}}}}))
    (path / "pipeline/helpers.py").write_text("X = 1\n")
    (path / "README.md").write_text("readme\n")
    git("add", "-A")
    git("commit", "-q", "-m", "base")
    return path


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    return _base_repo(tmp_path)


def test_the_git_tests_do_not_read_the_users_git_configuration(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A user who signs every commit, with a key that is not on this machine, could not run them."""
    settings = tmp_path / "gitconfig"
    settings.write_text("[commit]\n\tgpgsign = true\n[user]\n\tsigningkey = 0000000000000000\n"
                        "[gpg]\n\tprogram = /nonexistent/gpg\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(settings))
    repo = _base_repo(tmp_path / "repo")
    assert _commit(repo, "docs", {"README.md": "changed\n"})


def _commit(repo: Path, branch: str, files: dict[str, str]) -> str:
    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(repo), *args], check=True, env=_own_settings_only(),
                              capture_output=True, text=True).stdout.strip()
    git("checkout", "-q", "-b", branch, "main")
    for path, text in files.items():
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text(text)
    git("add", "-A")
    git("commit", "-q", "-m", branch)
    return git("rev-parse", "HEAD")


def test_git_layer_reads_a_value_change(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    head = _commit(repo, "fix", {
        COUNTS: json.dumps({"results": {"Q": {"counts": {ALIAS: 889}}}}),
        "docs/decisions/0099-corrected-count.md": ACCEPTED,
    })
    monkeypatch.chdir(repo)
    pr = check_pr.load("main", head, frozenset({VALUES_LABEL}), "success")
    assert COUNTS in pr.changed
    assert (pr.counts_base[("Q", ALIAS)], pr.counts_head[("Q", ALIAS)]) == (891, 889)
    assert list(pr.decisions_added) == ["docs/decisions/0099-corrected-count.md"]
    assert evaluate(pr) == []
    assert check_pr.main(["check", "--base", "main", "--head", head]) == 1


def test_same_rebuild_inputs(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    docs = _commit(repo, "docs", {"README.md": "changed\n"})
    code = _commit(repo, "code", {"pipeline/helpers.py": "X = 2\n"})
    monkeypatch.chdir(repo)
    assert check_pr.same_rebuild_inputs("main", docs) == []
    assert check_pr.same_rebuild_inputs("main", code) == ["pipeline/helpers.py"]
