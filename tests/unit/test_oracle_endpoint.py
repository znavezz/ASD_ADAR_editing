"""The oracle asks the database that the environment file it is given names, and says which.

It took the port, the host and the secret from the process environment first, also when the
file named them. In a shell where an earlier command had left another stack's values exported,
`verify --env-file <file>` therefore judged that other stack and reported as if it were the
one named; and `verify` never printed the address it had asked.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import verify_counts  # noqa: E402


def _file(tmp_path: Path, **lines: str) -> Path:
    path = tmp_path / "stack.env"
    path.write_text("".join(f"{key}={value}\n" for key, value in lines.items()))
    return path


def test_what_the_file_names_wins_over_what_the_shell_exports(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for key, value in {"GRAPHQL_PORT": "9999", "SERVER_HOST": "another-host", "HASURA_ADMIN_SECRET": "of-the-shell"}.items():
        monkeypatch.setenv(key, value)
    hasura = verify_counts.connect(_file(tmp_path, GRAPHQL_PORT="8801", SERVER_HOST="127.0.0.1", HASURA_ADMIN_SECRET="of-the-file"))
    assert (hasura.url, hasura.secret) == ("http://127.0.0.1:8801/v1/graphql", "of-the-file")


def test_the_shell_supplies_only_what_the_file_does_not_name(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The secret is the usual case: a file without it, and the secret exported for this one command."""
    monkeypatch.setenv("HASURA_ADMIN_SECRET", "of-the-shell")
    monkeypatch.delenv("GRAPHQL_PORT", raising=False)
    monkeypatch.delenv("SERVER_HOST", raising=False)
    hasura = verify_counts.connect(_file(tmp_path, GRAPHQL_PORT="8801"))
    assert (hasura.url, hasura.secret) == ("http://127.0.0.1:8801/v1/graphql", "of-the-shell")


def test_the_oracle_says_which_address_it_asked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                capsys: pytest.CaptureFixture[str]) -> None:
    """`capture` records the address in counts.json; `verify` printed it nowhere."""
    monkeypatch.setattr(verify_counts, "run_all", lambda hasura, queries: ({}, ["stop here"]))
    file = _file(tmp_path, GRAPHQL_PORT="8801", SERVER_HOST="127.0.0.1", HASURA_ADMIN_SECRET="s")
    assert verify_counts.main(["verify", "--env-file", str(file), "--skip-artifacts"]) == 1
    assert "http://127.0.0.1:8801/v1/graphql" in capsys.readouterr().out
