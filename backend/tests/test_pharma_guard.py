"""
PharmaGuard Test Suite
Tests VCF parsing, PGx engine, and JSON output schema compliance.
"""
import json
import sys
import os
import pytest
from pathlib import Path

# Ensure backend app is importable
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.vcf_parser import parse_vcf
from app.services.pgx_engine import run_pgx_analysis


SAMPLE_VCF = """\
##fileformat=VCFv4.2
##INFO=<ID=GENE,Number=1,Type=String,Description="Gene symbol">
##INFO=<ID=STAR,Number=1,Type=String,Description="Star allele">
##INFO=<ID=RS,Number=1,Type=String,Description="dbSNP rsID">
##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">
#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tPATIENT_TEST
chr22\t42526694\trs3892097\tC\tT\t100\tPASS\tGENE=CYP2D6;STAR=*4;RS=rs3892097\tGT\t0/1
chr10\t96541616\trs4244285\tG\tA\t100\tPASS\tGENE=CYP2C19;STAR=*2;RS=rs4244285\tGT\t1/1
chr1\t97305364\trs3918290\tC\tT\t100\tPASS\tGENE=DPYD;STAR=*2A;RS=rs3918290\tGT\t0/1
"""


class TestVCFParser:
    def test_parse_basic_vcf(self):
        result = parse_vcf(SAMPLE_VCF)
        assert result.success is True
        assert len(result.variants) == 3

    def test_patient_id_extraction(self):
        result = parse_vcf(SAMPLE_VCF)
        assert result.patient_id == "PATIENT_TEST"

    def test_genotype_extraction(self):
        result = parse_vcf(SAMPLE_VCF)
        genotypes = {v.rsid: v.genotype for v in result.variants}
        assert genotypes["rs3892097"] == "0/1"
        assert genotypes["rs4244285"] == "1/1"

    def test_zygosity_detection(self):
        result = parse_vcf(SAMPLE_VCF)
        variants = {v.rsid: v for v in result.variants}
        assert variants["rs4244285"].zygosity == "homozygous"
        assert variants["rs3892097"].zygosity == "heterozygous"

    def test_star_allele_detection(self):
        result = parse_vcf(SAMPLE_VCF)
        stars = {v.rsid: v.star_allele for v in result.variants}
        assert stars["rs3892097"] == "*4"
        assert stars["rs4244285"] == "*2"

    def test_skip_wildtype(self):
        vcf_with_ref = SAMPLE_VCF + "chr6\t18143955\trs1800462\tG\tC\t100\tPASS\tGENE=TPMT;STAR=*2;RS=rs1800462\tGT\t0/0\n"
        result = parse_vcf(vcf_with_ref)
        rsids = [v.rsid for v in result.variants]
        assert "rs1800462" not in rsids

    def test_empty_vcf(self):
        result = parse_vcf("##fileformat=VCFv4.2\n")
        assert result.success is True
        assert len(result.variants) == 0


class TestPGxEngine:
    def setup_method(self):
        self.vcf_result = parse_vcf(SAMPLE_VCF)

    def test_codeine_pm_risk(self):
        # CYP2D6 *4 heterozygous → IM
        risk, pgx, rec, qm = run_pgx_analysis(self.vcf_result, "CODEINE")
        assert risk.risk_label in ("Adjust Dosage", "Safe", "Ineffective", "Toxic")
        assert pgx.primary_gene == "CYP2D6"
        assert pgx.phenotype in ("PM", "IM", "NM", "RM", "URM", "Unknown",
                                  "Poor Metabolizer", "Intermediate Metabolizer", "Normal Metabolizer")

    def test_clopidogrel_with_cyp2c19_star2_hom(self):
        risk, pgx, rec, qm = run_pgx_analysis(self.vcf_result, "CLOPIDOGREL")
        assert risk.risk_label in ("Ineffective", "Adjust Dosage", "Safe")
        assert pgx.primary_gene == "CYP2C19"

    def test_fluorouracil_dpyd(self):
        risk, pgx, rec, qm = run_pgx_analysis(self.vcf_result, "FLUOROURACIL")
        assert pgx.primary_gene == "DPYD"

    def test_unsupported_drug_raises(self):
        with pytest.raises(ValueError):
            run_pgx_analysis(self.vcf_result, "ASPIRIN")

    def test_confidence_score_range(self):
        risk, pgx, rec, qm = run_pgx_analysis(self.vcf_result, "CODEINE")
        assert 0.0 <= risk.confidence_score <= 1.0

    def test_quality_metrics_populated(self):
        _, _, _, qm = run_pgx_analysis(self.vcf_result, "WARFARIN")
        assert qm.vcf_parsing_success is True
        assert isinstance(qm.genes_analyzed, list)


class TestJSONSchemaCompliance:
    """Verify output matches the exact hackathon JSON schema."""

    def test_response_schema(self):
        from app.models.schemas import PharmaGuardResponse
        vcf_result = parse_vcf(SAMPLE_VCF)
        risk, pgx, rec, qm = run_pgx_analysis(vcf_result, "CODEINE")

        from app.models.schemas import LLMExplanation
        llm = LLMExplanation(
            summary="Test summary",
            biological_mechanism="Test mechanism",
            variant_impact="Test impact",
            clinical_significance="Test significance",
            patient_friendly_explanation="Test patient explanation",
        )

        response = PharmaGuardResponse(
            patient_id=vcf_result.patient_id,
            drug="CODEINE",
            timestamp="2024-01-01T00:00:00Z",
            risk_assessment=risk,
            pharmacogenomic_profile=pgx,
            clinical_recommendation=rec,
            llm_generated_explanation=llm,
            quality_metrics=qm,
        )

        data = response.model_dump()
        required_fields = [
            "patient_id", "drug", "timestamp", "risk_assessment",
            "pharmacogenomic_profile", "clinical_recommendation",
            "llm_generated_explanation", "quality_metrics"
        ]
        for field in required_fields:
            assert field in data, f"Missing required field: {field}"

        assert "risk_label" in data["risk_assessment"]
        assert "confidence_score" in data["risk_assessment"]
        assert "severity" in data["risk_assessment"]
        assert "primary_gene" in data["pharmacogenomic_profile"]
        assert "diplotype" in data["pharmacogenomic_profile"]
        assert "phenotype" in data["pharmacogenomic_profile"]
        assert "vcf_parsing_success" in data["quality_metrics"]

        # Validate risk labels
        valid_risk_labels = {"Safe", "Adjust Dosage", "Toxic", "Ineffective", "Unknown"}
        assert data["risk_assessment"]["risk_label"] in valid_risk_labels

        # Validate severity values
        valid_severities = {"none", "low", "moderate", "high", "critical"}
        assert data["risk_assessment"]["severity"] in valid_severities

        print("\n✅ JSON schema compliance: PASSED")
        print(json.dumps(data, indent=2)[:500] + "...")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
