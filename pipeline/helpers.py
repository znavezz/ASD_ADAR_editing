"""Utilities shared by the pipeline stages.

Deliberately small, and light to import: an earlier version spawned twenty worker processes
and committed to a matplotlib backend simply by being imported, which is why three modules
once wrote their own copy of `gql` rather than import this file. What importing it still
does: it prints one line once tqdm is found, raises when tqdm is missing, and sets one
pandas display option.

What lives here:

  * `gql` - the Hasura GraphQL client, with one retry policy for the whole pipeline.
  * `load_vcf`, `parse_info_column`, `check_columns` - VCF reading and validation.
  * `add_genome_ref_column` - threaded reference-base lookup against the genome FASTA,
    each thread holding its own handle since pyfaidx objects are not thread-safe.
  * `consequence_terms_to_regions` - collapses Sequence Ontology terms to the fourteen
    region names this project uses. A project convention, not a standard.
  * `calculate_psl_percent_identity` - the UCSC BLAT identity formula, over the aligned
    region rather than the full query.
  * `normalize_missing` - one definition of what counts as absent, so NULL, empty string
    and "NA" cannot mean different things in different tables.
"""

import pandas as pd  
import numpy as np   
import os
import math
from pyfaidx import Fasta, FetchError
import json
import requests
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Iterable, Mapping, Optional, TypedDict    

try:
    from tqdm.notebook import tqdm
    _HAS_TQDM = True
    print("tqdm imported successfully")
except Exception:
    _HAS_TQDM = False
    raise RuntimeError("tqdm could not be imported")

import threading
_thread_local = threading.local()


def _print(msg: str) -> None:
    print(msg, flush=True)

# Display settings
pd.set_option('display.max_columns', None)  # Show all columns in outputs




def load_vcf(vcf_path: str, first_col_name: str = "CHROM") -> pd.DataFrame:
    """
    Optimized VCF loader - extracts header then reads data efficiently.
    
    Parameters:
    ----------
    vcf_path : str
        Path to the VCF file.
    first_col_name : str
        Name of the first column in the VCF (default: 'CHROM').
    
    Returns:
    -------
    pd.DataFrame
        DataFrame containing the VCF data.
    """
    # Extract header line efficiently
    header = None
    with open(vcf_path, 'r') as f:
        for line in f:
            if line.startswith(f'#{first_col_name}'):
                header = line.strip().split('\t')
                break
    
    if header is None:
        raise ValueError(f"Header line starting with '#{first_col_name}' not found")
    
    # Read data efficiently, skipping all comment lines
    return pd.read_csv(
        vcf_path,
        sep='\t',
        comment='#',  # Skip all lines starting with #
        names=header,  # Use extracted header
        engine='c',
        low_memory=False
    )

def parse_info_column(df: pd.DataFrame, col_to_expand: str="INFO") -> pd.DataFrame:
    """Parse INFO column and expand into separate columns WITHOUT duplicating rows."""
    
    if col_to_expand not in df.columns:
        print(f"⚠️  Column '{col_to_expand}' not found")
        return df
    
    # Reset the index before concatenation: concat(axis=1) aligns rows on it
    df_reset = df.reset_index(drop=True)
    
    def create_info_dict(info_str: str) -> dict:
        """One `KEY=VALUE;KEY=VALUE` string as a dict. Items without `=` are dropped, and a
        missing value or `.` gives an empty dict."""
        if pd.isna(info_str) or info_str == '.':
            return {}
        return {k: v for k, v in 
                [item.split('=', 1) for item in str(info_str).split(';') if '=' in item]}
    
    # Parse INFO column
    info_dicts = df_reset[col_to_expand].apply(create_info_dict)
    info_df = pd.DataFrame(info_dicts.tolist())
    
    # Concatenate with matching indices
    df_expanded = pd.concat([df_reset, info_df], axis=1)
    
    print(f"Added {len(info_df.columns)} columns from {col_to_expand} field")
    print(f"New columns: {list(info_df.columns)}")
    
    return df_expanded

