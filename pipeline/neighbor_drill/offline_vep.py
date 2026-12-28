"""
Offline VEP scoring + GRCh37 CDS→genomic mapping.

No DB and no project imports - reusable given: a VEP offline cache (release 113), the frozen
release-87 GRCh37 GTF (for CDS→genomic), and the genome FASTA. Offline VEP cannot take HGVS
input, so codon/base edits are expressed as **genomic** VCF records (mapped here), then scored
with `--sift b` from the cache.
"""

import os
import re
import gzip
import subprocess
from pathlib import Path
from typing import Callable

REVCOMP = str.maketrans("ACGTacgt", "TGCAtgca")


def rc(s):
    """Reverse complement of a DNA string; the case of each base is kept."""
    return s.translate(REVCOMP)[::-1]


def to_dna(codon):
    """Codon string → DNA (uppercase, U→T)."""
    return codon.upper().replace("U", "T")


# ── GRCh37 CDS → genomic mapper (parse CDS features from the release-87 GTF) ──
def load_cds_intervals(gtf_path, wanted, with_stop_codon: bool = False):
    """{transcript_id: {'strand': '+/-', 'chrom': name, 'cds': [(start, end), ...] genomic-ascending,
    'pad': bases missing from an incomplete first codon}} for `wanted`.

    `pad` is 0 for a complete coding sequence. One annotated without its start begins inside a
    codon, and the phase of its first CDS feature says where. VEP counts the missing bases when
    it numbers such a sequence, and the CDS sequence file holds an N for each; the features
    here start at the first base that exists (`cds_to_genomic`).

    Ensembl's GTF keeps the stop codon out of the CDS features, as a separate `stop_codon`
    feature, while coding HGVS numbering counts it: CHD8's CDS features sum to 7,743 bases,
    its 2,581 codons, and c.7744-7746 is the stop. `with_stop_codon` adds it so those positions
    map. The neighbor-edit scorer, which never edits a stop, keeps the default.
    """
    pid = re.compile(r'transcript_id "([^"]+)"')
    tx = {}
    phases = {}   # transcript -> {(start, end): phase} of its CDS features
    with gzip.open(gtf_path, "rt") as fh:
        for line in fh:
            if line[0] == "#":
                continue
            c = line.split("\t")
            if c[2] != "CDS" and not (with_stop_codon and c[2] == "stop_codon"):
                continue
            m = pid.search(c[8])
            if not m or m.group(1) not in wanted:
                continue
            tx.setdefault(m.group(1), {"strand": c[6], "chrom": c[0], "cds": []})["cds"].append((int(c[3]), int(c[4])))
            if c[2] == "CDS":
                phases.setdefault(m.group(1), {})[(int(c[3]), int(c[4]))] = int(c[7])
    for tid, t in tx.items():
        t["cds"].sort()
        coding = sorted(phases.get(tid, {}))
        first = coding[0 if t["strand"] == "+" else -1] if coding else None
        t["pad"] = (3 - phases[tid][first]) % 3 if first else 0
    return tx


def cds_to_genomic(t, pos):
    """1-based CDS coordinate, as VEP numbers it → genomic position (handles split codons + strand).

    Every coding position in the pipeline is VEP's: it is the stored `cds_position`, or it was
    counted along the CDS sequence file, which is numbered the same way. Where the coding
    sequence is annotated without its start, that numbering counts the bases missing from the
    first codon (`t["pad"]`, from `load_cds_intervals`), and they come off here. A position
    inside the pad has no base on the genome and gives None.
    """
    pos = pos - t.get("pad", 0)
    if pos < 1:
        return None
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
def run_offline_vep(vcf_path, out_path, *, vep_cache, genome_fasta, work_dir, forks=8, assembly="GRCh37",
                    extra_args=()):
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
        *extra_args,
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


