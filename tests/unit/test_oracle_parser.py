"""Unit tests for the queries.txt parser used by scripts/verify_counts.py.

These are pure-text tests: no Hasura, no network, no database.
"""
import pytest

from scripts.verify_counts import Query, extract_counts, parse_queries


class TestParseQueries:
    def test_single_query(self):
        text = """
query Simple {
  Simple: variants_aggregate { aggregate { count } }
}
"""
        (q,) = parse_queries(text)
        assert q.name == "Simple"
        assert q.text.startswith("query Simple {")
        assert q.text.rstrip().endswith("}")
        assert q.has_variables is False
        assert q.expect == {}

    def test_multiple_queries_are_split(self):
        text = """
query A {
  A: variants_aggregate { aggregate { count } }
}

query B {
  B: genes_aggregate { aggregate { count } }
}
"""
        names = [q.name for q in parse_queries(text)]
        assert names == ["A", "B"]

    def test_nested_braces_do_not_end_the_block_early(self):
        text = """
query Deep {
  Deep: variants_aggregate(where: {a: {b: {c: {_eq: "x"}}}}) { aggregate { count } }
}

query After {
  After: genes_aggregate { aggregate { count } }
}
"""
        queries = parse_queries(text)
        assert [q.name for q in queries] == ["Deep", "After"]
        assert "After" not in queries[0].text

    def test_braces_inside_comments_are_ignored(self):
        """A commented-out filter line contains an unbalanced brace count; the block
        must still terminate at the right place. This is exactly the shape of the
        previously commented-out off-target line in queries.txt."""
        text = """
query Commented {
  # variants_guides: {edit_type: {_eq: "Rescue"}, guide: {hits_85: {_eq: 0}}},
  Commented: variants_aggregate { aggregate { count } }
}

query After {
  After: genes_aggregate { aggregate { count } }
}
"""
        queries = parse_queries(text)
        assert [q.name for q in queries] == ["Commented", "After"]

    def test_braces_inside_strings_are_ignored(self):
        text = """
query Stringy {
  Stringy: variants_aggregate(where: {name: {_eq: "a{b"}}) { aggregate { count } }
}

query After {
  After: genes_aggregate { aggregate { count } }
}
"""
        assert [q.name for q in parse_queries(text)] == ["Stringy", "After"]

    def test_query_with_variables_is_flagged(self):
        text = """
query Paged($limit: Int!, $offset: Int!) {
  Paged: variants(limit: $limit, offset: $offset) { id }
}
"""
        (q,) = parse_queries(text)
        assert q.name == "Paged"
        assert q.has_variables is True

    def test_no_space_before_brace(self):
        """queries.txt contains `query NonG2A_StopGained_Pass{` with no space."""
        text = """
query Tight{
  Tight: variants_aggregate { aggregate { count } }
}
"""
        (q,) = parse_queries(text)
        assert q.name == "Tight"

    def test_line_number_is_recorded(self):
        text = "\n\nquery A {\n  A: x_aggregate { aggregate { count } }\n}\n"
        (q,) = parse_queries(text)
        assert q.line == 3


class TestExpectAnnotations:
    def test_bare_expect_binds_to_the_single_alias(self):
        text = """
query Solo {
  # expect: 2421
  Solo: variants_aggregate { aggregate { count } }
}
"""
        (q,) = parse_queries(text)
        assert q.expect == {None: 2421}

    def test_aliased_expect(self):
        text = """
query Funnel {
  # expect TotalVariants: 329279
  # expect SNVsVariants: 281812
  TotalVariants: variants_aggregate { aggregate { count } }
  SNVsVariants: variants_aggregate { aggregate { count } }
}
"""
        (q,) = parse_queries(text)
        assert q.expect == {"TotalVariants": 329279, "SNVsVariants": 281812}

    def test_expect_tolerates_thousands_separators_and_spacing(self):
        text = """
query Solo {
  #expect:  2,421
  Solo: variants_aggregate { aggregate { count } }
}
"""
        (q,) = parse_queries(text)
        assert q.expect == {None: 2421}

    def test_no_annotation_yields_empty_expect(self):
        text = "query Solo {\n  Solo: variants_aggregate { aggregate { count } }\n}\n"
        (q,) = parse_queries(text)
        assert q.expect == {}


