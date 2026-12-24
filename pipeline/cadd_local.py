"""Read CADD from the published whole-genome SNV file rather than over the network.

The Methods states the scores were taken from the CADD v1.7 GRCh37 file
(`whole_genome_SNVs.tsv.gz`, MD5 `fa3ee79df2f509ead49438f60209566d`). The pipeline did not:
it asked `grch37.rest.ensembl.org` for `?CADD=1`, 1,010 batches of 200, which took 1h39m of
the 2026-09-15 run and left no record of which CADD build answered.

Ensembl was evidently serving that same build. Checked on 2026-09-19 across every CADD-scored
SNV in the database:

    checked 281,812 | agree 281,812 | disagree 0 | absent 0 | largest PHRED difference 0
    CADD >= 20: 29,654 both, delta 0      CADD >= 25: 20,025 both, delta 0

CADD >= 25 gates the published bystander breakdown, so that is not an incidental agreement.
Reading the file therefore moves no published number and makes the Methods sentence true.

The file is ~85 GB, tabix-indexed, one row per (position, alternate base), read with a single
`tabix -R` per batch.

**What this actually costs, measured rather than assumed.** On the analysis host the file sits
on NFS, so every region costs a network round-trip of about 7.9 ms. That, not tabix or
decompression, is the whole cost:

    Ensembl REST, 1,010 batches of 200          1h 39m
    tabix, 281,627 single-base regions            37m 16s
    tabix, regions merged at 10 kb                23m 45s

So this is roughly 2.7x faster than the network, not the "seconds" a local file suggests.
Grouping the regions differently does not help: batches of 100, 2,000 and 10,000 all cost the
same 8 ms per variant, because the number of round-trips is the same however they are grouped.

**Merging is deliberately not done**, even though it is the faster tabix call. Merging at
10 kb collapses 281,627 regions into 91,415 and saves 13 minutes of round-trips, but it makes
tabix return every row in the spanned 654 Mb: about 1.96 billion rows instead of 844,881, a
2,300x increase in what Python must parse. That costs more than it saves and would need
streaming to avoid buffering ~120 GB of text. The saving is real but it is in the wrong place.

The honest reasons to prefer this over REST are therefore not speed alone: it removes a live
network dependency from a pipeline whose numbers are published, and it makes the Methods
sentence describe what the code does.
"""
import os
import shutil
import subprocess
import tempfile
from typing import Any, Callable, Iterable, Mapping, MutableMapping, Sequence

#: (chromosome, position, reference base, alternate base): the key of a row in the file.
Allele = tuple[str, int, str, str]
#: Takes tabix regions, returns the file's matching lines (`tabix_runner`, or a fake).
Runner = Callable[[list[tuple[str, int, int]]], Iterable[str]]

#: Where the file sits relative to a clone. CADD_FILE overrides it; on the analysis host it
#: points into the VEP plugin directory, which is why it is configuration and not a constant.
DEFAULT_CADD_FILE = "Resources/CADD/v1.7_GRCh37/whole_genome_SNVs.tsv.gz"


#: Size of the CADD v1.7 GRCh37 payload, from docs/provenance.md. Checked instead of the MD5
#: because hashing 85 GB on every run is not free and this catches the case that matters.
CADD_V17_GRCH37_BYTES = 85_228_947_819


def verify_cadd_file(cadd_file, expected_bytes=CADD_V17_GRCH37_BYTES) -> None:
    """Refuse a file that is not the whole, indexed CADD release.

    docs/provenance.md records a truncated decoy with the same filename one directory up:
    1.37 GB, no `.tbi`, ending mid-record at chr1:46,933,893. The danger is that tabix does
    not fail on a truncated file - it returns no rows - so a run against it looks complete
    while every score past chr1 is silently missing, biased by genomic position. Nothing
    downstream could tell that apart from "this variant has no CADD score".

    Pass `expected_bytes=None` to use a different CADD release deliberately.
    """
    if not os.path.exists(cadd_file):
        raise RuntimeError(
            f"the CADD file is missing: {cadd_file}. Set CADD_FILE to the CADD v1.7 GRCh37 "
            "whole_genome_SNVs.tsv.gz, which must sit beside its .tbi index."
        )
    if not os.path.exists(cadd_file + ".tbi"):
        raise RuntimeError(
            f"{cadd_file} has no .tbi index beside it. An unindexed file of this name is the "
            "truncated copy described in docs/provenance.md; tabix would return no rows from "
            "it rather than failing, and the run would look complete."
        )
    if expected_bytes is not None:
        actual = os.path.getsize(cadd_file)
        if actual != expected_bytes:
            raise RuntimeError(
                f"{cadd_file} is {actual:,} bytes; CADD v1.7 GRCh37 is {expected_bytes:,} "
                f"(docs/provenance.md). A short file is truncated and tabix reads it without "
                f"complaint. If this is deliberately a different release, record it in "
                f"Resources/manifest.tsv and set CADD_EXPECTED_BYTES=0 to waive this check."
            )


def normalise_chromosome(chrom) -> str:
    """Drop a `chr` prefix. The database and the CADD file both use bare names, and a
    prefix arriving from anywhere else would match nothing rather than raise."""
    name = str(chrom)
    return name[3:] if name[:3].lower() == "chr" else name


def index_cadd_rows(lines) -> dict[tuple[str, int, str, str], tuple[float, float]]:
    """Index `chrom, pos, ref, alt, raw, phred` rows by their full allele key.

    The alternate base belongs in the key: a position carries one row per substitution, so
    keying on position alone would hand every variant whichever row was read last.
    """
    index: dict[tuple[str, int, str, str], tuple[float, float]] = {}
    for line in lines:
        if not line or line.startswith("#"):
            continue
        parts = line.rstrip("\n").split("\t")
        if len(parts) < 6:
            continue
        chrom, position, ref, alt, raw, phred = parts[:6]
        try:
            index[(normalise_chromosome(chrom), int(position), ref, alt)] = (float(raw), float(phred))
        except ValueError:
            continue
    return index


