"""The GTEx fold: chunked reading must give exactly what the whole-matrix read gave.

The matrix is 59,033 genes x 19,616 samples and only the per-tissue mean and median
survive, so it is read a chunk of genes at a time. Mean and median run across the
columns of one row, so chunking cannot change them - these tests are what says so.
"""
import numpy as np
import pandas as pd
import pytest

from pipeline.gtex_common import aggregate_expression, ensg_fingerprint

SAMPLES = ["S1", "S2", "S3", "S4"]
TISSUE_BY_SAMPLE = pd.Series({"S1": 10, "S2": 10, "S3": 20, "S4": 20})


def _matrix():
    return pd.DataFrame(
        [[1.0, 3.0, 5.0, 9.0],
         [0.0, 0.0, 2.0, 4.0],
         [7.0, 7.0, 7.0, 7.0]],
        index=pd.Index(["ENSG00000001.5", "ENSG00000002.1", "ENSG00000003.12"], name="Name"),
        columns=SAMPLES,
    )


def _by_tissue(result, ensg):
    return {r["tissue_id"]: r for r in result[ensg]}


def test_mean_and_median_are_taken_across_the_samples_of_one_tissue():
    out = aggregate_expression([_matrix()], TISSUE_BY_SAMPLE, source_id=7)
    rec = _by_tissue(out, "ENSG00000001")
    assert rec[10]["mean_tpm"] == pytest.approx(2.0)     # (1 + 3) / 2
    assert rec[10]["median_tpm"] == pytest.approx(2.0)
    assert rec[20]["mean_tpm"] == pytest.approx(7.0)     # (5 + 9) / 2
    assert rec[20]["median_tpm"] == pytest.approx(7.0)
    assert rec[10]["source_id"] == 7


def test_the_version_suffix_is_stripped_from_the_gene_id():
    out = aggregate_expression([_matrix()], TISSUE_BY_SAMPLE, source_id=7)
    assert set(out) == {"ENSG00000001", "ENSG00000002", "ENSG00000003"}


@pytest.mark.parametrize("chunk_size", [1, 2, 3, 100])
def test_chunking_does_not_change_a_single_value(chunk_size):
    """The property the whole optimisation rests on."""
    whole = aggregate_expression([_matrix()], TISSUE_BY_SAMPLE, source_id=7)
    m = _matrix()
    chunks = [m.iloc[i:i + chunk_size] for i in range(0, len(m), chunk_size)]
    assert aggregate_expression(chunks, TISSUE_BY_SAMPLE, source_id=7) == whole


def test_a_gene_the_variant_set_never_asks_about_is_not_carried():
    out = aggregate_expression([_matrix()], TISSUE_BY_SAMPLE, source_id=7,
                               wanted_ensg={"ENSG00000002"})
    assert set(out) == {"ENSG00000002"}


def test_restricting_the_genes_does_not_change_the_genes_that_remain():
    whole = aggregate_expression([_matrix()], TISSUE_BY_SAMPLE, source_id=7)
    part = aggregate_expression([_matrix()], TISSUE_BY_SAMPLE, source_id=7,
                                wanted_ensg={"ENSG00000003"})
    assert part["ENSG00000003"] == whole["ENSG00000003"]


def test_a_tissue_with_no_measurement_at_all_is_dropped_rather_than_stored_as_null():
    m = _matrix()
    m.loc["ENSG00000001.5", ["S3", "S4"]] = np.nan
    out = aggregate_expression([m], TISSUE_BY_SAMPLE, source_id=7)
    assert set(_by_tissue(out, "ENSG00000001")) == {10}
    assert set(_by_tissue(out, "ENSG00000002")) == {10, 20}


def test_a_gene_with_no_measurement_in_any_tissue_produces_no_entry():
    m = _matrix()
    m.loc["ENSG00000002.1", :] = np.nan
    out = aggregate_expression([m], TISSUE_BY_SAMPLE, source_id=7)
    assert "ENSG00000002" not in out


def test_a_sample_with_no_tissue_mapping_is_not_averaged_in():
    partial = pd.Series({"S1": 10, "S2": 10})
    out = aggregate_expression([_matrix()], partial, source_id=7)
    assert set(_by_tissue(out, "ENSG00000001")) == {10}
    assert _by_tissue(out, "ENSG00000001")[10]["mean_tpm"] == pytest.approx(2.0)


def test_the_fingerprint_tracks_the_gene_set_and_not_its_order():
    assert ensg_fingerprint({"B", "A"}) == ensg_fingerprint(["A", "B"])
    assert ensg_fingerprint({"A"}) != ensg_fingerprint({"A", "B"})
