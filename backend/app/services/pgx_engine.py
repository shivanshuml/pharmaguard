"""
PharmaGuard PGx Engine
Translates parsed VCF variants into diplotypes, phenotypes, and risk assessments.
"""
from __future__ import annotations
from typing import Dict, List, Optional, Tuple

from app.services.vcf_parser import ParsedVariant, VCFParseResult
from app.models.schemas import (
    DetectedVariant, RiskAssessment, PharmacogenomicProfile,
    ClinicalRecommendation, DosingGuideline, QualityMetrics,
)
from app.utils.knowledge_base import (
    ALLELE_FUNCTION, DRUG_GENE_MAP, get_phenotype, CLINICAL_RECOMMENDATIONS
)
from app.utils.logger import get_logger

logger = get_logger(__name__)


def _build_diplotype(gene: str, variants: List[ParsedVariant]) -> Tuple[str, str, str]:
    """
    Returns (diplotype_str, allele1_func, allele2_func)
    from detected variants for a given gene.
    """
    gene_variants = [v for v in variants if v.gene == gene]

    if not gene_variants:
        return "*1/*1", "normal", "normal"  # assume wildtype

    # Group by zygosity
    hom_variants = [v for v in gene_variants if v.zygosity == "homozygous"]
    het_variants = [v for v in gene_variants if v.zygosity == "heterozygous"]

    alleles = []
    for v in hom_variants:
        alleles.append(v.star_allele)
        alleles.append(v.star_allele)
    for v in het_variants:
        alleles.append(v.star_allele)

    if not alleles:
        return "*1/*1", "normal", "normal"
    elif len(alleles) == 1:
        alleles = [alleles[0], "*1"]
    elif len(alleles) > 2:
        alleles = alleles[:2]  # take most impactful

    a1, a2 = alleles[0], alleles[1]
    func1 = ALLELE_FUNCTION.get(gene, {}).get(a1, "normal")
    func2 = ALLELE_FUNCTION.get(gene, {}).get(a2, "normal")
    return f"{a1}/{a2}", func1, func2


def _get_risk(drug: str, phenotype: str, drug_info: dict) -> Tuple[str, str, float, str]:
    """Return (risk_label, severity, confidence, rationale)"""
    rules = drug_info.get("risk_rules", {})
    if phenotype in rules:
        risk_label, severity, confidence, rationale = rules[phenotype]
    else:
        # Default fallback
        risk_label, severity, confidence, rationale = (
            "Unknown", "low", 0.50,
            f"No specific rule for {phenotype} phenotype with {drug}."
        )
    return risk_label, severity, confidence, rationale


def _get_alternatives(drug: str, risk_label: str) -> List[str]:
    alternatives_map = {
        "CODEINE": ["morphine", "hydromorphone", "oxycodone"],
        "CLOPIDOGREL": ["prasugrel", "ticagrelor"],
        "WARFARIN": ["rivaroxaban", "apixaban", "dabigatran"],
        "SIMVASTATIN": ["pravastatin", "rosuvastatin", "fluvastatin"],
        "AZATHIOPRINE": ["mycophenolate mofetil", "methotrexate"],
        "FLUOROURACIL": ["capecitabine (with DPYD testing)", "raltitrexed"],
    }
    if risk_label in ("Ineffective", "Toxic"):
        return alternatives_map.get(drug.upper(), [])
    return []


def _get_monitoring(drug: str, phenotype: str) -> List[str]:
    monitoring_map = {
        "WARFARIN": ["INR every 3-5 days initially", "Weekly INR until stable", "Monthly INR when stable"],
        "SIMVASTATIN": ["CK levels at baseline and if myopathy symptoms", "LFTs every 3 months"],
        "AZATHIOPRINE": ["CBC weekly for first month", "LFTs monthly", "Thiopurine metabolite levels"],
        "FLUOROURACIL": ["CBC with differential", "Renal/hepatic function", "Mucositis assessment"],
        "CODEINE": ["Pain scores", "Respiratory rate", "Sedation level"],
        "CLOPIDOGREL": ["Platelet function testing", "Major adverse cardiac events"],
    }
    return monitoring_map.get(drug.upper(), ["Standard clinical monitoring"])