def check_columns(df: pd.DataFrame, columns: list[str]) -> None:
    """Raise ValueError if any required column is missing."""
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"Missing columns: {', '.join(missing)}")
    
def _get_fasta_for_thread(fasta_path: str) -> Fasta:
    """The calling thread's own handle on the FASTA, opened on first use and kept for later
    lookups (pyfaidx objects are not thread-safe)."""
    fa: Optional[Fasta] = getattr(_thread_local, "fasta", None)
    if fa is None or getattr(_thread_local, "fasta_path", None) != fasta_path:
        # Open read-only; pyfaidx handles its own indexing if .fai exists
        _thread_local.fasta = Fasta(fasta_path)
        _thread_local.fasta_path = fasta_path
    return _thread_local.fasta

def _lookup_one(fasta_path: str, genome_version: str, chrom: str, pos: int, ref: str) -> str:
    """The genome's bases at 1-based `pos`, as many as `ref` is long, in upper case.
    `genome_version` is not used."""
    fa = _get_fasta_for_thread(fasta_path)
    seq = fa[chrom][pos - 1 : pos - 1 + len(ref)].seq.upper()
    return seq


def add_genome_ref_column(
    df: pd.DataFrame,
    fasta_path: str,
    genome_version: str = "hg19",
    workers: Optional[int] = None,
    chunk_size: int = 10_000
) -> None:
    """
    Create column hg38 or hg19 in *df* by looking up reference sequence in FASTA.
    Parallelized with a thread pool and per-thread Fasta handles.
    """
    if genome_version not in ["hg19", "hg38"]:
        raise ValueError(f"Invalid genome_version: {genome_version}.\n Expected 'hg19' or 'hg38'.")
    check_columns(df, ["#CHROM", "POS", "REF"])

    # Validate FASTA first (open once in main thread)
    try:
        fa_test = Fasta(fasta_path)
    except Exception as e:
        raise RuntimeError(f"Could not open FASTA: {e}") from None

    # Auto-detect chr prefix: if FASTA keys start with 'chr', prepend it to VCF chroms
    fasta_keys = set(fa_test.keys())
    needs_chr_prefix = any(k.startswith("chr") for k in fasta_keys)

    n = len(df)
    _print(f"→ FASTA lookups: {n:,} rows | genome={genome_version} | fasta={os.path.basename(fasta_path)}")
    workers = workers or os.cpu_count() or 4
    _print(f"→ Using {workers} worker threads")

    # Prepare inputs
    chroms = df["#CHROM"].astype(str).to_numpy()
    if needs_chr_prefix:
        chroms = np.array(["chr" + c if not c.startswith("chr") else c for c in chroms])
    poss   = df["POS"].astype(int).to_numpy()
    refs   = df["REF"].astype(str).to_numpy()

    # Work in chunks to keep memory bounded and keep progress meaningful
    results = [None] * n
    num_chunks = math.ceil(n / chunk_size)
    iterator = range(num_chunks)
    if _HAS_TQDM:
        iterator = tqdm(iterator, desc="FASTA lookups (chunks)", unit="chunk")

    for ci in iterator:
        start = ci * chunk_size
        end = min(start + chunk_size, n)
        batch_len = end - start

        # inner progress for each chunk (optional)
        if _HAS_TQDM:
            pbar = tqdm(total=batch_len, leave=False, unit="row", desc=f"Chunk {ci+1}/{num_chunks}")
        else:
            pbar = None

        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = []
            for i in range(start, end):
                fut = ex.submit(_lookup_one, fasta_path, genome_version, chroms[i], poss[i], refs[i])
                futs.append((i, fut))

            for i, fut in futs:
                try:
                    seq = fut.result()
                except (KeyError, FetchError) as e:
                    raise RuntimeError(f"FASTA lookup failed for {chroms[i]}:{poss[i]}: {e}") from None
                results[i] = seq
                if pbar: pbar.update(1)

        if pbar: pbar.close()

    df[genome_version] = results  # type: ignore[list-item]


