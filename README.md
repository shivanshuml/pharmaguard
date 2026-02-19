# 🧬 PharmaGuard — Pharmacogenomic Risk Prediction System

> **RIFT 2026 Hackathon · HealthTech / Explainable AI Track**

**Live Demo:** `https://pharma-guard.vercel.app` *(update after deployment)*  
**Demo Video:** `https://linkedin.com/posts/your-video-link` *(update after recording)*

---

## Overview

PharmaGuard is an AI-powered web application that analyzes patient genetic data (VCF files) and predicts personalized pharmacogenomic risks with CPIC-aligned clinical recommendations and LLM-generated explanations.

> ⚠️ **Disclaimer:** For research/hackathon purposes only. Not a substitute for clinical judgment or FDA-approved diagnostic tools.

---

## Architecture

```
pharma_guard/
├── README.md
├── .env.example
├── .gitignore
│
├── backend/
│   ├── app/
│   │   ├── main.py               ← FastAPI application
│   │   ├── models/
│   │   │   └── schemas.py        ← Pydantic response schemas
│   │   ├── routers/
│   │   │   ├── analysis.py       ← /api/v1/analyze endpoint
│   │   │   └── health.py         ← /health endpoint
│   │   ├── services/
│   │   │   ├── vcf_parser.py     ← VCF v4.2 parsing engine
│   │   │   ├── pgx_engine.py     ← Diplotype/phenotype/risk logic
│   │   │   └── llm_service.py    ← Claude API integration
│   │   └── utils/
│   │       ├── knowledge_base.py ← CPIC-aligned PGx data
│   │       └── logger.py         ← Structured logging
│   ├── tests/
│   │   └── test_pharma_guard.py
│   ├── sample_vcf/
│   │   └── sample_patient.vcf
│   └── requirements.txt
│
└── frontend/
    ├── src/
    │   ├── PharmaGuard.jsx       ← Main React component
    │   └── main.jsx
    ├── index.html
    ├── package.json
    ├── vite.config.js
    └── .env
```

---

## Tech Stack

| Layer     | Technology                                        |
|-----------|---------------------------------------------------|
| Backend   | FastAPI · Python 3.11 · Pydantic v2 · Uvicorn     |
| LLM       | Anthropic Claude (claude-3-haiku) via SDK         |
| Frontend  | React 18 · Vite 5 · Vanilla CSS-in-JS             |
| Deploy    | Render (backend) · Vercel (frontend)              |
| PGx Data  | CPIC Guidelines · PharmGKB variant annotations   |

---

## Supported Genes & Drugs

| Drug          | Primary Gene | Risk Prediction                       |
|---------------|-------------|---------------------------------------|
| CODEINE       | CYP2D6      | PM→Ineffective, URM→Toxic, IM→Adjust |
| WARFARIN      | CYP2C9      | PM/IM→Dose adjust (bleeding risk)     |
| CLOPIDOGREL   | CYP2C19     | PM→Ineffective (no antiplatelet)      |
| SIMVASTATIN   | SLCO1B1     | Dec. Function→Myopathy risk           |
| AZATHIOPRINE  | TPMT        | PM→Critical toxicity (myelosuppression)|
| FLUOROURACIL  | DPYD        | PM→Critical toxicity (chemo)          |

---

## Quick Start

### Backend

```bash
cd backend
python -m venv venv && source venv/bin/activate  # or venv\Scripts\activate on Windows
pip install -r requirements.txt

# Optional: add Anthropic API key for LLM explanations
cp ../.env.example .env
# Edit .env and set ANTHROPIC_API_KEY

uvicorn app.main:app --reload --port 8000
```

API docs available at: `http://localhost:8000/docs`

### Frontend

```bash
cd frontend
npm install
# Edit .env: set VITE_API_URL=http://localhost:8000
npm run dev
# Open http://localhost:3000
```

---

## API Documentation

### `POST /api/v1/analyze`

Analyze a single drug against a patient VCF file.

**Request:** `multipart/form-data`

| Field      | Type   | Required | Description              |
|------------|--------|----------|--------------------------|
| vcf_file   | File   | ✅       | VCF v4.2 file (max 5MB) |
| drug       | String | ✅       | Drug name (e.g. CODEINE) |
| patient_id | String | ❌       | Override patient ID      |

**Response:** JSON matching the required hackathon schema:

```json
{
  "patient_id": "PATIENT_001",
  "drug": "CODEINE",
  "timestamp": "2024-01-01T00:00:00Z",
  "risk_assessment": {
    "risk_label": "Adjust Dosage",
    "confidence_score": 0.80,
    "severity": "low"
  },
  "pharmacogenomic_profile": {
    "primary_gene": "CYP2D6",
    "diplotype": "*4/*1",
    "phenotype": "IM",
    "detected_variants": [
      {
        "rsid": "rs3892097",
        "gene": "CYP2D6",
        "star_allele": "*4",
        "genotype": "0/1",
        "functional_impact": "no_function"
      }
    ]
  },
  "clinical_recommendation": {
    "action": "Use with caution. Consider 25-50% dose reduction.",
    "rationale": "Reduced metabolism → monitor carefully",
    "dosing_guideline": {
      "recommendation": "...",
      "cpic_level": "CPIC Level B — Moderate",
      "cpic_url": "https://cpicpgx.org/..."
    },
    "alternative_drugs": [],
    "monitoring_parameters": ["Pain scores", "Respiratory rate"]
  },
  "llm_generated_explanation": {
    "summary": "...",
    "biological_mechanism": "...",
    "variant_impact": "...",
    "clinical_significance": "...",
    "patient_friendly_explanation": "..."
  },
  "quality_metrics": {
    "vcf_parsing_success": true,
    "variants_detected": 3,
    "genes_analyzed": ["CYP2D6"],
    "annotation_completeness": 0.75,
    "warnings": []
  }
}
```

### `POST /api/v1/analyze/multi`

Analyze multiple drugs in one request.

| Field      | Type   | Description                         |
|------------|--------|-------------------------------------|
| vcf_file   | File   | VCF v4.2 file                      |
| drugs      | String | Comma-separated drug names          |

### `GET /api/v1/drugs`

Returns list of supported drugs.

### `GET /health`

Health check endpoint.

---

## Running Tests

```bash
cd backend
pip install pytest pytest-asyncio
pytest tests/test_pharma_guard.py -v
```

---

## Deployment

### Backend (Render)

1. Connect GitHub repo to Render
2. **Root directory:** `backend`
3. **Build command:** `pip install -r requirements.txt`
4. **Start command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
5. Add environment variable: `ANTHROPIC_API_KEY`

### Frontend (Vercel)

1. Connect GitHub repo to Vercel
2. **Root directory:** `frontend`
3. **Build command:** `npm run build`
4. **Output directory:** `dist`
5. Add environment variable: `VITE_API_URL=https://your-backend.onrender.com`

---

## Usage Examples

### cURL

```bash
curl -X POST http://localhost:8000/api/v1/analyze \
  -F "vcf_file=@backend/sample_vcf/sample_patient.vcf" \
  -F "drug=CODEINE"
```

### Python

```python
import requests

with open("sample_patient.vcf", "rb") as f:
    response = requests.post(
        "http://localhost:8000/api/v1/analyze",
        files={"vcf_file": f},
        data={"drug": "CODEINE"}
    )
print(response.json())
```

---

## Team Members

| Name | Role |
|------|------|
| *(Your name here)* | Full-stack Developer |

---

## Hashtags

`#RIFT2026` `#PharmaGuard` `#Pharmacogenomics` `#AIinHealthcare`