def run_pgx_analysis(
    vcf_result: VCFParseResult,
    drug: str,
) -> Tuple[RiskAssessment, PharmacogenomicProfile, ClinicalRecommendation, QualityMetrics]:
    """Core PGx analysis pipeline."""
    drug_upper = drug.upper()
    drug_info = DRUG_GENE_MAP.get(drug_upper)

    if not drug_info:
        raise ValueError(f"Drug '{drug}' not supported. Supported: {list(DRUG_GENE_MAP.keys())}")

    primary_gene = drug_info["primary_gene"]
    diplotype, func1, func2 = _build_diplotype(primary_gene, vcf_result.variants)
    phenotype = get_phenotype(primary_gene, func1, func2)

    logger.info(f"Drug: {drug_upper} | Gene: {primary_gene} | Diplotype: {diplotype} | Phenotype: {phenotype}")

    risk_label, severity, confidence, rationale = _get_risk(drug_upper, phenotype, drug_info)

    # Build detected variants list for the primary gene
    gene_variants = [v for v in vcf_result.variants if v.gene == primary_gene]
    detected_variants = [
        DetectedVariant(
            rsid=v.rsid,
            gene=v.gene,
            star_allele=v.star_allele,
            genotype=v.genotype,
            functional_impact=v.functional_impact,
            chromosome=v.chrom,
            position=v.pos,
        )
        for v in gene_variants
    ]

    # Fallback: if no variants detected, show wildtype
    if not detected_variants:
        detected_variants = []

    risk_assessment = RiskAssessment(
        risk_label=risk_label,
        confidence_score=round(confidence, 3),
        severity=severity,
    )

    pgx_profile = PharmacogenomicProfile(
        primary_gene=primary_gene,
        diplotype=diplotype,
        phenotype=phenotype,
        detected_variants=detected_variants,
    )

    # Clinical recommendation
    custom_rec = CLINICAL_RECOMMENDATIONS.get((drug_upper, phenotype))
    action = custom_rec or f"Consult clinical pharmacist for {drug_upper} dosing in {phenotype} patients."

    cpic_level_map = {
        "critical": "CPIC Level A — Strong",
        "high": "CPIC Level A — Strong",
        "moderate": "CPIC Level B — Moderate",
        "low": "CPIC Level B — Moderate",
        "none": "CPIC Level A — Standard Dosing",
    }

    dosing_guideline = DosingGuideline(
        recommendation=action,
        dose_adjustment=None if risk_label == "Safe" else f"See CPIC guideline for {phenotype} {drug_upper}",
        cpic_level=cpic_level_map.get(severity, "CPIC Level B"),
        cpic_url=drug_info.get("cpic_url", "https://cpicpgx.org"),
    )

    clinical_rec = ClinicalRecommendation(
        action=action,
        rationale=rationale,
        dosing_guideline=dosing_guideline,
        alternative_drugs=_get_alternatives(drug_upper, risk_label),
        monitoring_parameters=_get_monitoring(drug_upper, phenotype),
    )

    # Quality metrics
    all_genes = list({v.gene for v in vcf_result.variants})
    annotation_completeness = min(1.0, len(detected_variants) / max(1, len(vcf_result.variants) + 1))

    quality_metrics = QualityMetrics(
        vcf_parsing_success=vcf_result.success,
        variants_detected=len(vcf_result.variants),
        genes_analyzed=all_genes if all_genes else [primary_gene],
        annotation_completeness=round(annotation_completeness, 3),
        warnings=vcf_result.warnings,
    )

    return risk_assessment, pgx_profile, clinical_rec, quality_metrics
