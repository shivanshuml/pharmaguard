"""
PharmaGuard Pydantic schemas — output must match exact hackathon spec.
"""
from __future__ import annotations
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class DetectedVariant(BaseModel):
    rsid: str
    gene: str
    star_allele: str
    genotype: str
    functional_impact: str
    chromosome: Optional[str] = None
    position: Optional[int] = None


class RiskAssessment(BaseModel):
    risk_label: str  # Safe | Adjust Dosage | Toxic | Ineffective | Unknown
    confidence_score: float = Field(ge=0.0, le=1.0)
    severity: str  # none | low | moderate | high | critical


class PharmacogenomicProfile(BaseModel):
    primary_gene: str
    diplotype: str
    phenotype: str  # PM | IM | NM | RM | URM | Unknown
    detected_variants: List[DetectedVariant]


class DosingGuideline(BaseModel):
    recommendation: str
    dose_adjustment: Optional[str] = None
    cpic_level: str
    cpic_url: str


class ClinicalRecommendation(BaseModel):
    action: str
    rationale: str
    dosing_guideline: DosingGuideline
    alternative_drugs: List[str] = []
    monitoring_parameters: List[str] = []


class LLMExplanation(BaseModel):
    summary: str
    biological_mechanism: str
    variant_impact: str
    clinical_significance: str
    patient_friendly_explanation: str


class QualityMetrics(BaseModel):
    vcf_parsing_success: bool
    variants_detected: int
    genes_analyzed: List[str]
    annotation_completeness: float = Field(ge=0.0, le=1.0)
    warnings: List[str] = []


class PharmaGuardResponse(BaseModel):
    patient_id: str
    drug: str
    timestamp: str  # ISO8601
    risk_assessment: RiskAssessment
    pharmacogenomic_profile: PharmacogenomicProfile
    clinical_recommendation: ClinicalRecommendation
    llm_generated_explanation: LLMExplanation
    quality_metrics: QualityMetrics


class AnalysisRequest(BaseModel):
    patient_id: Optional[str] = None
    drug: str
