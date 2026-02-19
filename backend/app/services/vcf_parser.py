"""
VCF Parser Service
Parses VCF v4.2 files and extracts pharmacogenomic variants.
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from app.utils.knowledge_base import RSID_ALLELE_MAP
from app.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class ParsedVariant:
    chrom: str
    pos: int
    rsid: str
    ref: str
    alt: str
    genotype: str  # e.g., "0/1", "1/1"
    gene: str
    star_allele: str
    functional_impact: str = "Unknown"
    zygosity: str = "heterozygous"


@dataclass
class VCFParseResult:
    patient_id: str
    variants: List[ParsedVariant] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    success: bool = True
    raw_header_info: Dict = field(default_factory=dict)


def _parse_genotype(gt_string: str) -> Tuple[int, int]:
    """Return (allele1, allele2) integers from GT field."""
    sep = "/" if "/" in gt_string else "|"
    parts = gt_string.split(sep)
    try:
        return int(parts[0]), int(parts[1])
    except (ValueError, IndexError):
        return 0, 0


def _infer_functional_impact(gene: str, star: str) -> str:
    from app.utils.knowledge_base import ALLELE_FUNCTION
    return ALLELE_FUNCTION.get(gene, {}).get(star, "Unknown")


def _extract_info_field(info_str: str, key: str) -> Optional[str]:
    pattern = rf"(?:^|;){re.escape(key)}=([^;]+)"
    m = re.search(pattern, info_str)
    return m.group(1) if m else None


def parse_vcf(content: str, filename: str = "uploaded.vcf") -> VCFParseResult:
    """
    Parse a VCF file string and return structured variant data.
    Supports standard VCF v4.2 with INFO tags: GENE, STAR, RS
    """
    lines = content.splitlines()
    result = VCFParseResult(patient_id="PATIENT_001")
    warnings = []

    # Validate file format
    if not lines or not lines[0].startswith("##fileformat=VCF"):
        warnings.append("Missing VCF fileformat header; attempting to parse anyway.")

    header_line: Optional[str] = None
    sample_name: Optional[str] = None

    for line in lines:
        line = line.strip()
        if not line:
            continue

        if line.startswith("##"):
            # Meta-information line
            if "fileformat" in line:
                result.raw_header_info["fileformat"] = line.split("=", 1)[1]
            continue

        if line.startswith("#CHROM"):
            header_line = line
            cols = line.split("\t")
            if len(cols) > 9:
                sample_name = cols[9]
                # Try to extract patient ID from sample name
                if sample_name and sample_name.startswith("PATIENT"):
                    result.patient_id = sample_name
            continue

        # Data line
        cols = line.split("\t")
        if len(cols) < 8:
            warnings.append(f"Skipping malformed line: {line[:50]}")
            continue

        chrom = cols[0].replace("chr", "")
        try:
            pos = int(cols[1])
        except ValueError:
            warnings.append(f"Invalid POS value at line: {line[:50]}")
            continue

        vcf_id = cols[2]  # may be rsID or '.'
        ref = cols[3]
        alt = cols[4]
        info = cols[7] if len(cols) > 7 else ""
        fmt = cols[8] if len(cols) > 8 else ""
        sample = cols[9] if len(cols) > 9 else ""

        # Extract genotype
        gt = "0/0"
        if fmt and sample:
            fmt_keys = fmt.split(":")
            smp_vals = sample.split(":")
            if "GT" in fmt_keys:
                gt_idx = fmt_keys.index("GT")
                if gt_idx < len(smp_vals):
                    gt = smp_vals[gt_idx]

        a1, a2 = _parse_genotype(gt)

        # Skip homozygous reference (no variant)
        if a1 == 0 and a2 == 0:
            continue

        # Extract gene/star/rsid from INFO tags or ID column
        gene_info = _extract_info_field(info, "GENE")
        star_info = _extract_info_field(info, "STAR")
        rs_info = _extract_info_field(info, "RS") or (vcf_id if vcf_id.startswith("rs") else None)

        # Also check if vcf_id is an rsID we know
        rsid = rs_info or vcf_id
        if not rsid or rsid == ".":
            warnings.append(f"No rsID at position {chrom}:{pos}, skipping.")
            continue

        # Look up in knowledge base
        kb_entry = RSID_ALLELE_MAP.get(rsid, {})
        gene = gene_info or kb_entry.get("gene")
        star = star_info or kb_entry.get("star")

        if not gene or not star:
            warnings.append(f"rsID {rsid} not in PGx knowledge base; skipping.")
            continue

        func = _infer_functional_impact(gene, star)
        zygosity = "homozygous" if a1 == a2 and a1 != 0 else "heterozygous"

        variant = ParsedVariant(
            chrom=f"chr{chrom}",
            pos=pos,
            rsid=rsid,
            ref=ref,
            alt=alt,
            genotype=gt,
            gene=gene,
            star_allele=star,
            functional_impact=func,
            zygosity=zygosity,
        )
        result.variants.append(variant)
        logger.info(f"Detected variant: {rsid} ({gene} {star}) - {zygosity}")

    result.warnings = warnings
    result.success = True

    if not result.variants:
        warnings.append("No pharmacogenomic variants detected in provided VCF.")

    logger.info(
        f"VCF parsing complete: {len(result.variants)} variants found, "
        f"{len(warnings)} warnings."
    )
    return result
