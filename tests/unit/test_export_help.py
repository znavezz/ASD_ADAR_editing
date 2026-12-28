"""The help text of `scripts/export_tables.py` describes what the script does, and can be read.

Its module docstring is the `--help` text. It described an earlier version: two sets where
there are three, a default format the parser does not use, file names the script does not
write, and 1,092 variants for a set that holds 894. And the script loaded its environment
file before it looked at its arguments, so a clone with no `.env` could not print the help.
"""
import ast
import re
import shutil
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "export_tables.py"
SOURCE = SCRIPT.read_text()
HELP = ast.get_docstring(ast.parse(SOURCE)) or ""


def _in_a_clone_with_no_environment_file(tmp_path: Path, *arguments: str) -> subprocess.CompletedProcess:
    """Run a copy of the script from a tree that holds nothing else, as a fresh clone would."""
    (tmp_path / "scripts").mkdir()
    copy = shutil.copy(SCRIPT, tmp_path / "scripts" / "export_tables.py")
    return subprocess.run([sys.executable, str(copy), *arguments], capture_output=True, text=True,
                          cwd=tmp_path, timeout=180)


def _default(option: str) -> str:
    found = re.search(rf'add_argument\("{option}".*?default="(\w+)"', SOURCE, re.DOTALL)
    assert found, option
    return found.group(1)


def test_the_help_names_every_set_and_every_file_the_script_writes() -> None:
    sets = re.findall(r'"(\w+)": \{"where": \w+, "prefix": "(\w+)",\s*"xlsx": "([\w.]+)"', SOURCE)
    assert len(sets) == 3, "the scan no longer finds SETS"
    for name, prefix, workbook in sets:
        assert re.search(rf"\* {name}\b", HELP), f"the help does not describe the set {name}"
        assert prefix in HELP and workbook in HELP, f"the help does not name the files of {name}"


def test_the_help_states_the_defaults_the_parser_uses() -> None:
    assert f"--set; default {_default('--set')}" in HELP
    assert f"--format; default {_default('--format')}" in HELP
    usage = HELP[HELP.index("Usage:"):]
    assert "improve" in usage, "the usage line leaves a set out"


def test_the_help_gives_the_size_of_the_rescue_set_after_its_last_filter() -> None:
    """1,092 is the count before the variants that escape NMD are left out; the table holds 894."""
    assert "1092" not in HELP and "894" in HELP


def _list(name: str) -> list[str]:
    """A list the script defines at its top level, read from its source."""
    for node in ast.parse(SOURCE).body:
        if isinstance(node, ast.Assign) and any(getattr(target, "id", None) == name for target in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError(f"the script no longer defines {name}")


def test_the_help_names_the_columns_of_the_rescue_set_and_no_other() -> None:
    """It promised `rescue_resulting_codon` and `rescue_resulting_aa`, which no table carries."""
    assert set(re.findall(r"\brescue_\w+", HELP)) == set(_list("RESCUE_EXTRA_COLUMNS"))


def test_the_help_gives_a_base_only_to_columns_the_script_writes() -> None:
    """It gave `cds_position (1-based)` as a column; the script writes none of that name."""
    written = {column for column in _list("VARIANT_BASE_COLUMNS") + _list("BYSTANDER_TUPLE_HEADER")
               if column.endswith("(1-based)")}
    named = set(re.findall(r"\w+ \(1-based\)", HELP))
    assert named and named <= written, f"the help names {sorted(named - written)}, which the script does not write"


def test_the_help_names_the_fields_that_put_bystanders_in_transcript_order() -> None:
    """It named the bystander's id, which is fetched and never read."""
    order = [node for node in ast.parse(SOURCE).body
             if isinstance(node, ast.FunctionDef) and node.name == "_bystander_order"]
    assert order, "the script no longer defines _bystander_order"
    read = {call.args[0].value for call in ast.walk(order[0])
            if isinstance(call, ast.Call) and ast.unparse(call.func) == "b.get"}
    assert len(read) == 2, "the scan no longer finds the fields _bystander_order reads"
    said = next(part for part in HELP[:HELP.index("Usage:")].split(";") if "transcript order" in part)
    assert all(field in said for field in read) and not re.search(r"\bid\b", said), said


def test_the_help_prints_in_a_clone_with_no_environment_file(tmp_path: Path) -> None:
    run = _in_a_clone_with_no_environment_file(tmp_path, "--help")
    assert run.returncode == 0, run.stderr
    assert "--out-dir" in run.stdout and "TableS3_Missense_optimization_variants.csv" in run.stdout


def test_an_export_with_no_environment_file_refuses_before_it_creates_anything(tmp_path: Path) -> None:
    out = tmp_path / "tables"
    run = _in_a_clone_with_no_environment_file(tmp_path, "--out-dir", str(out))
    assert run.returncode != 0 and "Could not find .env file" in run.stderr
    assert not out.exists()
