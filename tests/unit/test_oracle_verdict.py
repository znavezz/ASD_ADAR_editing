"""The oracle reports a count that moved, and nothing when none did.

`verify` asks the database every operation of queries.txt and compares the answers with the
operation's own `# expect` annotations and with the committed baseline. Its parser and its
pinned numbers are tested; its verdict was not. Here the database is a stand-in that answers
from the committed baseline, with one value changed when asked to.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import verify_counts  # noqa: E402

BASELINE = json.loads(verify_counts.COUNTS_FILE.read_text())["results"]
QUERIES = verify_counts.parse_queries(verify_counts.QUERIES_FILE.read_text())


class Answers:
    """Stands in for the endpoint: each operation gets the counts the baseline records for it."""

    def __init__(self, change: tuple[str, str, int] | None = None, fails: str | None = None) -> None:
        self.change, self.fails, self.asked = change, fails, []

    def run(self, text: str) -> dict:
        name = next(query.name for query in QUERIES if query.text == text)
        self.asked.append(name)
        if name == self.fails:
            raise RuntimeError("the endpoint is down")
        counts = dict(BASELINE[name]["counts"])
        if self.change and self.change[0] == name:
            counts[self.change[1]] = self.change[2]
        answer: dict = {}
        for path, value in counts.items():
            *parents, last = path.split(".")
            node = answer
            for key in parents if len(parents) < 2 else parents[:-1]:
                node = node.setdefault(key, {})
            if len(parents) >= 2:                      # "<alias>.<operation>.<field>", an average or a maximum
                node.setdefault("aggregate", {}).setdefault(parents[-1], {})[last] = value
            else:
                node.setdefault(last, {}).setdefault("aggregate", {})["count"] = value
        return answer


def _verdict(answers: Answers) -> list[str]:
    results, problems = verify_counts.run_all(answers, QUERIES)
    return problems + verify_counts._verify_against_baseline(results)


def test_the_stand_in_answers_what_the_baseline_records() -> None:
    """Otherwise the tests below would say nothing: every recorded count has to come back."""
    results, _ = verify_counts.run_all(Answers(), QUERIES)
    assert {name: result["counts"] for name, result in results.items() if "counts" in result} == {
        name: result["counts"] for name, result in BASELINE.items() if "counts" in result}


def test_a_database_that_answers_the_baseline_gives_no_problem() -> None:
    answers = Answers()
    assert _verdict(answers) == []
    assert len(answers.asked) == 17, "one operation takes variables and is not asked"


@pytest.mark.parametrize("operation, alias", [
    ("VariantsAnalysis", "TreatableVariants"),                                                    # carries an annotation
    ("NonG2A_StopGained_0offTarget_Pass", "NonG2A_StopGained_Pass"),                              # shares its alias
    ("GnomadAF_MissenseOptimization", "Absent"),                                                  # baseline only
])
def test_one_count_off_by_one_is_reported_under_its_operation(operation: str, alias: str) -> None:
    problems = _verdict(Answers(change=(operation, alias, BASELINE[operation]["counts"][alias] + 1)))
    assert problems, "a count that moved went unreported"
    assert all(operation in problem for problem in problems), problems
    assert any(alias in problem for problem in problems), problems


def test_an_operation_that_fails_is_a_problem_and_the_others_are_still_asked() -> None:
    answers = Answers(fails="TreatableSubjects")
    problems = _verdict(answers)
    assert len(problems) == 1 and "TreatableSubjects" in problems[0] and "the endpoint is down" in problems[0]
    assert len(answers.asked) == 17
