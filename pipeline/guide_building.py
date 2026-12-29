"""Guide building shared by the study stages. All paths and references come from callers."""
from __future__ import annotations

import subprocess
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, Sequence, TypedDict

import pandas as pd
from Bio.Seq import Seq
from tqdm import tqdm

import helpers as hp


class Reference(Protocol):
    """The random-access subset used from a raw FASTA handle or a test mapping."""

    def __getitem__(self, key: str, /) -> Sequence[str]: ...


class Bystander(TypedDict):
    position: int
    has_u_before: bool
    has_u_after: bool


class Guide(hp.GuideRecord):
    """The complete record adds fields that guide_links never needs to inspect."""

    variant_idx: int
    edit_type: str | None
    rescue_sift: float | None
    hits_85: int | None
    hits_90: int | None
    hits_95: int | None
    hits_100: int | None


class Coordinate(TypedDict):
    chr: str | int
    start: int


class Feature(TypedDict):
    identifier: str
    version_number: int | None


class VariantFeature(TypedDict):
    feature: Feature


class Variant(TypedDict):
    id: int
    gene: dict[str, str | None] | None
    coordinate: Coordinate
    variants_features: list[VariantFeature]
    cds_position: int | str | None


class GuideResult(TypedDict, total=False):
    variant_id: int
    errors: list[tuple[int, str, str]]
    error: str
    error_rna: str
    strand: str
    chrom: str
    transcript_id: str | None
    tid_ver: str | None
    edit_type: str | None
    pre_bystanders: list[Bystander]
    rna_bystanders: list[Bystander]
    dna_guide_obj: Guide | None
    rna_guide_obj: Guide | None
    pre_hgvs: list[str]
    rna_hgvs: list[str]


class Annotation(TypedDict, total=False):
    transcript_id: str
    codons: str | None
    consequence_terms: list[str]
    sift_score: float | None
    sift_prediction: str | None


class VepAnswer(TypedDict, total=False):
    transcript_consequences: list[Annotation] | None


def pick_tc(entry: VepAnswer | None, transcript_id: str | None = None) -> Annotation:
    """Only an exact match can supply the requested transcript (decision 0013)."""
    annotations = (entry.get("transcript_consequences") if entry else None) or []
    if transcript_id:
        for annotation in annotations:
            if annotation.get("transcript_id") == transcript_id:
                return annotation
        return {}
    return annotations[0] if annotations else {}


def extract_guide(fasta_handle: Reference, key: str, pos: int, strand: str = '+', n: int = 20) -> tuple[str, int]:
    """
    Extract a guide sequence of length 2n+1 centered around the given position from the FASTA handle.
    Returns:
    - guide_seq: The extracted guide sequence (reverse complemented if strand is '-')
    - variant_idx: The 0-based index of the variant position within the guide sequence
    """
    full_seq = fasta_handle[key]
    seq_len = len(full_seq)
    idx = pos - 1  # Convert to 0-based index

    if idx < 0 or idx >= seq_len:
        raise ValueError(f"Position {pos} out of bounds for sequence {key} of length {seq_len}")

    start = max(0, idx - n)
    end = min(seq_len, idx + n + 1)
    guide_seq = str(full_seq[start:end])
    variant_idx = idx - start

    if strand == '-':
        guide_seq = str(Seq(guide_seq).reverse_complement())
        variant_idx = len(guide_seq) - 1 - variant_idx  # Mirror the index after reverse complement

    guide_seq = guide_seq.upper()

    if len(guide_seq) < 2 * n + 1 and pos - n > 0 and pos + n <= seq_len:
        raise ValueError(f"Extracted guide sequence is too short: expected {2*n+1} bases, got {len(guide_seq)} for {key}:{pos} ({strand})")

    return guide_seq, variant_idx