def calculate_psl_percent_identity(
    matches: int, misMatches: int, repMatches: int, qNumInsert: int, tNumInsert: int,
    qStart: int, qEnd: int, tStart: int, tEnd: int, sizeMul: int = 1,
) -> float:
    """
    Calculate percent identity exactly as UCSC BLAT web interface does.
    Based on pslCalcMilliBad from UCSC's `https://raw.githubusercontent.com/ucscGenomeBrowser/kent/master/src/utils/pslScore/pslScore.pl` file.
    """
    qAliSize = sizeMul * (qEnd - qStart)
    tAliSize = tEnd - tStart
    aliSize = min(qAliSize, tAliSize)
    
    if aliSize <= 0:
        return 0.0
    
    sizeDif = abs(qAliSize - tAliSize)
    insertFactor = qNumInsert + tNumInsert
    
    total = sizeMul * (matches + repMatches + misMatches)
    if total == 0:
        return 0.0
    
    # UCSC's log-scaled penalty for size differences
    roundAwayFromZero = 3 * math.log(1 + sizeDif)
    roundAwayFromZero = int(roundAwayFromZero + 0.5 if roundAwayFromZero >= 0 else roundAwayFromZero - 0.5)
    
    milliBad = (1000 * (misMatches * sizeMul + insertFactor + roundAwayFromZero)) / total
    
    return 100.0 - (milliBad * 0.1)








# ── Guides shared by several variants ──
class GuideRecord(TypedDict, total=False):
    """The fields of a pipeline guide object that linking bystanders reads."""
    sequence: str
    type: str
    variant_id: int
    bystanders: list


def guide_links(guides: Iterable[GuideRecord],
                guide_ids: Mapping[tuple[str, str], int]) -> list[tuple[int, GuideRecord]]:
    """Pair every guide object with the id its guide was stored under.

    Guides are stored once per (sequence, type), and several variants can share one
    (repeat elements put the same 41 nt around different variants). Each variant still
    has its own bystanders, at positions computed from its own location. Pairing from
    the guide objects, not from the rows the insert returned, gives every variant its
    bystanders exactly once. Keying the objects by sequence instead kept only the last
    variant per guide: the others lost their bystanders and the last one's were inserted
    once per variant sharing it (docs/decisions/0010).
    """
    return [(guide_ids[(g["sequence"], g["type"])], g) for g in guides
            if (g["sequence"], g["type"]) in guide_ids]


# ── Pinned binaries ──
def check_pinned_binary(path, input_name: str) -> None:
    """Refuse to run with a binary whose checksum differs from Resources/manifest.tsv.

    A different BLAT finds different off-targets, and a broken one can exit 0 with no
    output, which reads as "no off-targets" rather than as a failure. Set
    ASD_ALLOW_UNPINNED_<NAME>=yes to proceed with another build deliberately.
    """
    import csv
    import hashlib
    from pathlib import Path as _P

    manifest = _P(__file__).resolve().parent.parent / "Resources" / "manifest.tsv"
    with manifest.open(newline="") as handle:
        rows = {r["input"]: r for r in csv.DictReader(handle, delimiter="\t")}
    want = rows[input_name]["sha256"]
    digest = hashlib.sha256(_P(path).read_bytes()).hexdigest()
    override = f"ASD_ALLOW_UNPINNED_{input_name.upper()}"
    if digest != want and os.environ.get(override) != "yes":
        raise SystemExit(
            f"Refusing: {path} is not the pinned {input_name}.\n"
            f"  sha256 {digest}\n  pinned {want} (Resources/manifest.tsv)\n"
            f"  To proceed with this build anyway: {override}=yes"
        )


