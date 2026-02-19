"""
PharmaGuard Knowledge Base
CPIC-aligned pharmacogenomic data for supported genes and drugs
"""

# Gene → Star allele → functional status
ALLELE_FUNCTION = {
    "CYP2D6": {
        "*1": "normal",
        "*2": "normal",
        "*3": "no_function",
        "*4": "no_function",
        "*5": "no_function",
        "*6": "no_function",
        "*9": "decreased",
        "*10": "decreased",
        "*17": "decreased",
        "*29": "decreased",
        "*41": "decreased",
        "*1xN": "increased",
        "*2xN": "increased",
    },
    "CYP2C19": {
        "*1": "normal",
        "*2": "no_function",
        "*3": "no_function",
        "*17": "increased",
    },
    "CYP2C9": {
        "*1": "normal",
        "*2": "decreased",
        "*3": "no_function",
        "*5": "no_function",
        "*6": "no_function",
    },
    "SLCO1B1": {
        "*1a": "normal",
        "*1b": "normal",
        "*5": "decreased",
        "*15": "decreased",
        "*17": "decreased",
    },
    "TPMT": {
        "*1": "normal",
        "*2": "no_function",
        "*3A": "no_function",
        "*3B": "no_function",
        "*3C": "no_function",
        "*4": "no_function",
    },
    "DPYD": {
        "*1": "normal",
        "*2A": "no_function",
        "*13": "no_function",
        "rs67376798": "decreased",
        "HapB3": "decreased",
    },
}

# Diplotype → phenotype mapping per gene
def get_phenotype(gene: str, allele1_func: str, allele2_func: str) -> str:
    func_scores = {"no_function": 0, "decreased": 0.5, "normal": 1, "increased": 2}
    score = func_scores.get(allele1_func, 1) + func_scores.get(allele2_func, 1)

    if gene in ("CYP2D6", "CYP2C19", "CYP2C9"):
        if score == 0:
            return "PM"   # Poor Metabolizer
        elif score <= 1:
            return "IM"   # Intermediate Metabolizer
        elif score <= 2:
            return "NM"   # Normal Metabolizer
        elif score <= 3:
            return "RM"   # Rapid Metabolizer
        else:
            return "URM"  # Ultrarapid Metabolizer
    elif gene == "SLCO1B1":
        if score < 1:
            return "Decreased Function"
        else:
            return "Normal Function"
    elif gene in ("TPMT", "DPYD"):
        if score == 0:
            return "Poor Metabolizer"
        elif score < 2:
            return "Intermediate Metabolizer"
        else:
            return "Normal Metabolizer"
    return "Unknown"

