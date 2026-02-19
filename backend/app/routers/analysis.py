"""
Analysis router — handles VCF upload + drug analysis requests.
"""
from __future__ import annotations
import uuid
from datetime import datetime
from typing import List

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse

from app.models.schemas import PharmaGuardResponse
from app.services.vcf_parser import parse_vcf
from app.services.pgx_engine import run_pgx_analysis
from app.services.llm_service import generate_explanation
from app.utils.knowledge_base import DRUG_GENE_MAP
from app.utils.logger import get_logger

logger = get_logger(__name__)
router = APIRouter()

SUPPORTED_DRUGS = list(DRUG_GENE_MAP.keys())
MAX_VCF_SIZE = 5 * 1024 * 1024  # 5 MB


@router.post("/analyze", response_model=PharmaGuardResponse)
async def analyze(
    vcf_file: UploadFile = File(..., description="VCF file (v4.2, max 5MB)"),
    drug: str = Form(..., description="Drug name (e.g., CODEINE, WARFARIN)"),
    patient_id: str = Form(None, description="Optional patient ID override"),
):
    """
    Upload a VCF file and drug name to receive a pharmacogenomic risk assessment.
    """
    # --- Validate file ---
    if not vcf_file.filename.endswith(".vcf"):
        raise HTTPException(status_code=400, detail="Only .vcf files are accepted.")

    content_bytes = await vcf_file.read()
    if len(content_bytes) > MAX_VCF_SIZE:
        raise HTTPException(status_code=413, detail="VCF file exceeds 5 MB limit.")

    try:
        content_str = content_bytes.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="VCF file must be UTF-8 encoded text.")

    # --- Validate drug ---
    drug_upper = drug.strip().upper()
    if drug_upper not in SUPPORTED_DRUGS:
        raise HTTPException(
            status_code=400,
            detail=f"Drug '{drug}' not supported. Supported: {SUPPORTED_DRUGS}",
        )

    logger.info(f"Analysis request — drug: {drug_upper}, file: {vcf_file.filename}")

    # --- Parse VCF ---
    vcf_result = parse_vcf(content_str, vcf_file.filename)

    # Override patient ID if provided
    if patient_id:
        vcf_result.patient_id = patient_id
    elif vcf_result.patient_id == "PATIENT_001":
        vcf_result.patient_id = f"PATIENT_{uuid.uuid4().hex[:6].upper()}"

    # --- PGx Engine ---
    try:
        risk_assessment, pgx_profile, clinical_rec, quality_metrics = run_pgx_analysis(
            vcf_result, drug_upper
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

    # --- LLM Explanation ---
    llm_explanation = await generate_explanation(
        drug_upper, pgx_profile, risk_assessment, clinical_rec
    )

    # --- Build response ---
    response = PharmaGuardResponse(
        patient_id=vcf_result.patient_id,
        drug=drug_upper,
        timestamp=datetime.utcnow().isoformat() + "Z",
        risk_assessment=risk_assessment,
        pharmacogenomic_profile=pgx_profile,
        clinical_recommendation=clinical_rec,
        llm_generated_explanation=llm_explanation,
        quality_metrics=quality_metrics,
    )

    logger.info(
        f"Analysis complete — patient: {response.patient_id}, "
        f"drug: {drug_upper}, risk: {risk_assessment.risk_label}"
    )

    return response


@router.post("/analyze/multi")
async def analyze_multi(
    vcf_file: UploadFile = File(...),
    drugs: str = Form(..., description="Comma-separated drug names"),
    patient_id: str = Form(None),
):
    """Analyze multiple drugs from a single VCF upload."""
    drug_list = [d.strip().upper() for d in drugs.split(",") if d.strip()]
    if not drug_list:
        raise HTTPException(status_code=400, detail="At least one drug must be specified.")

    if len(drug_list) > 6:
        raise HTTPException(status_code=400, detail="Maximum 6 drugs per request.")

    content_bytes = await vcf_file.read()
    content_str = content_bytes.decode("utf-8")
    vcf_result = parse_vcf(content_str, vcf_file.filename)

    if patient_id:
        vcf_result.patient_id = patient_id

    results = []
    for drug in drug_list:
        if drug not in SUPPORTED_DRUGS:
            results.append({"drug": drug, "error": f"Drug not supported"})
            continue
        try:
            risk_assessment, pgx_profile, clinical_rec, quality_metrics = run_pgx_analysis(
                vcf_result, drug
            )
            llm_explanation = await generate_explanation(drug, pgx_profile, risk_assessment, clinical_rec)
            response = PharmaGuardResponse(
                patient_id=vcf_result.patient_id,
                drug=drug,
                timestamp=datetime.utcnow().isoformat() + "Z",
                risk_assessment=risk_assessment,
                pharmacogenomic_profile=pgx_profile,
                clinical_recommendation=clinical_rec,
                llm_generated_explanation=llm_explanation,
                quality_metrics=quality_metrics,
            )
            results.append(response.model_dump())
        except Exception as e:
            results.append({"drug": drug, "error": str(e)})

    return {"patient_id": vcf_result.patient_id, "analyses": results}


@router.get("/drugs")
async def list_drugs():
    """List all supported drugs."""
    return {"supported_drugs": SUPPORTED_DRUGS}
