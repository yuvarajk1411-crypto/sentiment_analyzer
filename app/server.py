"""FastAPI backend for NuancePulse Sentiment Analyzer.

Zero cold-start local server with:
- Ephemeral in-memory processing (nothing persisted or logged to third parties)
- Single/long-document analysis endpoint (/api/analyze)
- Batch text & CSV/TSV/JSON file upload endpoints (/api/batch, /api/batch/upload)
- Curated stress-test sample presets (/api/samples)
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.engine import analyze_batch, analyze_text, parse_uploaded_batch

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

SUPABASE_URL = os.getenv("SUPABASE_URL", "https://wemrrfawkfydoibwwoev.supabase.co")
SUPABASE_PUBLISHABLE_KEY = os.getenv(
    "SUPABASE_PUBLISHABLE_KEY",
    "sb_publishable_VtpfmJ10Cf9jY2cCeTlK8A_Rf2Hzud9",
)

DomainType = Literal["general", "software", "ecommerce", "finance", "entertainment", "healthcare"]

app = FastAPI(
    title="NuancePulse Sentiment Analyzer",
    description="Local-first, explainable, aspect-based sentiment analyzer.",
    version="1.0.0",
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class AnalyzeRequest(BaseModel):
    text: str = Field(..., max_length=250_000)
    domain: DomainType = "general"
    clean_noise: bool = True
    redact_pii: bool = True


class BatchRequest(BaseModel):
    texts: list[str] = Field(..., max_length=5000)
    domain: DomainType = "general"
    clean_noise: bool = True
    redact_pii: bool = True
    filter_spam: bool = True
    deduplicate: bool = True


SAMPLE_PRESETS: list[dict[str, str]] = [
    {
        "id": "sarcasm",
        "title": "Sarcasm & Irony",
        "domain": "software",
        "text": "Oh great, the app crashed again right before I saved my work 🙃 Literally \"amazing\" reliability!!",
    },
    {
        "id": "mixed_aspect",
        "title": "Mixed + Aspects",
        "domain": "ecommerce",
        "text": "The build quality is super solid and shipping was fast, however the subscription price is overpriced and customer support ignored my ticket.",
    },
    {
        "id": "domain_shift",
        "title": "Domain Context Shift",
        "domain": "entertainment",
        "text": "The plot was completely unpredictable and insanely addictive, though the ending felt a bit dark.",
    },
    {
        "id": "slang_hinglish",
        "title": "Slang & Hinglish",
        "domain": "general",
        "text": "Yo this update genuinely slaps 🔥 totally paisa vasool and mast UI, zero bakwas, no cap 💯",
    },
    {
        "id": "objective_fact",
        "title": "Objective Fact vs Neutral",
        "domain": "general",
        "text": "Version 2.4 was released on Tuesday. The package weighs 450 grams and contains 12 components.",
    },
    {
        "id": "noisy_pii",
        "title": "Noisy HTML + PII Guard",
        "domain": "ecommerce",
        "text": "<div class='rev'>Delivered on time!! Contact me at alex.morgan@example.com or 555-234-8910. Packaging was damaged :( https://spam.example.com</div>",
    },
    {
        "id": "long_document",
        "title": "Long Multi-Paragraph (No Truncation)",
        "domain": "software",
        "text": (
            "First impressions during onboarding were stellar. The interface felt clean, intuitive, and snappy, and the documentation made setup effortless for our entire engineering team. "
            "Every core workflow ran smoothly during the first week of pilot testing, and response times stayed consistently fast even with large datasets loaded into memory.\n\n"
            "However, once we scaled to production traffic in week three, serious reliability issues surfaced. The export service crashed twice under load, error logs were confusing, and cold starts added noticeable lag. "
            "We reached out to support with urgent diagnostic logs.\n\n"
            "To their credit, the support team responded politely within an hour, acknowledged the regression, and shipped a patch two days later. Since that fix landed, stability is solid again and performance has recovered, though the pricing tier remains slightly expensive for small teams."
        ),
    },
]


@app.get("/")
def read_index() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/presentation")
def read_presentation() -> FileResponse:
    return FileResponse(str(BASE_DIR / "presentation.html"))


@app.get("/login")
def read_login() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "login.html"))


@app.get("/signup")
def read_signup() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "signup.html"))


@app.get("/api/config")
def get_public_config() -> dict[str, str]:
    return {
        "supabaseUrl": SUPABASE_URL,
        "supabasePublishableKey": SUPABASE_PUBLISHABLE_KEY,
    }


@app.get("/api/health")
def health_check() -> dict[str, str]:
    return {"status": "ok", "mode": "local-ephemeral", "cold_start": "0ms"}


@app.get("/api/samples")
def get_samples() -> dict[str, list[dict[str, str]]]:
    return {"samples": SAMPLE_PRESETS}


@app.post("/api/analyze")
def analyze_endpoint(payload: AnalyzeRequest) -> JSONResponse:
    result = analyze_text(
        raw_text=payload.text,
        domain=payload.domain,
        clean_noise=payload.clean_noise,
        redact_pii=payload.redact_pii,
    )
    return JSONResponse(content=result)


@app.post("/api/batch")
def batch_endpoint(payload: BatchRequest) -> JSONResponse:
    result = analyze_batch(
        texts=payload.texts,
        domain=payload.domain,
        clean_noise=payload.clean_noise,
        redact_pii=payload.redact_pii,
        filter_spam=payload.filter_spam,
        deduplicate=payload.deduplicate,
    )
    return JSONResponse(content=result)


@app.post("/api/batch/upload")
async def batch_upload_endpoint(
    file: UploadFile = File(...),
    domain: DomainType = Form("general"),
    clean_noise: bool = Form(True),
    redact_pii: bool = Form(True),
    filter_spam: bool = Form(True),
    deduplicate: bool = Form(True),
) -> JSONResponse:
    raw_bytes = await file.read()
    if len(raw_bytes) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Uploaded file exceeds 5 MB limit.")
    try:
        texts = parse_uploaded_batch(file.filename or "upload.txt", raw_bytes)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not parse file: {exc}") from exc

    if not texts:
        raise HTTPException(status_code=400, detail="No text rows found in uploaded file.")

    result = analyze_batch(
        texts=texts[:5000],
        domain=domain,
        clean_noise=clean_noise,
        redact_pii=redact_pii,
        filter_spam=filter_spam,
        deduplicate=deduplicate,
    )
    return JSONResponse(content=result)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.server:app", host="127.0.0.1", port=8000, reload=False)
