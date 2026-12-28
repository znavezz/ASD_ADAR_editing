"""
Build guides + bystanders for the "Improve" editing class - SFARI protein-coding non-G>A missense
variants that have a scored best neighbor-drill edit (is_best).

Scope + scoring (locked spec):
  * Variant set: SFARI protein-coding, non-G>A, Missense, with an is_best neighbor edit (~1,923).
  * Guides + BLAT off-target: built around the VARIANT position (same as Fix/Rescue).
  * Bystanders: ±10 nt editable A's, EXCLUDING the best edit's intended edit positions (those are
    the therapy, not bystander events).
  * Bystander scoring is offline, like Fix/Rescue: the pinned VEP image with the release-113
    cache, and the local CADD file. It asked the Ensembl GRCh37 REST service until
    docs/decisions/0021.
      - CADD (cadd_raw/cadd_phred): the lone A→G SNV - nucleotide level.
      - SIFT (sift_score/sift_prediction): the amino-acid consequence of the lone A→G - EXCEPT for
        the ≤1 bystander that sits in the variant's own codon, whose SIFT is computed codon-aware
        via a coding delins on the therapy codon (post_codon) + the bystander edit (e.g. GAA→CGG).
      - AlphaMissense is not stored (am_* left null).
  * Marginal/net SIFT is left to the analyst - derivable from the already-stored variant SIFT and
    the intended-edit SIFT (neighbor_edit_scores); no extra columns.

The guide-extraction / bystander-finding / BLAT helpers are copied from phase3 (self-contained).
`populate_improve_guides()` is called by phase3.
"""

import os
import sys
import logging
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd
from Bio.Seq import Seq
from pyfaidx import Fasta
from tqdm import tqdm

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
import cadd_local
import helpers as hp
from . import offline_vep as ov

log = logging.getLogger(__name__)

# module-level config, set by populate_improve_guides()
genome_fasta = cds_fasta = None
needs_chr_prefix = False
BLAT_PATH = None
BLAT_WORKERS = 8
BLAT_DIR = None

BLAT_CHUNK_SIZE = 500
IDENTITY_THRESHOLDS = [100, 95, 90, 85]
col_names = ['matches', 'misMatches', 'repMatches', 'nCount', 'qNumInsert', 'qBaseInsert',
             'tNumInsert', 'tBaseInsert', 'strand', 'qName', 'qSize', 'qStart', 'qEnd',
             'tName', 'tSize', 'tStart', 'tEnd', 'blockCount', 'blockSizes', 'qStarts', 'tStarts']


# _ROOT is pipeline/ - right for the sys.path insert above, since helpers.py lives there.
# Data paths are relative to the REPOSITORY, one level further up. Conflating the two
# resolved Resources/... to pipeline/Resources/... once neighbor_drill moved a level deeper.
from ._repo import REPO as _REPO, resolve as _resolve




# ── guide extraction + bystander finding (verbatim from phase3) ──
def extract_guide(fasta_handle, key, pos, strand="+", n=20):
    """The guide around 1-based `pos` of sequence `key`, and the variant's 0-based index in it.

    The guide is `n` bases either side of the position (fewer at an end of the sequence), in
    upper case. On the minus strand it is reverse-complemented and the index mirrored with it.
    Raises ValueError when the position lies outside the sequence.
    """
    full_seq = fasta_handle[key]
    seq_len = len(full_seq)
    idx = pos - 1
    if idx < 0 or idx >= seq_len:
        raise ValueError(f"Position {pos} out of bounds for {key} ({seq_len})")
    start = max(0, idx - n)
    end = min(seq_len, idx + n + 1)
    guide_seq = str(full_seq[start:end])
    variant_idx = idx - start
    if strand == "-":
        guide_seq = str(Seq(guide_seq).reverse_complement())
        variant_idx = len(guide_seq) - 1 - variant_idx
    return guide_seq.upper(), variant_idx


