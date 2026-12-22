"""
Offline VEP scoring + GRCh37 CDS→genomic mapping.

No DB and no project imports — reusable given: a VEP offline cache (release 113), the frozen
release-87 GRCh37 GTF (for CDS→genomic), and the genome FASTA. Offline VEP cannot take HGVS
input, so codon/base edits are expressed as **genomic** VCF records (mapped here), then scored
with `--sift b` from the cache.
"""

import os
import re
import gzip
import subprocess
from pathlib import Path

REVCOMP = str.maketrans("ACGTacgt", "TGCAtgca")


def rc(s):
    return s.translate(REVCOMP)[::-1]


def to_dna(codon):
    """Codon string → DNA (uppercase, U→T)."""
    return codon.upper().replace("U", "T")


# ── GRCh37 CDS → genomic mapper (parse CDS features from the release-87 GTF) ──
def load_cds_intervals(gtf_path, wanted):
    """{transcript_id: {'strand': '+/-', 'cds': [(start, end), ...] genomic-ascending}} for `wanted`."""
    pid = re.compile(r'transcript_id "([^"]+)"')
    tx = {}
    with gzip.open(gtf_path, "rt") as fh:
        for line in fh:
            if line[0] == "#":
                continue
            c = line.split("\t")
            if c[2] != "CDS":
                continue
            m = pid.search(c[8])
            if not m or m.group(1) not in wanted:
                continue
            tx.setdefault(m.group(1), {"strand": c[6], "cds": []})["cds"].append((int(c[3]), int(c[4])))
    for t in tx.values():
        t["cds"].sort()
    return tx


def cds_to_genomic(t, pos):
    """1-based CDS coordinate → genomic position (handles split codons + strand)."""
    if t["strand"] == "+":
        rem = pos
        for s, e in t["cds"]:
            L = e - s + 1
            if rem <= L:
                return s + rem - 1
            rem -= L
    else:
        rem = pos
        for s, e in reversed(t["cds"]):
            L = e - s + 1
            if rem <= L:
                return e - rem + 1
            rem -= L
    return None


# ── offline VEP (SIFT) ──
def run_offline_vep(vcf_path, out_path, *, vep_cache, genome_fasta, work_dir, forks=8, assembly="GRCh37"):
    """Run VEP `--offline --cache --sift b` on a genomic VCF. `work_dir` must contain the VCF and
    is where the output is written (both are mounted into the container)."""
    vcf_path, out_path = Path(vcf_path), Path(out_path)
    vep_cache, genome_fasta, work_dir = Path(vep_cache), Path(genome_fasta), Path(work_dir)
    cmd = [
        "docker", "run", "--rm", "-u", f"{os.getuid()}:{os.getgid()}",
        "-v", f"{vep_cache}:/data/vep",
        "-v", f"{work_dir}:/data/io",
        "-v", f"{genome_fasta.parent}:/data/fasta",
        # Pinned by tag, with the digest recorded so drift is detectable:
        #   ensemblorg/ensembl-vep:release_113.0
        #   sha256:c6631c029cf87919b1d60391a3895efa977b55281197b0811b6b1f43e7d27b36
        # A tag is a mutable pointer; set VEP_IMAGE to the digest form
        # (ensemblorg/ensembl-vep@sha256:c6631c...) to pin immutably.
        #
        # Why this is pinned at all: invoked untagged it resolves to :latest, and on
        # 2026-09-18 Docker pulled VEP 116 over the 113 image that produced the paper.
        # Every run then failed with "No cache found for homo_sapiens, version 116" -
        # the cache on disk is 113_GRCh37. An unpinned annotator silently changes the
        # annotation under a pipeline whose numbers are published.
        os.environ.get("VEP_IMAGE", "ensemblorg/ensembl-vep:release_113.0"), "vep",
        "--offline", "--cache", "--dir_cache", "/data/vep",
        "--species", "homo_sapiens", "--assembly", assembly,
        "--fasta", f"/data/fasta/{genome_fasta.name}",
        "--fork", str(forks),
        "-i", f"/data/io/{vcf_path.name}", "-o", f"/data/io/{out_path.name}",
        "--sift", "b", "--transcript_version", "--force_overwrite", "--no_stats",
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"VEP failed:\n{r.stderr[-2000:]}")


def parse_vep(path):
    """Parse a default-format VEP output file → {Uploaded_variation: [row_dicts]}."""
    res, header = {}, None
    for line in Path(path).read_text().splitlines():
        if line.startswith("##"):
            continue
        if line.startswith("#"):
            header = line[1:].split("\t")
            continue
        if header is None:
            continue
        row = dict(zip(header, line.split("\t")))
        res.setdefault(row["Uploaded_variation"], []).append(row)
    return res


#: How often the variant's transcript was missing from VEP's rows, per run.
TRANSCRIPT_MISSES = 0


def row_for_transcript(rows: list[dict], enst: str | None) -> dict:
    """The VEP output row for the variant's own transcript, or {} when it is absent.

    This used to fall back to any row carrying a SIFT score, then to the first row, so an
    edit could be scored with another transcript's SIFT. The Improve bystanders and phase 3
    leave such cases blank, and so does this now (docs/decisions/0013).
    """
    global TRANSCRIPT_MISSES
    base = (enst or "").split(".")[0]
    for r in rows:
        if r.get("Feature", "").split(".")[0] == base:
            return r
    if rows:
        TRANSCRIPT_MISSES += 1
    return {}


def parse_sift(extra):
    """Extract (prediction, score) from a VEP `Extra` column, e.g. 'SIFT=tolerated(0.74)'."""
    for kv in (extra or "").split(";"):
        if kv.startswith("SIFT="):
            m = re.match(r"([a-z_]+)\(([\d.]+)\)", kv[5:])
            if m:
                return m.group(1), float(m.group(2))
    return None, None