class TestExtractCounts:
    def test_flat_aggregate(self):
        data = {"Solo": {"aggregate": {"count": 2421}}}
        assert extract_counts(data) == {"Solo": 2421}

    def test_multiple_aliases(self):
        data = {
            "TotalVariants": {"aggregate": {"count": 329279}},
            "SNVsVariants": {"aggregate": {"count": 281812}},
        }
        assert extract_counts(data) == {
            "TotalVariants": 329279,
            "SNVsVariants": 281812,
        }

    def test_nested_aggregate_under_a_relationship(self):
        data = {"subjects": {"variants": {"variants_aggregate": {"aggregate": {"count": 7}}}}}
        assert extract_counts(data) == {"subjects.variants.variants_aggregate": 7}

    def test_list_results_are_counted_by_length(self):
        data = {"rows": [{"id": 1}, {"id": 2}, {"id": 3}]}
        assert extract_counts(data) == {"rows": 3}

    def test_empty_data(self):
        assert extract_counts({}) == {}


class TestQueryVerification:
    def test_mismatch_is_reported(self):
        q = Query(name="Solo", text="", line=1, expect={None: 315}, has_variables=False)
        problems = q.check({"Solo": 404})
        assert len(problems) == 1
        assert "315" in problems[0] and "404" in problems[0]

    def test_match_is_silent(self):
        q = Query(name="Solo", text="", line=1, expect={None: 315}, has_variables=False)
        assert q.check({"Solo": 315}) == []

    def test_bare_expect_against_multiple_counts_is_ambiguous(self):
        q = Query(name="Multi", text="", line=1, expect={None: 5}, has_variables=False)
        problems = q.check({"a": 5, "b": 6})
        assert len(problems) == 1
        assert "ambiguous" in problems[0].lower()

    def test_aliased_expect_for_a_missing_alias(self):
        q = Query(name="Q", text="", line=1, expect={"nope": 1}, has_variables=False)
        problems = q.check({"other": 1})
        assert len(problems) == 1
        assert "nope" in problems[0]

    def test_no_expectation_never_fails(self):
        q = Query(name="Q", text="", line=1, expect={}, has_variables=False)
        assert q.check({"anything": 99}) == []


class TestBystanderStats:
    """Derived statistics read from a TableS1-shaped CSV. No Hasura, no database."""

    COLUMN = ("bystanders(consequence; genomic_position (1-based); sift_score; "
              "sift_prediction; cadd_phred; ref_codon; ref_aa; alt_codon; alt_aa)")

    def _table(self, tmp_path, rows):
        import csv
        path = tmp_path / "TableS1.csv"
        with path.open("w", newline="") as handle:
            writer = csv.DictWriter(handle, ["variant_id", "bystanders_count", self.COLUMN])
            writer.writeheader()
            writer.writerows(rows)
        return path

    def test_counts_deleterious_by_cadd_threshold(self, tmp_path):
        from scripts.verify_counts import bystander_stats
        rows = [
            {"variant_id": 1, "bystanders_count": 2,
             "bystanders(consequence; genomic_position (1-based); sift_score; "
             "sift_prediction; cadd_phred; ref_codon; ref_aa; alt_codon; alt_aa)":
                 "(Missense;100;0;deleterious;26.1;GAC;Asp;GGC;Gly) | "
                 "(Missense;104;0.4;tolerated;12.0;CAA;Gln;CGA;Arg)"},
            {"variant_id": 2, "bystanders_count": 0,
             "bystanders(consequence; genomic_position (1-based); sift_score; "
             "sift_prediction; cadd_phred; ref_codon; ref_aa; alt_codon; alt_aa)": ""},
        ]
        stats = bystander_stats(self._table(tmp_path, rows))
        assert stats["variants"] == 2
        assert stats["adenosines_per_variant_mean"] == 1.0
        assert stats["deleterious_per_variant_mean"] == 0.5
        assert stats["variants_without_deleterious_bystander"] == 1

    def test_exactly_at_the_threshold_counts_as_deleterious(self, tmp_path):
        from scripts.verify_counts import bystander_stats
        rows = [{"variant_id": 1, "bystanders_count": 1,
                 "bystanders(consequence; genomic_position (1-based); sift_score; "
                 "sift_prediction; cadd_phred; ref_codon; ref_aa; alt_codon; alt_aa)":
                     "(Missense;100;0;deleterious;25.0;GAC;Asp;GGC;Gly)"}]
        stats = bystander_stats(self._table(tmp_path, rows))
        assert stats["deleterious_per_variant_mean"] == 1.0
        assert stats["variants_without_deleterious_bystander"] == 0


