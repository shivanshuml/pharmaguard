"""
LLM Service — generates clinical explanations using Claude API.
Falls back to rule-based explanations if API key is not configured.
"""
from __future__ import annotations
import os
import json
import re
from typing import Optional

from app.models.schemas import (
    LLMExplanation, PharmacogenomicProfile, RiskAssessment, ClinicalRecommendation
)
from app.utils.knowledge_base import DRUG_GENE_MAP
from app.utils.logger import get_logger

logger = get_logger(__name__)


def _build_prompt(
    drug: str,
    pgx_profile: PharmacogenomicProfile,
    risk_assessment: RiskAssessment,
    clinical_rec: ClinicalRecommendation,
) -> str:
    variants_text = "\n".join([
        f"  - {v.rsid}: {v.gene} {v.star_allele} ({v.genotype}) — {v.functional_impact} function"
        for v in pgx_profile.detected_variants
    ]) or "  - No pharmacogenomic variants detected (assumed wildtype)"

    drug_info = DRUG_GENE_MAP.get(drug.upper(), {})
    mechanism = drug_info.get("mechanism", "")

    return f"""You are a clinical pharmacogenomics specialist. Generate a structured explanation for a patient's pharmacogenomic report.

Drug: {drug}
Primary Gene: {pgx_profile.primary_gene}
Diplotype: {pgx_profile.diplotype}
Phenotype: {pgx_profile.phenotype}
Risk Assessment: {risk_assessment.risk_label} (severity: {risk_assessment.severity}, confidence: {risk_assessment.confidence_score})
Clinical Action: {clinical_rec.action}

Detected Variants:
{variants_text}

Known Mechanism: {mechanism}

Respond ONLY with valid JSON (no markdown, no explanation outside JSON) matching this exact schema:
{{
  "summary": "2-3 sentence clinical summary mentioning the specific diplotype, phenotype, and risk",
  "biological_mechanism": "Explanation of how {pgx_profile.primary_gene} affects {drug} metabolism/action, citing specific variants",
  "variant_impact": "Specific impact of each detected variant on enzyme/transporter function",
  "clinical_significance": "Clinical implications — what this means for prescribing decisions",
  "patient_friendly_explanation": "Plain language explanation (8th grade reading level) of what this means for the patient"
}}"""


def _rule_based_explanation(
    drug: str,
    pgx_profile: PharmacogenomicProfile,
    risk_assessment: RiskAssessment,
    clinical_rec: ClinicalRecommendation,
) -> LLMExplanation:
    """Fallback explanation when LLM is unavailable."""
    drug_info = DRUG_GENE_MAP.get(drug.upper(), {})
    mechanism = drug_info.get("mechanism", f"{pgx_profile.primary_gene} affects {drug} metabolism.")

    variants_str = ", ".join([
        f"{v.rsid} ({v.star_allele})"
        for v in pgx_profile.detected_variants
    ]) or "no known variants (wildtype assumed)"

    summary = (
        f"This patient carries the {pgx_profile.diplotype} diplotype for {pgx_profile.primary_gene}, "
        f"resulting in {pgx_profile.phenotype} (Poor/Intermediate/Normal/Rapid Metabolizer) status. "
        f"Risk classification for {drug}: {risk_assessment.risk_label} "
        f"(confidence: {risk_assessment.confidence_score:.0%})."
    )

    variant_impact = (
        f"Detected variants: {variants_str}. "
        f"These alleles result in {pgx_profile.phenotype} enzymatic activity, "
        f"directly affecting {drug} pharmacokinetics."
    )

    clinical_sig = (
        f"Risk level: {risk_assessment.risk_label} (severity: {risk_assessment.severity}). "
        f"Recommended action: {clinical_rec.action}"
    )

    patient_friendly = (
        f"Your DNA test shows that your body processes {drug} differently than average. "
        f"Specifically, you have genetic variants in {pgx_profile.primary_gene} that affect "
        f"how your body handles this medicine. This means: {clinical_rec.action}"
    )

    return LLMExplanation(
        summary=summary,
        biological_mechanism=mechanism,
        variant_impact=variant_impact,
        clinical_significance=clinical_sig,
        patient_friendly_explanation=patient_friendly,
    )


async def generate_explanation(
    drug: str,
    pgx_profile: PharmacogenomicProfile,
    risk_assessment: RiskAssessment,
    clinical_rec: ClinicalRecommendation,
) -> LLMExplanation:
    """
    Generate LLM-powered clinical explanation.
    Uses Anthropic Claude if ANTHROPIC_API_KEY is set, else rule-based fallback.
    """
    api_key = os.environ.get("ANTHROPIC_API_KEY")

    if not api_key:
        logger.warning("ANTHROPIC_API_KEY not set — using rule-based explanation fallback.")
        return _rule_based_explanation(drug, pgx_profile, risk_assessment, clinical_rec)

    try:
        import anthropic
        client = anthropic.AsyncAnthropic(api_key=api_key)
        prompt = _build_prompt(drug, pgx_profile, risk_assessment, clinical_rec)

        message = await client.messages.create(
            model="claude-3-haiku-20240307",
            max_tokens=1024,
            messages=[{"role": "user", "content": prompt}],
        )

        raw = message.content[0].text.strip()

        # Strip markdown code fences if present
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)

        data = json.loads(raw)

        return LLMExplanation(
            summary=data.get("summary", ""),
            biological_mechanism=data.get("biological_mechanism", ""),
            variant_impact=data.get("variant_impact", ""),
            clinical_significance=data.get("clinical_significance", ""),
            patient_friendly_explanation=data.get("patient_friendly_explanation", ""),
        )

    except Exception as e:
        logger.error(f"LLM generation failed: {e}. Falling back to rule-based.")
        return _rule_based_explanation(drug, pgx_profile, risk_assessment, clinical_rec)
