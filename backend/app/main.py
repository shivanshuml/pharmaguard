"""
PharmaGuard API — FastAPI application entry point
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import analysis, health

app = FastAPI(
    title="PharmaGuard API",
    description=(
        "Pharmacogenomic Risk Prediction System — "
        "Analyzes VCF files to predict drug-specific risks based on patient genetics."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, restrict to your frontend domain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, tags=["Health"])
app.include_router(analysis.router, prefix="/api/v1", tags=["Analysis"])


@app.get("/")
async def root():
    return {
        "message": "PharmaGuard API is running",
        "docs": "/docs",
        "health": "/health",
        "analyze": "/api/v1/analyze",
    }