def find_bystanders(guide, variant_idx, position, strand="+", window_size=10):
    """Editable A's within ±window_size of the variant (variant itself excluded)."""
    position = int(position)
    context = guide.upper().replace("T", "U")
    context_len = len(context)
    out = []
    for i in range(max(0, variant_idx - window_size), min(context_len, variant_idx + window_size + 1)):
        if i == variant_idx:
            continue
        if context[i] == "A":
            offset = i - variant_idx
            if strand == "-":
                offset = -offset
            out.append({"has_u_before": (i > 0 and context[i - 1] == "U"),
                        "has_u_after": (i < context_len - 1 and context[i + 1] == "U"),
                        "position": position + offset})
    return out


def make_guide_obj(guide_type, variant_id, sequence, variant_idx, edit_type=None):
    """A guide object as the rest of this module passes it around.

    The off-target counts and the bystanders start empty and are filled in by later steps.
    `variant_idx` is the variant's 1-based place in `sequence`. An Improve guide has no
    read-through SIFT, so `rescue_sift` is always None.
    """
    return {"hits_85": None, "hits_90": None, "hits_95": None, "hits_100": None,
            "sequence": sequence, "variant_id": variant_id, "variant_idx": variant_idx,
            "bystanders": [], "type": guide_type, "edit_type": edit_type, "rescue_sift": None}


def process_variant_cpu(v, edit_type="Improve"):
    """Guides + bystanders around the VARIANT (no network)."""
    vid = v["id"]
    strand = (v["gene"] or {}).get("strand") or "+"
    chrom = str(v["coordinate"]["chr"])
    if needs_chr_prefix and not chrom.startswith("chr"):
        chrom = "chr" + chrom
    gpos = v["coordinate"]["start"]
    res = {"variant_id": vid, "strand": strand, "chrom": chrom, "transcript_id": None, "tid_ver": None,
           "pre_bystanders": [], "rna_bystanders": [], "dna_guide_obj": None, "rna_guide_obj": None}
    try:
        dna_guide, dna_vi = extract_guide(genome_fasta, chrom, gpos, strand, 20)
    except Exception as e:
        res["error"] = f"pre_mRNA: {e}"
        return res
    res["dna_guide_obj"] = make_guide_obj("pre_mRNA", vid, dna_guide, dna_vi + 1, edit_type)
    res["pre_bystanders"] = find_bystanders(dna_guide, dna_vi, gpos, strand)
    feats = v.get("variants_features") or []
    feat = (feats[0].get("feature") if feats else None) or {}
    tid = feat.get("identifier")
    if tid and v.get("cds_position"):
        tid_ver = f"{tid}.{feat['version_number']}" if feat.get("version_number") else tid
        try:
            cds_pos = int(v["cds_position"])
            rna_guide, rna_vi = extract_guide(cds_fasta, tid_ver, cds_pos)
            res["rna_guide_obj"] = make_guide_obj("mature_mRNA", vid, rna_guide, rna_vi + 1, edit_type)
            res["rna_bystanders"] = find_bystanders(rna_guide, rna_vi, cds_pos)
            res["transcript_id"] = tid
            res["tid_ver"] = tid_ver
        except Exception as e:
            res["error_rna"] = f"mature: {e}"
    return res