# ── Offline stand-in for the Ensembl REST HGVS call ──
#: An HGVS string as phase 3 and the Improve pipeline build it: genomic for a bystander of a
#: pre-mRNA guide, coding for one of a mature-mRNA guide, and a replacement of a whole codon
#: for the read-through score and for a bystander in the variant's own codon.
_GENOMIC_HGVS = re.compile(r"^(\w+):g\.(\d+)([ACGT])>([ACGT])$")
_CODING_HGVS = re.compile(r"^(ENST\d+)(?:\.\d+)?:c\.(\d+)([ACGT])>([ACGT])$")
_CODING_DELINS = re.compile(r"^(ENST\d+)(?:\.\d+)?:c\.(\d+)_(\d+)delins([ACGT]+)$")
_AM_PLUGIN = "AlphaMissense,file=/data/vep/Plugins/AlphaMissense_hg19.tsv.gz,cols=all"

#: (chromosome, position, reference allele, alternate allele) on the genome's forward strand.
VcfRecord = tuple[str, int, str, str]
#: Returns the genome's bases for (chromosome, first position, last position), 1-based.
ReferenceBases = Callable[[str, int, int], str]


def hgvs_to_vcf_record(hgvs: str, cds: dict, ref_bases: ReferenceBases | None = None) -> VcfRecord | None:
    """(chrom, position, ref, alt) on the genome for one HGVS string, or None.

    `cds` is `load_cds_intervals` output for the transcripts the coding HGVS name. A coding
    A>G on a minus-strand transcript is T>C on the genome.

    A codon replacement (`c.START_ENDdelinsNNN`) becomes the span between the genomic
    positions of its two ends, with the genome's own bases as the reference allele, read
    through `ref_bases`. When an intron splits the codon the span includes the intron, and VEP
    still reports the codon change and its SIFT for such a record unless it trims bases the two
    alleles share.

    The reference base a single-base change states is written as it is. The Ensembl service
    refused a question whose stated base did not match the genome; nothing checks it here.
    """
    m = _GENOMIC_HGVS.match(hgvs)
    if m:
        return m.group(1), int(m.group(2)), m.group(3), m.group(4)
    m = _CODING_DELINS.match(hgvs)
    if m:
        if ref_bases is None or m.group(1) not in cds:
            return None
        t = cds[m.group(1)]
        ends = [cds_to_genomic(t, int(m.group(2))), cds_to_genomic(t, int(m.group(3)))]
        if None in ends:
            return None
        chrom, start, end = _bare_chrom(t.get("chrom")), min(ends), max(ends)
        alt = rc(m.group(4)) if t["strand"] == "-" else m.group(4)
        return chrom, start, ref_bases(chrom, start, end), alt
    m = _CODING_HGVS.match(hgvs)
    if not m or m.group(1) not in cds:
        return None
    t = cds[m.group(1)]
    pos = cds_to_genomic(t, int(m.group(2)))
    if pos is None:
        return None
    ref, alt = m.group(3), m.group(4)
    if t["strand"] == "-":
        ref, alt = ref.translate(REVCOMP), alt.translate(REVCOMP)
    return _bare_chrom(t.get("chrom")), pos, ref, alt


def record_id(record: VcfRecord) -> str:
    """The identifier a record carries into VEP and back, unique per record.

    A codon split by an intron has the whole intron as its reference allele, so a long
    reference is named by its length instead of its bases.
    """
    chrom, pos, ref, alt = record
    return f"{chrom}_{pos}_{ref if len(ref) <= 50 else f'{len(ref)}bp'}/{alt}"


def genome_reader(genome_fasta: Path) -> ReferenceBases:
    """Read reference bases from the indexed genome FASTA, whether or not it names
    chromosomes with a `chr` prefix."""
    from pyfaidx import Fasta
    fasta = Fasta(str(genome_fasta), as_raw=True)
    prefixed = any(name.startswith("chr") for name in fasta.keys())

    def read(chrom: str, start: int, end: int) -> str:
        """The bases from `start` to `end`, both 1-based and included, in upper case."""
        return str(fasta[f"chr{chrom}" if prefixed else chrom][start - 1:end]).upper()

    return read


