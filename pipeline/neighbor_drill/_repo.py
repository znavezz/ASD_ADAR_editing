"""Where the repository is, for the neighbor-drill pipelines.

Data paths such as "Resources/..." are relative to the repository root, two levels
above this package. `pipeline/` (one level up) is what goes on sys.path for the
`helpers` import; the two are different directories, and using one for both once
resolved Resources/ to pipeline/Resources/ nine hours into a run
(tests/unit/test_stage_imports.py).
"""
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def resolve(p):
    """`p` as an absolute path, relative paths taken from the repository root."""
    p = Path(p).expanduser()
    return p if p.is_absolute() else (REPO / p).resolve()