# ── Consequence term → region mapping ──
# Single source of truth shared by phase2 (variants_consequences) and
# phase3 (bystanders_consequences) so the two can't drift. The `consequences`
# table stores the region *name* (e.g. "Missense"), not the raw VEP term
# (e.g. "missense_variant").
GENOMIC_CATEGORIES = {
    "Intron": ["intron_variant"],
    "StopGained": ["stop_gained"],
    "StopLost": ["stop_lost"],
    "Missense": ["missense_variant"],
    "Frameshift": ["frameshift_variant"],
    "Synonymous": ["synonymous_variant"],
    "3UTR": ["3_prime_UTR_variant"],
    "5UTR": ["5_prime_UTR_variant"],
    "Splice": [
        "splice_donor_variant",
        "splice_acceptor_variant",
        "splice_donor_region_variant",
        "splice_donor_5th_base_variant",
        "splice_region_variant",
        "splice_polypyrimidine_tract_variant",
    ],
    "Upstream": ["upstream_gene_variant"],
    "Downstream": ["downstream_gene_variant"],
    "StartLost": ["start_lost"],
    "StopRetained": ["stop_retained_variant"],
    "Regulatory": ["regulatory_region_variant"],
}

CONSEQUENCE_TO_REGION = {
    term: region
    for region, terms in GENOMIC_CATEGORIES.items()
    for term in terms
}

ALL_CONSEQUENCES = [term for terms in GENOMIC_CATEGORIES.values() for term in terms]


def consequence_terms_to_regions(terms) -> list:
    """Map a list of raw VEP consequence terms to deduped region names.

    Unknown terms map to "Other" (matching phase2 behaviour). Order is
    preserved and duplicates removed so the result can feed a nested
    join-table insert without (bystander_id, consequence_id) conflicts.
    """
    regions = []
    for term in terms or []:
        if term is None:
            continue
        region = CONSEQUENCE_TO_REGION.get(term, "Other") if term in CONSEQUENCE_TO_REGION else "Other"
        if region not in regions:
            regions.append(region)
    return regions




def normalize_missing(
    df: pd.DataFrame,
    null_tokens: set[str],
    strip_whitespace: bool = True
) -> pd.DataFrame:
    """
    Normalize missing values so Postgres COPY loads them as NULL.

    - whitespace-only strings -> NaN
    - empty strings -> NaN
    - tokens in null_tokens -> NaN
    """
    df = df.copy()

    # Operate only on object/string columns
    obj_cols = df.select_dtypes(include="object").columns

    for col in obj_cols:
        s = df[col]

        if strip_whitespace:
            s = s.str.strip()

        # Replace empty strings with NaN
        s = s.replace("", np.nan)

        # Replace explicit null tokens (e.g. '.', '-')
        if null_tokens:
            s = s.replace(list(null_tokens), np.nan)

        df[col] = s

    return df


def gql(query: str, variables: dict) -> dict:
    """Run one GraphQL operation against Hasura and return its `data`.

    HASURA_URL and HASURA_ADMIN_SECRET are read from the environment at every call. A 502,
    503 or 504 is retried, up to five attempts with a pause that doubles from half a second.
    Any other HTTP status, or a reply that carries GraphQL errors, raises RuntimeError at once.
    """
    hasura_url = str(os.environ.get("HASURA_URL"))
    hasura_admin_secret = str(os.environ.get("HASURA_ADMIN_SECRET"))
    headers = {"x-hasura-admin-secret": hasura_admin_secret}
    for attempt in range(5):
        r = requests.post(
            hasura_url,
            json={"query": query, "variables": variables},
            headers=headers,
            timeout=180,
        )
        if r.status_code == 200:
            payload = r.json()
            if "errors" not in payload:
                return payload["data"]
            raise RuntimeError(payload["errors"])
        if r.status_code in (502, 503, 504):
            time.sleep(0.5 * (2 ** attempt))
            continue
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:800]}")
    raise RuntimeError("Hasura request failed after retries")