# Drug → primary gene mapping + risk logic
DRUG_GENE_MAP = {
    "CODEINE": {
        "primary_gene": "CYP2D6",
        "secondary_genes": [],
        "risk_rules": {
            "URM": ("Toxic", "critical", 0.95, "Ultrarapid metabolism → morphine toxicity risk"),
            "PM": ("Ineffective", "moderate", 0.90, "Poor metabolism → no analgesia"),
            "IM": ("Adjust Dosage", "low", 0.80, "Reduced metabolism → monitor carefully"),
            "NM": ("Safe", "none", 0.95, "Normal metabolism → standard dosing"),
            "RM": ("Adjust Dosage", "moderate", 0.85, "Rapid metabolism → monitor for toxicity"),
        },
        "cpic_url": "https://cpicpgx.org/guidelines/cpic-guideline-for-codeine/",
        "mechanism": "CYP2D6 converts codeine to morphine (active opioid). URM individuals produce excess morphine; PM individuals produce none.",
    },
    "WARFARIN": {
        "primary_gene": "CYP2C9",
        "secondary_genes": ["VKORC1"],
        "risk_rules": {
            "PM": ("Adjust Dosage", "high", 0.92, "Reduced warfarin clearance → bleeding risk"),
            "IM": ("Adjust Dosage", "moderate", 0.85, "Slower clearance → reduce initial dose"),
            "NM": ("Safe", "none", 0.93, "Normal clearance → standard dosing"),
            "URM": ("Adjust Dosage", "low", 0.80, "Faster clearance → may need higher dose"),
        },
        "cpic_url": "https://cpicpgx.org/guidelines/cpic-guideline-for-warfarin/",
        "mechanism": "CYP2C9 metabolizes warfarin's S-enantiomer. Reduced function increases warfarin exposure and bleeding risk.",
    },
    "CLOPIDOGREL": {
        "primary_gene": "CYP2C19",
        "secondary_genes": [],
        "risk_rules": {
            "PM": ("Ineffective", "high", 0.94, "No conversion to active metabolite → no antiplatelet effect"),
            "IM": ("Adjust Dosage", "moderate", 0.88, "Reduced activation → consider alternative"),
            "NM": ("Safe", "none", 0.93, "Normal activation → standard dosing"),
            "RM": ("Safe", "none", 0.90, "Enhanced activation → standard dosing"),
            "URM": ("Safe", "none", 0.90, "Enhanced activation → standard dosing"),
        },
        "cpic_url": "https://cpicpgx.org/guidelines/cpic-guideline-for-clopidogrel/",
        "mechanism": "CYP2C19 activates clopidogrel prodrug. PM patients cannot form active metabolite, negating antiplatelet benefit.",
    },
    "SIMVASTATIN": {
        "primary_gene": "SLCO1B1",
        "secondary_genes": [],
        "risk_rules": {
            "Decreased Function": ("Adjust Dosage", "high", 0.91, "Reduced hepatic uptake → myopathy risk"),
            "Normal Function": ("Safe", "none", 0.94, "Normal hepatic uptake → standard dosing"),
        },
        "cpic_url": "https://cpicpgx.org/guidelines/cpic-guideline-for-simvastatin-and-slco1b1/",
        "mechanism": "SLCO1B1 mediates hepatic uptake of simvastatin. Reduced function increases plasma exposure and myopathy risk.",
    },
    "AZATHIOPRINE": {
        "primary_gene": "TPMT",
        "secondary_genes": ["NUDT15"],
        "risk_rules": {
            "Poor Metabolizer": ("Toxic", "critical", 0.96, "Minimal TPMT activity → severe myelosuppression"),
            "Intermediate Metabolizer": ("Adjust Dosage", "high", 0.90, "Reduced TPMT → dose reduction required"),
            "Normal Metabolizer": ("Safe", "none", 0.95, "Normal TPMT → standard dosing"),
        },
        "cpic_url": "https://cpicpgx.org/guidelines/cpic-guideline-for-azathioprine/",
        "mechanism": "TPMT inactivates thiopurines. Deficient patients accumulate toxic thioguanine nucleotides causing myelosuppression.",
    },
    "FLUOROURACIL": {
        "primary_gene": "DPYD",
        "secondary_genes": [],
        "risk_rules": {
            "Poor Metabolizer": ("Toxic", "critical", 0.97, "No DPD activity → severe 5-FU toxicity"),
            "Intermediate Metabolizer": ("Adjust Dosage", "high", 0.91, "Reduced DPD → dose reduction recommended"),
            "Normal Metabolizer": ("Safe", "none", 0.95, "Normal DPD → standard dosing"),
        },
        "cpic_url": "https://cpicpgx.org/guidelines/cpic-guideline-for-fluoropyrimidines-and-dpyd/",
        "mechanism": "DPYD degrades >85% of administered fluorouracil. Deficient patients cannot clear 5-FU, leading to life-threatening toxicity.",
    },
}