def find_bystanders(
    guide: str, variant_idx: int, position: int | str, strand: str = "+", window_size: int = 10,
) -> list[Bystander]:
    """Return bystander positions in the coordinate system of the given variant."""
    try:
        position = int(position)
    except (ValueError, TypeError):
        raise ValueError(f"Invalid position value: {position}")

    if guide is None:
        raise ValueError("Guide sequence must be provided")

    if variant_idx is None:
        raise ValueError("Variant index must be provided")

    context = guide.upper().replace('T', 'U')
    context_len = len(context)

    if variant_idx < 0 or variant_idx >= context_len:
        raise ValueError(f"Variant index {variant_idx} out of bounds for guide of length {context_len}")

    bystanders: list[Bystander] = []
    start_idx = max(0, variant_idx - window_size)
    end_idx = min(context_len, variant_idx + window_size + 1)

    for i in range(start_idx, end_idx):
        if i == variant_idx:  # Skip variant position
            continue

        if context[i] == 'A':
            # Calculate absolute position accounting for strand
            # '+' strand or CDS: moving right in guide = increasing position
            # '-' strand (genomic): moving right in guide (RC'd) = decreasing genomic position
            offset = i - variant_idx
            if strand == '-':
                offset = -offset
            bystander_pos = position + offset

            # Check for adjacent U (context already has U not T)
            has_U_before = (i > 0 and context[i - 1] == 'U')
            has_U_after = (i < context_len - 1 and context[i + 1] == 'U')

            bystander_dict: Bystander = {
                "has_u_before": has_U_before,
                "has_u_after": has_U_after,
                "position": bystander_pos,
            }

            bystanders.append(bystander_dict)

    return bystanders


def build_guide(
    reference: Reference, key: str, position: int, strand: str,
    guide_type: str, variant_id: int, edit_type: str | None,
) -> tuple[Guide, list[Bystander]]:
    """Use the zero-based index for the scan and the one-based index for storage."""
    sequence, index = extract_guide(reference, key, position, strand)
    record = Guide(
        hits_85=None, hits_90=None, hits_95=None, hits_100=None,
        sequence=sequence, variant_id=variant_id, variant_idx=index + 1,
        bystanders=[], type=guide_type, edit_type=edit_type, rescue_sift=None,
    )
    return record, find_bystanders(sequence, index, position, strand)


@dataclass(frozen=True)
class Blat:
    binary: str
    directory: Path
    workers: int
    prefix: str
    executor: type[ProcessPoolExecutor] | type[ThreadPoolExecutor]


BLAT_CHUNK_SIZE = 500  # guides per BLAT query file

col_names = [
    'matches', 'misMatches', 'repMatches', 'nCount', 'qNumInsert', 'qBaseInsert',
    'tNumInsert', 'tBaseInsert', 'strand', 'qName', 'qSize', 'qStart', 'qEnd',
    'tName', 'tSize', 'tStart', 'tEnd', 'blockCount', 'blockSizes', 'qStarts', 'tStarts'
]

IDENTITY_THRESHOLDS = [100, 95, 90, 85]