# ── BLAT (from phase3; ThreadPool since BLAT is a subprocess) ──
def run_blat_chunk(chunk_guides, reference, chunk_id, guide_type):
    """Align one chunk of guides to `reference` with BLAT and return the PSL rows as a DataFrame.

    Each guide is written to the query FASTA under its variant id, which is how its hits are
    found again. The query file and the result file are removed afterwards. A BLAT that exits
    with an error raises.
    """
    query_path = BLAT_DIR / f"improve_{guide_type}_chunk{chunk_id}.fa"
    results_path = BLAT_DIR / f"improve_{guide_type}_chunk{chunk_id}.psl"
    with open(query_path, "w") as f:
        for g in chunk_guides:
            f.write(f">{g['variant_id']}\n{g['sequence']}\n")
    import subprocess
    subprocess.run([BLAT_PATH, str(reference), str(query_path), str(results_path),
                    "-out=psl", "-stepSize=5", "-repMatch=2253", "-minScore=20", "-minIdentity=0"],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        df = pd.read_csv(results_path, sep="\t", skiprows=5, names=col_names)
    except pd.errors.EmptyDataError:
        df = pd.DataFrame(columns=col_names)
    os.remove(query_path)
    os.remove(results_path)
    return df


def blat_all_guides(guides, reference, guide_type):
    """Off-target counts for a list of guides aligned to `reference`.

    Returns {variant id as text: {"hits_100": n, "hits_95": n, "hits_90": n, "hits_85": n}}:
    the number of BLAT alignments at or above each percent identity, less one at every
    threshold, the one taken to be the guide's own site. A guide with no alignment at all is
    absent from the result.
    """
    if not guides:
        return {}
    chunks = [guides[i:i + BLAT_CHUNK_SIZE] for i in range(0, len(guides), BLAT_CHUNK_SIZE)]
    all_dfs = []
    with ThreadPoolExecutor(max_workers=min(BLAT_WORKERS, len(chunks))) as pool:
        futures = {pool.submit(run_blat_chunk, ch, reference, idx, guide_type): idx for idx, ch in enumerate(chunks)}
        for fut in tqdm(as_completed(futures), total=len(futures), desc=f"BLAT {guide_type}"):
            all_dfs.append(fut.result())
    blat_df = pd.concat(all_dfs, ignore_index=True)
    if blat_df.empty:
        return {}
    blat_df["identity"] = blat_df.apply(lambda r: hp.calculate_psl_percent_identity(
        r["matches"], r["misMatches"], r["repMatches"], r["qNumInsert"], r["tNumInsert"],
        r["qStart"], r["qEnd"], r["tStart"], r["tEnd"]), axis=1)
    blat_df["qName"] = blat_df["qName"].astype(str)
    hits = {}
    for thr in IDENTITY_THRESHOLDS:
        for vid, n in blat_df[blat_df["identity"] >= thr]["qName"].value_counts().to_dict().items():
            hits.setdefault(vid, {})[f"hits_{thr}"] = max(0, n - 1)
    for vid in hits:
        for thr in IDENTITY_THRESHOLDS:
            hits[vid].setdefault(f"hits_{thr}", 0)
    return hits


# ── offline VEP (SIFT, codons, consequence) ──
def _annotate_offline(hgvs_list, *, gtf, vep_cache, genome_fasta, work_dir, forks):
    """{hgvs: answer} for the bystander questions, from the pinned VEP image and cache.

    The answers are shaped like the Ensembl REST ones this used to fetch, and carry VEP's
    picked transcript only, as the service did with pick=1. A question that cannot be placed
    on the genome has None.
    """
    uniq = sorted(set(hgvs_list))
    entries = ov.vep_hgvs_offline(uniq, gtf_path=gtf, vep_cache=vep_cache, genome_fasta=genome_fasta,
                                  work_dir=work_dir, forks=forks, name="improve_bystanders")
    n_answered = sum(1 for e in entries if e and e["transcript_consequences"])
    log.info(f"[improve_guides] offline VEP: {n_answered:,} of {len(uniq):,} questions answered")
    return dict(zip(uniq, entries))


def _cadd_allele(lone_entry, lone_tc):
    """The genomic allele whose CADD a bystander gets, or None.

    CADD belongs to the lone A→G base change. The Ensembl service delivered it inside the
    annotation of the transcript it picked, so a bystander answered for another transcript had
    no CADD. The local file knows no transcript, and that rule is kept by asking for a score
    only where the variant's own transcript was annotated (`lone_tc` is not empty).
    """
    return cadd_local.vep_snv(lone_entry) if lone_tc else None


#: How often VEP picked a transcript other than the variant's, per run.
TRANSCRIPT_MISSES = 0


def _pick_tc(entry: dict | None, transcript_id: str | None = None) -> dict:
    """The annotation of `transcript_id` in a VEP answer, or {} when it is absent.

    An answer carries one transcript, the one VEP picks, usually but not always the one asked
    about. This used to fall back to whatever transcript came back, scoring the bystander
    with another isoform's codon, SIFT and consequence; phase 3 leaves it blank, and so does
    this now (docs/decisions/0013).
    """
    global TRANSCRIPT_MISSES
    if entry is None:
        return {}
    tcs = entry.get("transcript_consequences", []) or []
    if transcript_id:
        match = next((t for t in tcs if t.get("transcript_id") == transcript_id), None)
        if match is None and tcs:
            TRANSCRIPT_MISSES += 1
        return match or {}
    return tcs[0] if tcs else {}


GET_IMPROVE_GUIDE_VARIANTS = """
query($limit: Int!, $offset: Int!) {
  variants(
    where: {
      class: {_eq: "SNV"}
      _not: {_or: [
        {ref: {_eq: "G"}, alt: {_eq: "A"}, gene: {strand: {_eq: "+"}}}
        {ref: {_eq: "C"}, alt: {_eq: "T"}, gene: {strand: {_eq: "-"}}}
        {variants_guides: {edit_type: {_eq: "Improve"}}}
      ]}
      variants_features: {feature: {biotype: {name: {_eq: "protein_coding"}}}}
      gene: {genes_quantitative_scores: {quantitative_score: {name: {_eq: "SFARI Gene Score"}}}}
      variants_consequences: {consequence: {name: {_eq: "Missense"}}}
      neighbor_edits: {is_best: {_eq: true}}
    }
    order_by: {id: asc} limit: $limit offset: $offset
  ) {
    id cds_position position_in_codon
    gene { strand }
    coordinate { chr start }
    variants_features(where: {feature: {type: {_eq: "Transcript"}}}) { feature { identifier version_number } }
    ref_codon { nt1 nt2 nt3 }
    best: neighbor_edits(where: {is_best: {_eq: true}}) {
      edited_positions edited_cds_positions
      post_codon { nt1 nt2 nt3 }
    }
  }
}
"""

INSERT_GUIDES = """
mutation($objects: [guides_insert_input!]!) {
  insert_guides(objects: $objects,
    on_conflict: {constraint: guides_sequence_type_key, update_columns: [hits_85, hits_90, hits_95, hits_100]}
  ) { affected_rows returning { id sequence type } }
}
"""
INSERT_BYSTANDERS = """
mutation($objects: [bystanders_insert_input!]!) {
  insert_bystanders(objects: $objects, on_conflict: {constraint: bystanders_pkey, update_columns: []}) { affected_rows }
}
"""


def _prepare_guide(g):
    """The nested insert object for one guide: the guide row and, under it, the link to its
    variant. Bystanders are inserted separately, once the guide ids are known."""
    return {"sequence": g["sequence"], "type": g["type"],
            "hits_85": g["hits_85"], "hits_90": g["hits_90"], "hits_95": g["hits_95"], "hits_100": g["hits_100"],
            "variants_guides": {"data": [{"variant_id": g["variant_id"], "variant_idx": g["variant_idx"],
                                          "edit_type": g.get("edit_type"), "rescue_sift": None}],
                                "on_conflict": {"constraint": "variants_guides_pkey",
                                                "update_columns": ["variant_idx", "edit_type", "rescue_sift"]}}}


def _fetch_variants(gql, limit):
    """The variants that need Improve guides, read 1,000 at a time, at most `limit` of them
    (None for all). The query leaves out variants that already have an Improve guide."""
    rows, offset, page = [], 0, 1000
    while True:
        ps = page if limit is None else min(page, limit - len(rows))
        if ps <= 0:
            break
        batch = gql(GET_IMPROVE_GUIDE_VARIANTS, {"limit": ps, "offset": offset})["variants"]
        rows.extend(batch)
        if len(batch) < ps:
            break
        offset += ps
    return rows


def populate_improve_guides(limit=None, dry_run=False, forks=8):
    """Build + insert Improve guides + bystanders (offline SIFT, CADD from the local file).
    Reads paths from env."""
    global genome_fasta, cds_fasta, needs_chr_prefix, BLAT_PATH, BLAT_WORKERS, BLAT_DIR
    gql = hp.gql
    GENOME = _resolve(os.environ["GENOME_REFERENCE_HG19"])
    CDS_REFERENCE = _resolve(os.environ["CDS_REFERENCE"])
    MANE_CDS_REFERENCE = _resolve(os.environ["MANE_CDS_REFERENCE"])
    BLAT_PATH = os.environ["BLAT_PATH"]
    hp.check_pinned_binary(BLAT_PATH, "BLAT")
    BLAT_WORKERS = int(os.environ["BLAT_WORKERS"])
    VEP_CACHE = _resolve(os.environ["VEP_CACHE"])
    WORK_DIR = _resolve(os.environ["WORK_DIR"])
    BLAT_DIR = WORK_DIR / "blat_results"
    BLAT_DIR.mkdir(parents=True, exist_ok=True)
    gtf = _resolve(os.environ.get("NEIGHBOR_DRILL_GTF", "Resources/Homo_sapiens.GRCh37.87.gtf.gz"))

    genome_fasta = Fasta(str(GENOME), as_raw=True)
    cds_fasta = Fasta(str(CDS_REFERENCE), as_raw=True)
    needs_chr_prefix = any(k.startswith("chr") for k in genome_fasta.keys())

    codon_lookup = {ov.to_dna(f"{c['nt1']}{c['nt2']}{c['nt3']}"): c["id"]
                    for c in gql("query { codons { id nt1 nt2 nt3 } }", {})["codons"]}
    variants = _fetch_variants(gql, limit)
    log.info(f"[improve_guides] variants: {len(variants)}")
    if not variants:
        return
    vmap = {v["id"]: v for v in variants}
    wanted = {v["variants_features"][0]["feature"]["identifier"]
              for v in variants if v.get("variants_features")}
    tx = ov.load_cds_intervals(gtf, wanted)

    results = [process_variant_cpu(v) for v in variants]

    # ── per-variant codon geometry: intended-edit positions + variant-codon positions ──
    # geom[vid] = {edited_g, edited_c, codon_g(list of 3), codon_cds_start, post_dna, tid_ver, strand}
    geom = {}
    for v in variants:
        vid = v["id"]
        best = (v.get("best") or [None])[0]
        feats = v.get("variants_features") or []
        feat = (feats[0].get("feature") if feats else None) or {}
        tid = feat.get("identifier")
        tid_ver = f"{tid}.{feat['version_number']}" if (tid and feat.get("version_number")) else tid
        t = tx.get(tid)
        pic = v.get("position_in_codon")
        cds_pos = v.get("cds_position")
        if not (best and t and pic and cds_pos):
            geom[vid] = None
            continue
        codon_cds_start = int(cds_pos) - (int(pic) - 1)
        codon_c = [codon_cds_start + i for i in range(3)]
        codon_g = [ov.cds_to_genomic(t, p) for p in codon_c]
        edited_c = set(best.get("edited_cds_positions") or [])
        edited_g = {ov.cds_to_genomic(t, p) for p in edited_c}
        post_dna = ov.to_dna(f"{best['post_codon']['nt1']}{best['post_codon']['nt2']}{best['post_codon']['nt3']}") \
            if best.get("post_codon") else None
        geom[vid] = {"edited_g": edited_g, "edited_c": edited_c, "codon_g": codon_g, "codon_c": codon_c,
                     "codon_cds_start": codon_cds_start, "post_dna": post_dna, "tid_ver": tid_ver,
                     "strand": (v["gene"] or {}).get("strand") or "+"}

    # ── build bystander HGVS (lone A→G for all; codon-delins for same-codon), collect ──
    # each retained bystander gets: kind ('p'/'r'), _lone (hgvs), _same (bool), _delins (hgvs|None), _gpos/_cpos
    all_hgvs = []
    for r in results:
        vid = r["variant_id"]
        g = geom.get(vid)
        if g is None:
            r["pre_bystanders"] = []; r["rna_bystanders"] = []
            continue
        chrom_vep = r["chrom"][3:] if r["chrom"].startswith("chr") else r["chrom"]
        allele = "T>C" if r["strand"] == "-" else "A>G"
        # pre (genomic)
        kept = []
        for b in r["pre_bystanders"]:
            gp = b["position"]
            if gp in g["edited_g"]:
                continue                                   # intended edit → not a bystander
            b["_lone"] = f"{chrom_vep}:g.{gp}{allele}"
            b["_gpos"] = gp
            b["_same"] = gp in g["codon_g"]
            b["_delins"] = _codon_delins(g, codon_idx=(g["codon_g"].index(gp) if b["_same"] else None))
            kept.append(b); all_hgvs.append(b["_lone"])
            if b["_delins"]:
                all_hgvs.append(b["_delins"])
        r["pre_bystanders"] = kept
        # mature (cds)
        kept = []
        for b in r["rna_bystanders"]:
            cp = b["position"]
            if cp in g["edited_c"]:
                continue
            b["_lone"] = f"{g['tid_ver']}:c.{cp}A>G"
            b["_cpos"] = cp
            b["_same"] = cp in g["codon_c"]
            b["_delins"] = _codon_delins(g, codon_idx=(cp - g["codon_cds_start"] if b["_same"] else None))
            kept.append(b); all_hgvs.append(b["_lone"])
            if b["_delins"]:
                all_hgvs.append(b["_delins"])
        r["rna_bystanders"] = kept

    n_pre = sum(len(r["pre_bystanders"]) for r in results)
    n_rna = sum(len(r["rna_bystanders"]) for r in results)
    log.info(f"[improve_guides] bystanders: pre={n_pre} mature={n_rna} | VEP HGVS queries: {len(set(all_hgvs))}")
    vep = _annotate_offline(all_hgvs, gtf=gtf, vep_cache=VEP_CACHE, genome_fasta=GENOME,
                            work_dir=WORK_DIR / "improve_bystander_vep", forks=forks) if all_hgvs else {}
    # Every bystander built below, with the genomic allele of its lone A→G, for the CADD
    # lookup after the loop.
    bystander_records: list[dict] = []
    bystander_alleles: list[cadd_local.Allele | None] = []

    def bystander_obj(r, kind, b):
        """The bystander record for one adenosine `b` of the variant result `r`.

        `kind` is "p" for the pre-mRNA guide, where the position is genomic, and "r" for the
        mature-mRNA guide, where it is a CDS position. Codons, SIFT and consequence come from
        the codon-aware answer when one was asked for (a bystander in the variant's own
        codon), and from the lone A→G answer otherwise. Also queues the record and its
        genomic allele for the CADD lookup that follows.
        """
        g = geom[r["variant_id"]]
        tid = r["transcript_id"]
        lone_tc = _pick_tc(vep.get(b["_lone"]), tid)
        score_tc = _pick_tc(vep.get(b["_delins"]), tid) if b.get("_delins") else lone_tc
        codons = (score_tc.get("codons") or "").upper()
        ref_c = codons.split("/")[0] if "/" in codons else None
        alt_c = codons.split("/")[1] if "/" in codons else None
        cons = score_tc.get("consequence_terms") or []
        obj = {"in_cds": kind == "r",
               "genomic_position": b["_gpos"] if kind == "p" else None,
               "cds_position": b["position"] if kind == "r" else None,
               "has_u_before": b["has_u_before"], "has_u_after": b["has_u_after"],
               "cadd_raw": None, "cadd_phred": None,
               "sift_score": score_tc.get("sift_score"), "sift_prediction": score_tc.get("sift_prediction"),
               "ref_codon_id": codon_lookup.get(ref_c) if ref_c else None,
               "alt_codon_id": codon_lookup.get(alt_c) if alt_c else None,
               "consequence_names": hp.consequence_terms_to_regions(cons)}
        bystander_records.append(obj)
        bystander_alleles.append(_cadd_allele(vep.get(b["_lone"]), lone_tc))
        return obj

    all_guides = []
    for r in results:
        if r["dna_guide_obj"]:
            r["dna_guide_obj"]["bystanders"] = [bystander_obj(r, "p", b) for b in r["pre_bystanders"]]
            all_guides.append(r["dna_guide_obj"])
        if r["rna_guide_obj"]:
            r["rna_guide_obj"]["bystanders"] = [bystander_obj(r, "r", b) for b in r["rna_bystanders"]]
            all_guides.append(r["rna_guide_obj"])

    # CADD of the lone A→G comes from the checksummed local file, as it does for Fix and Rescue
    # bystanders in phase 3 and for variants in phase 2 (docs/decisions/0011, 0016).
    n_scored = cadd_local.score_from_file(bystander_records, bystander_alleles, cadd_local.tabix_runner())
    log.info(f"[improve_guides] bystander CADD from the local file: {n_scored:,} of {len(bystander_records):,} scored")

    # ── BLAT off-target (guides are around the variant) ──
    pre = [g for g in all_guides if g["type"] == "pre_mRNA" and g["sequence"]]
    mat = [g for g in all_guides if g["type"] == "mature_mRNA" and g["sequence"]]
    pre_hits = blat_all_guides(pre, GENOME, "pre_mRNA")
    mat_hits = blat_all_guides(mat, MANE_CDS_REFERENCE, "mature_mRNA")
    for g in all_guides:
        h = (pre_hits if g["type"] == "pre_mRNA" else mat_hits).get(str(g["variant_id"]))
        for thr in IDENTITY_THRESHOLDS:
            g[f"hits_{thr}"] = (h or {}).get(f"hits_{thr}", 0)

    n_by = sum(len(g["bystanders"]) for g in all_guides)
    n_cadd = sum(1 for g in all_guides for b in g["bystanders"] if b["cadd_phred"] is not None)
    n_same = sum(1 for r in results for b in (r["pre_bystanders"] + r["rna_bystanders"]) if b.get("_delins"))
    log.info(f"[improve_guides] VEP picked another transcript {TRANSCRIPT_MISSES} times; "
             f"those annotations are left blank")
    log.info(f"[improve_guides] guides: {len(all_guides)} | bystanders: {n_by} (cadd non-null: {n_cadd}) "
             f"| same-codon (codon-aware SIFT): {n_same}")
    if dry_run:
        log.info("[improve_guides] --dry-run: not writing.")
        return

    guide_ids: dict[tuple[str, str], int] = {}
    for i in tqdm(range(0, len(all_guides), 100), desc="Insert guides"):
        res = gql(INSERT_GUIDES, {"objects": [_prepare_guide(g) for g in all_guides[i:i + 100]]})
        for ret in res["insert_guides"]["returning"]:
            guide_ids[(ret["sequence"], ret["type"])] = ret["id"]
    # Linked from every guide object, so variants sharing a guide each keep their own
    # bystanders (hp.guide_links, docs/decisions/0010).
    bystander_objs = []
    for guide_id, g in hp.guide_links(all_guides, guide_ids):
        for b in g["bystanders"]:
            obj = {"guide_id": guide_id, "variant_id": g["variant_id"], "in_cds": b["in_cds"],
                   "genomic_position": b["genomic_position"], "cds_position": b["cds_position"],
                   "has_u_before": b["has_u_before"], "has_u_after": b["has_u_after"],
                   "cadd_raw": b["cadd_raw"], "cadd_phred": b["cadd_phred"],
                   "sift_score": b["sift_score"], "sift_prediction": b["sift_prediction"],
                   "ref_codon_id": b["ref_codon_id"], "alt_codon_id": b["alt_codon_id"]}
            if b["consequence_names"]:
                obj["bystanders_consequences"] = {"data": [
                    {"consequence": {"data": {"name": n}, "on_conflict": {"constraint": "consequences_name_key", "update_columns": ["name"]}}}
                    for n in b["consequence_names"]],
                    "on_conflict": {"constraint": "bystanders_consequences_pkey", "update_columns": []}}
            bystander_objs.append(obj)

    tot_by = 0
    for i in tqdm(range(0, len(bystander_objs), 500), desc="Insert bystanders"):
        tot_by += gql(INSERT_BYSTANDERS, {"objects": bystander_objs[i:i + 500]})["insert_bystanders"]["affected_rows"]
    log.info(f"[improve_guides] ✅ inserted {len(all_guides)} guides and {tot_by} bystander rows (affected).")


def _codon_delins(g, codon_idx):
    """Coding delins for a same-codon bystander: therapy codon (post_codon) + the bystander A→G."""
    if codon_idx is None or g.get("post_dna") is None:
        return None
    chars = list(g["post_dna"])
    if chars[codon_idx] != "A":            # bystander must be an unedited A in the therapy codon
        return None
    chars[codon_idx] = "G"
    full_alt = "".join(chars)
    s = g["codon_cds_start"]
    return f"{g['tid_ver']}:c.{s}_{s + 2}delins{full_alt}"