def _bare_chrom(chrom: str | None) -> str:
    """Bare chromosome name, as the cache and the CADD file use."""
    chrom = str(chrom or "")
    return chrom[3:] if chrom.lower().startswith("chr") else chrom


def rest_shaped_entries(hgvs_list: list[str], records: list[VcfRecord | None],
                        vep_rows: dict[str, list[dict]]) -> list[dict | None]:
    """Turn offline VEP rows into what the Ensembl REST HGVS call returned, one per HGVS.

    REST was called with pick=1, so each answer carries a single transcript: the one VEP's pick
    algorithm chooses. `--flag_pick` marks the same row offline (PICK=1), and only that row is
    returned, so the code that reads the answers behaves exactly as before.
    """
    out: list[dict | None] = []
    for hgvs, rec in zip(hgvs_list, records):
        if rec is None:
            out.append(None)
            continue
        chrom, pos, ref, alt = rec
        rows = vep_rows.get(record_id(rec)) or []
        picked = [r for r in rows if "PICK=1" in r.get("Extra", "").split(";")]
        tcs = []
        for r in picked:
            if not r.get("Feature", "").startswith("ENST"):
                continue
            extra = dict(kv.split("=", 1) for kv in r.get("Extra", "").split(";") if "=" in kv)
            pred, score = parse_sift(r.get("Extra", ""))
            tc = {"transcript_id": r["Feature"].split(".")[0],
                  "consequence_terms": [c for c in r.get("Consequence", "").split(",") if c],
                  "codons": None if r.get("Codons", "-") == "-" else r["Codons"],
                  "sift_prediction": pred, "sift_score": score}
            if "am_pathogenicity" in extra:
                tc["alphamissense"] = {"am_pathogenicity": float(extra["am_pathogenicity"]),
                                       "am_class": extra.get("am_class")}
            tcs.append(tc)
        out.append({"input": hgvs, "seq_region_name": chrom, "start": pos,
                    "allele_string": f"{ref}/{alt}", "transcript_consequences": tcs})
    return out


def vep_hgvs_offline(hgvs_list: list[str], *, gtf_path: Path, vep_cache: Path, genome_fasta: Path,
                     work_dir: Path, forks: int = 32, name: str = "bystanders") -> list[dict | None]:
    """Annotate HGVS strings offline, with the pinned image and cache, shaped like REST answers.

    Replaces the Ensembl GRCh37 REST call, whose answers drifted between builds (8,627 bystander
    AlphaMissense values appeared between May and November 2026; docs/decisions/0009, 0014).
    `name` names the two files written into `work_dir`, the VCF sent to VEP and its answer.
    """
    tids = {m.group(1) for h in hgvs_list if (m := _CODING_HGVS.match(h) or _CODING_DELINS.match(h))}
    cds = load_cds_intervals(gtf_path, tids, with_stop_codon=True)
    ref_bases = genome_reader(genome_fasta) if any(_CODING_DELINS.match(h) for h in hgvs_list) else None
    records = [hgvs_to_vcf_record(h, cds, ref_bases) for h in hgvs_list]
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    vcf, out = work_dir / f"{name}.vcf", work_dir / f"{name}_vep.txt"
    unique = sorted({r for r in records if r is not None}, key=lambda r: (r[0], r[1], r[3], r[2]))
    with open(vcf, "w") as fh:
        fh.write("##fileformat=VCFv4.2\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n")
        for record in unique:
            chrom, pos, ref, alt = record
            fh.write(f"{chrom}\t{pos}\t{record_id(record)}\t{ref}\t{alt}\t.\t.\t.\n")
    run_offline_vep(vcf, out, vep_cache=vep_cache, genome_fasta=genome_fasta, work_dir=work_dir,
                    forks=forks, extra_args=["--flag_pick", "--plugin", _AM_PLUGIN])
    return rest_shaped_entries(hgvs_list, records, parse_vep(out))

