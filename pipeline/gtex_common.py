"""Fold the GTEx TPM matrix down to the per-tissue means and medians the database stores.

The matrix is 59,033 genes x 19,616 samples, about 1.16 billion cells and ~9.3 GB as
float64, and pandas wants two to three times that while parsing. What survives is
27,889 genes x 54 tissues, roughly 1.5 million rows. Reading the whole thing to keep a
thousandth of it is what made this stage the slowest in phase 2, and on a busy machine
the allocation thrashed rather than merely being wasteful.

Two things shrink it, and neither changes a stored value:

  * **Row chunks.** A mean or a median here runs across the columns of one row, so
    genes can be folded a chunk at a time and never held together. Peak memory becomes
    the chunk, not the matrix. `test_chunking_does_not_change_a_single_value` is the
    guarantee.
  * **Only the genes that can be asked about.** The result is consumed as a lookup
    keyed by the ENSG on each VEP-annotated variant, so a gene outside that set is
    parsed, averaged and then never read. Passing `wanted_ensg` skips it instead.
    Because it only removes keys that were never looked up, the rows written to
    `gene_expressions` are identical.

Arithmetic stays in float64. float32 would halve the parse but perturb every stored
TPM, and these values reach a published figure.
"""
import hashlib

import pandas as pd


def ensg_fingerprint(ensg_ids) -> str:
    """A stable digest of a gene set, so a cache built for another variant set is caught.

    The cached fold covers exactly the genes it was asked for. Reusing it for a
    different variant set would silently return no expression for the genes the
    previous run happened not to need, which reads as "not expressed" rather than as
    an error. Storing this beside the data turns that into a rebuild.
    """
    joined = "\n".join(sorted(ensg_ids)).encode()
    return hashlib.sha256(joined).hexdigest()


def aggregate_expression(chunks, tissue_id_by_sample, source_id, wanted_ensg=None):
    """Fold row chunks of the TPM matrix into {ENSG: [{source_id, tissue_id, mean, median}]}.

    `chunks` yields DataFrames indexed by the GCT `Name` column (a versioned ENSG) whose
    columns are sample ids. `tissue_id_by_sample` maps a sample id to a tissue id and
    carries only the samples that map to one, so unmapped samples are never averaged in.

    A (gene, tissue) pair whose mean and median are both missing is dropped rather than
    stored as NULL, matching what the database holds.
    """
    columns_by_tissue = {}
    for sample, tissue_id in tissue_id_by_sample.items():
        columns_by_tissue.setdefault(tissue_id, []).append(sample)

    out = {}
    for chunk in chunks:
        ensg = chunk.index.to_series().astype(str).str.split(".").str[0]
        if wanted_ensg is not None:
            chunk = chunk.loc[ensg.isin(wanted_ensg).to_numpy()]
            ensg = ensg.loc[ensg.isin(wanted_ensg).to_numpy()]
        if chunk.empty:
            continue

        folded = {}
        for tissue_id, columns in columns_by_tissue.items():
            present = [c for c in columns if c in chunk.columns]
            if not present:
                continue
            sub = chunk.loc[:, present]
            folded[tissue_id] = (sub.mean(axis=1).to_numpy(), sub.median(axis=1).to_numpy())

        for row, gene in enumerate(ensg.to_numpy()):
            for tissue_id, (means, medians) in folded.items():
                mean_tpm, median_tpm = means[row], medians[row]
                if pd.isna(mean_tpm) and pd.isna(median_tpm):
                    continue
                out.setdefault(gene, []).append({
                    "source_id": source_id,
                    "tissue_id": tissue_id,
                    "mean_tpm": None if pd.isna(mean_tpm) else float(mean_tpm),
                    "median_tpm": None if pd.isna(median_tpm) else float(median_tpm),
                })
    return out


def read_tpm_chunks(path, chunk_size=2000):
    """Row chunks of a gzipped GCT, indexed by `Name`, with `Description` dropped.

    `skiprows=2` steps over the GCT's version line and its dimensions line. `Description`
    is the gene symbol and nothing downstream reads it, so excluding it keeps the chunk
    numeric and avoids materialising 59,033 Python strings.
    """
    reader = pd.read_csv(path, sep="\t", skiprows=2, compression="gzip",
                         chunksize=chunk_size, low_memory=False)
    for chunk in reader:
        chunk = chunk.set_index("Name")
        yield chunk.drop(columns=["Description"], errors="ignore")