def regions_for(variants) -> list[tuple[str, int, int]]:
    """The distinct positions to scan, as tabix's half-open intervals, in file order.

    Several alternate alleles at one position need only one region, and sorting keeps the
    scan sequential over an 85 GB file instead of seeking back and forth.
    """
    positions = {
        (normalise_chromosome(chrom), int(position) - 1, int(position))
        for _, chrom, position, _, _ in variants
    }
    return sorted(positions, key=lambda r: (r[0], r[1]))


def match_variants(variants, index) -> dict:
    """Attach each variant its own allele's scores.

    A variant with no row is left out entirely rather than given a zero: a zero would read
    as "not deleterious" and fall below every CADD threshold in the analysis. Indels find
    nothing, which is correct - the file holds SNVs only, and so does the published set.
    """
    found = {}
    for variant_id, chrom, position, ref, alt in variants:
        scores = index.get((normalise_chromosome(chrom), int(position), ref, alt))
        if scores is None:
            continue
        found[variant_id] = {"cadd_raw": scores[0], "cadd_phred": scores[1]}
    return found


def lookup_cadd(variants, runner) -> dict:
    """Scores for a batch of `(variant_id, chrom, position, ref, alt)`, in one pass.

    `runner` takes the region list and returns the matching lines, so every caller above
    this point is testable without the file or tabix.
    """
    variants = list(variants)
    if not variants:
        return {}
    return match_variants(variants, index_cadd_rows(runner(regions_for(variants))))


def tabix_runner(cadd_file=None, tabix_binary=None):
    """A `runner` that scans the real file with `tabix -R`.

    The regions go through a temporary BED rather than the command line: a batch is tens of
    thousands of positions, well past any argument-length limit.
    """
    cadd_file = cadd_file or os.environ.get("CADD_FILE", DEFAULT_CADD_FILE)
    tabix_binary = tabix_binary or os.environ.get("TABIX_BIN") or shutil.which("tabix")
    if not tabix_binary:
        raise RuntimeError(
            "tabix was not found. Install it, or set TABIX_BIN to its path. It is needed to "
            "read CADD from the local whole-genome file."
        )
    waiver = os.environ.get("CADD_EXPECTED_BYTES")
    expected = None if waiver == "0" else (int(waiver) if waiver else CADD_V17_GRCH37_BYTES)
    verify_cadd_file(cadd_file, expected_bytes=expected)

    def run(regions):
        """The file's lines for these regions. Raises RuntimeError when tabix fails."""
        with tempfile.NamedTemporaryFile("w", suffix=".bed", delete=False) as bed:
            for chrom, start, end in regions:
                bed.write(f"{chrom}\t{start}\t{end}\n")
            bed_path = bed.name
        try:
            result = subprocess.run(
                [tabix_binary, "-R", bed_path, cadd_file],
                capture_output=True, text=True,
            )
            if result.returncode != 0:
                raise RuntimeError(f"tabix failed on {cadd_file}:\n{result.stderr[-2000:]}")
            return result.stdout.splitlines()
        finally:
            os.unlink(bed_path)

    return run


def vep_snv(entry: Mapping[str, Any] | None) -> Allele | None:
    """The genomic single-base substitution an Ensembl VEP response describes.

    Bystanders are annotated by HGVS: genomic notation for pre-mRNA guides, coding notation
    for mature-mRNA ones. Either way the response names the genomic allele in
    `seq_region_name`, `start` and `allele_string`, which is what the CADD file is keyed on,
    so one rule covers both. Anything that is not a single-base substitution has no row in
    the SNV file and gets None, which leaves the score blank rather than zero.
    """
    if not entry:
        return None
    ref, sep, alt = str(entry.get("allele_string") or "").partition("/")
    chrom, start = entry.get("seq_region_name"), entry.get("start")
    if not (sep and chrom and start and len(ref) == 1 and len(alt) == 1
            and ref in "ACGT" and alt in "ACGT"):
        return None
    # A coding HGVS on a minus-strand transcript comes back with `strand: -1` and the allele
    # in transcript orientation ("A/G"), while `start` is genomic. The file is keyed on the
    # genome's forward strand ("T/C"), so complement it, or every such bystander finds no row.
    if entry.get("strand") == -1:
        ref, alt = ref.translate(_COMPLEMENT), alt.translate(_COMPLEMENT)
    return normalise_chromosome(chrom), int(start), ref, alt


_COMPLEMENT = str.maketrans("ACGT", "TGCA")


def score_from_file(records: Sequence[MutableMapping[str, Any]],
                    alleles: Sequence[Allele | None], runner: Runner) -> int:
    """Set every record's `cadd_raw` and `cadd_phred` from the file, in one scan.

    `alleles[i]` belongs to `records[i]`. A record with no allele, or whose allele has no row,
    gets None for both, never a zero: a zero would read as "not deleterious" and fall below
    every CADD threshold. Returns how many records were scored.
    """
    if len(records) != len(alleles):
        raise ValueError(f"{len(records)} records but {len(alleles)} alleles")
    found = lookup_cadd([(i, *a) for i, a in enumerate(alleles) if a is not None], runner)
    for i, record in enumerate(records):
        scores = found.get(i)
        record["cadd_raw"] = scores["cadd_raw"] if scores else None
        record["cadd_phred"] = scores["cadd_phred"] if scores else None
    return len(found)