def run_blat_chunk(
    chunk_guides: Sequence[Guide], reference: str | Path, chunk_id: int, guide_type: str, config: Blat,
) -> pd.DataFrame:
    """Write a chunk of guides to a temp FASTA, run BLAT, return parsed PSL DataFrame."""
    query_path = config.directory / f"{config.prefix}_{guide_type}_chunk{chunk_id}.fa"
    results_path = config.directory / f"{config.prefix}_{guide_type}_chunk{chunk_id}.psl"

    # Write query FASTA - use variant_id as the sequence name for later joining
    with open(query_path, 'w') as f:
        for g in chunk_guides:
            f.write(f">{g['variant_id']}\n{g['sequence']}\n")

    blat_cmd = [
        config.binary, reference, query_path, results_path,
        '-out=psl', '-stepSize=5', '-repMatch=2253',
        '-minScore=20', '-minIdentity=0',
    ]
    try:
        subprocess.run(blat_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            return pd.read_csv(results_path, sep="\t", skiprows=5, names=col_names)
        except pd.errors.EmptyDataError:
            return pd.DataFrame(columns=col_names)
    finally:
        query_path.unlink(missing_ok=True)
        results_path.unlink(missing_ok=True)


def count_hits(
    guides: Sequence[Guide], reference: str | Path, guide_type: str, config: Blat, verbose: bool = False,
) -> dict[str, dict[str, int]]:
    """
    Run BLAT for a list of guide objects against `reference`.
    Returns {variant_id: {"hits_85": N, "hits_90": N, "hits_95": N, "hits_100": N}}, keyed
    on the variant id as text.
    """
    if not guides:
        return {}

    # Split into chunks
    chunks = [guides[i:i + BLAT_CHUNK_SIZE] for i in range(0, len(guides), BLAT_CHUNK_SIZE)]

    # Run BLAT chunks in parallel
    all_dfs = []
    with config.executor(max_workers=min(config.workers, len(chunks))) as pool:
        futures = {
            pool.submit(run_blat_chunk, chunk, reference, idx, guide_type, config)
            for idx, chunk in enumerate(chunks)
        }
        for future in tqdm(as_completed(futures), total=len(futures), desc=f"BLAT {guide_type}", disable=not verbose):
            all_dfs.append(future.result())

    blat_df = pd.concat(all_dfs, ignore_index=True)

    if blat_df.empty:
        return {}

    # Calculate percent identity
    blat_df['identity'] = blat_df.apply(
        lambda row: hp.calculate_psl_percent_identity(
            row['matches'], row['misMatches'], row['repMatches'],
            row['qNumInsert'], row['tNumInsert'],
            row['qStart'], row['qEnd'], row['tStart'], row['tEnd']
        ), axis=1
    )

    # qName is the variant id; keep it as text, which is how the callers look it up
    blat_df['qName'] = blat_df['qName'].astype(str)

    # Count hits per variant_id per threshold
    hit_counts: dict[str, dict[str, int]] = {}
    for threshold in IDENTITY_THRESHOLDS:
        threshold_df = blat_df[blat_df['identity'] >= threshold]
        counts = threshold_df['qName'].value_counts().to_dict()
        for vid_str, count in counts.items():
            hit_counts.setdefault(vid_str, {})[f"hits_{threshold}"] = max(0, count - 1)  # Subtract 1 to exclude the perfect match to the intended target

    # Fill missing thresholds with 0
    for vid_str in hit_counts:
        for threshold in IDENTITY_THRESHOLDS:
            hit_counts[vid_str].setdefault(f"hits_{threshold}", 0)

    return hit_counts


INSERT_GUIDES_MUTATION = """
mutation InsertGuides($objects: [guides_insert_input!]!) {
  insert_guides(
    objects: $objects,
    on_conflict: {
      constraint: guides_sequence_type_key,
      update_columns: [hits_85, hits_90, hits_95, hits_100]
    }
  ) {
    affected_rows
    returning {
      id
      sequence
      type
    }
  }
}
"""


def prepare_guide(g: Guide) -> dict[str, object]:
    """The nested insert object for one guide: the guide row and, under it, the link to its
    variant with the variant's index, edit type and read-through SIFT. Bystanders are not
    part of it; they are inserted once the guide ids are known."""
    return {
        "sequence": g["sequence"],
        "type": g["type"],
        "hits_85": g["hits_85"],
        "hits_90": g["hits_90"],
        "hits_95": g["hits_95"],
        "hits_100": g["hits_100"],
        "variants_guides": {
            "data": [{"variant_id": g["variant_id"], "variant_idx": g["variant_idx"], "edit_type": g.get("edit_type"), "rescue_sift": g.get("rescue_sift")}],
            "on_conflict": {
                "constraint": "variants_guides_pkey",
                "update_columns": ["variant_idx", "edit_type", "rescue_sift"]
            }
        },
    }