# rsID → allele info for VCF parsing
RSID_ALLELE_MAP = {
    # CYP2D6
    "rs3892097": {"gene": "CYP2D6", "star": "*4", "alt_allele": "T"},
    "rs35742686": {"gene": "CYP2D6", "star": "*3", "alt_allele": "del"},
    "rs5030655": {"gene": "CYP2D6", "star": "*6", "alt_allele": "del"},
    "rs1065852": {"gene": "CYP2D6", "star": "*10", "alt_allele": "T"},
    "rs28371706": {"gene": "CYP2D6", "star": "*41", "alt_allele": "T"},
    # CYP2C19
    "rs4244285": {"gene": "CYP2C19", "star": "*2", "alt_allele": "A"},
    "rs4986893": {"gene": "CYP2C19", "star": "*3", "alt_allele": "A"},
    "rs12248560": {"gene": "CYP2C19", "star": "*17", "alt_allele": "T"},
    # CYP2C9
    "rs1799853": {"gene": "CYP2C9", "star": "*2", "alt_allele": "T"},
    "rs1057910": {"gene": "CYP2C9", "star": "*3", "alt_allele": "C"},
    # SLCO1B1
    "rs4149056": {"gene": "SLCO1B1", "star": "*5", "alt_allele": "C"},
    "rs2306283": {"gene": "SLCO1B1", "star": "*1b", "alt_allele": "G"},
    # TPMT
    "rs1800462": {"gene": "TPMT", "star": "*2", "alt_allele": "C"},
    "rs1800460": {"gene": "TPMT", "star": "*3B", "alt_allele": "T"},
    "rs1142345": {"gene": "TPMT", "star": "*3C", "alt_allele": "C"},
    # DPYD
    "rs3918290": {"gene": "DPYD", "star": "*2A", "alt_allele": "T"},
    "rs55886062": {"gene": "DPYD", "star": "*13", "alt_allele": "A"},
    "rs67376798": {"gene": "DPYD", "star": "HapB3", "alt_allele": "A"},
}

CLINICAL_RECOMMENDATIONS = {
    ("CODEINE", "PM"): "AVOID codeine. No analgesia will occur due to lack of CYP2D6-mediated conversion to morphine. Use non-opioid analgesics or opioids not metabolized by CYP2D6 (e.g., morphine, hydromorphone).",
    ("CODEINE", "URM"): "CONTRAINDICATED. Risk of life-threatening morphine toxicity. Use non-opioid analgesics.",
    ("CODEINE", "IM"): "Use with caution. Consider 25-50% dose reduction. Monitor for inadequate pain relief.",
    ("CODEINE", "NM"): "Standard dosing per label. Monitor as clinically indicated.",
    ("WARFARIN", "PM"): "Reduce initial dose by 25-50%. Increase INR monitoring frequency. Target standard INR range.",
    ("WARFARIN", "IM"): "Reduce initial dose by 10-25%. Standard INR monitoring schedule.",
    ("WARFARIN", "NM"): "Standard dosing per label. Routine INR monitoring.",
    ("CLOPIDOGREL", "PM"): "AVOID clopidogrel. Consider prasugrel or ticagrelor as alternatives (check bleeding risk).",
    ("CLOPIDOGREL", "IM"): "Consider alternative antiplatelet agent. If clopidogrel used, monitor platelet function.",
    ("SIMVASTATIN", "Decreased Function"): "Avoid simvastatin >20 mg/day. Consider alternative statins (pravastatin, rosuvastatin).",
    ("AZATHIOPRINE", "Poor Metabolizer"): "CONTRAINDICATED at standard doses. Reduce to 10% of standard dose or use non-thiopurine alternative.",
    ("AZATHIOPRINE", "Intermediate Metabolizer"): "Reduce dose to 30-70% of standard. Monitor CBC weekly for first month.",
    ("FLUOROURACIL", "Poor Metabolizer"): "CONTRAINDICATED at standard doses. Reduce by 50-85% or use alternative.",
    ("FLUOROURACIL", "Intermediate Metabolizer"): "Reduce starting dose by 25-50%. Increase toxicity monitoring.",
}