class TestNonCountValues:
    """Means, standard deviations and lengths are manuscript numbers too.

    The oracle could originally hold only integer counts, so five published quantities -
    the two bystander means with their SDs, and the CHD8 protein length - sat outside it
    and were checked by hand. A number verified once by hand is one that can drift
    silently, which is the whole failure mode the oracle exists to prevent.
    """

    def test_an_average_is_extracted_from_the_aggregate(self):
        data = {"Bystanders": {"aggregate": {"avg": {"n_bystanders": 5.0772}}}}
        assert extract_counts(data) == {"Bystanders.avg.n_bystanders": 5.0772}

    def test_a_standard_deviation_is_extracted(self):
        data = {"Bystanders": {"aggregate": {"stddev": {"n_bystanders": 2.2990}}}}
        assert extract_counts(data) == {"Bystanders.stddev.n_bystanders": 2.2990}

    def test_count_and_average_coexist_under_one_aggregate(self):
        data = {"B": {"aggregate": {"count": 2421, "avg": {"n": 5.08}, "stddev": {"n": 2.3}}}}
        assert extract_counts(data) == {
            "B": 2421,
            "B.avg.n": 5.08,
            "B.stddev.n": 2.3,
        }

    def test_max_carries_a_scalar_such_as_a_protein_length(self):
        data = {"CHD8": {"aggregate": {"max": {"length": 2581}}}}
        assert extract_counts(data) == {"CHD8.max.length": 2581}

    def test_a_null_aggregate_field_is_not_reported_as_zero(self):
        """An empty result set gives avg = null. Silently reading that as 0.0 would let an
        expectation of 0 pass against a query that matched nothing at all."""
        data = {"B": {"aggregate": {"avg": {"n": None}}}}
        assert extract_counts(data) == {}


class TestDecimalExpectations:
    """A decimal expectation is checked at the precision it is written to.

    The manuscript reports 5.08 +/- 2.3; the database holds 5.0772 +/- 2.2990. Demanding
    exact equality would make the annotation unwritable, and a fixed epsilon would be
    arbitrary. Rounding the actual value to the annotation's own number of decimals says
    exactly what the manuscript claims: that this is the number to two places.
    """

    def test_a_decimal_expectation_is_parsed(self):
        text = """
query Mean {
  # expect Mean: 5.08
  Mean: bystanders_aggregate { aggregate { avg { n } } }
}
"""
        assert parse_queries(text)[0].expect == {"Mean": 5.08}

    def test_the_actual_value_is_rounded_to_the_written_precision(self):
        q = Query(name="M", text="", line=1, expect={"M": 5.08}, has_variables=False)
        assert q.check({"M.avg.n": 5.0772}) == []

    def test_one_decimal_place_is_honoured_as_one_decimal_place(self):
        q = Query(name="S", text="", line=1, expect={"S": 2.3}, has_variables=False)
        assert q.check({"S.stddev.n": 2.2990}) == []

    def test_a_value_that_does_not_round_to_the_expectation_fails(self):
        q = Query(name="M", text="", line=1, expect={"M": 5.08}, has_variables=False)
        problems = q.check({"M.avg.n": 5.11})
        assert len(problems) == 1 and "5.11" in problems[0]

    def test_an_integer_expectation_still_demands_exact_equality(self):
        """Rounding must not leak into the counts: 2,420 is not 2,421."""
        q = Query(name="C", text="", line=1, expect={"C": 2421}, has_variables=False)
        assert len(q.check({"C": 2420})) == 1
        assert q.check({"C": 2421}) == []

    def test_an_integer_expectation_rejects_a_near_miss_float(self):
        q = Query(name="C", text="", line=1, expect={"C": 2421}, has_variables=False)
        assert len(q.check({"C": 2421.4})) == 1
