"""
Simple Mutual Fund Probability API – FastAPI

Inputs (JSON):
- corpus: existing corpus (INR)
- sip: monthly SIP amount (INR)
- years: time horizon in years (float allowed)
- target: target corpus (INR)

Logic (very simple):
- Evaluate outcomes at fixed annual returns r ∈ {12%, 14%, 15%}.
- Convert to monthly rate rm = (1+r)**(1/12) - 1, months = round(years*12).
- Future value (FV) with monthly compounding and monthly SIP at period start:
    FV = corpus*(1+rm)^months + sip * [ ((1+rm)^months - 1) / rm ]
- Mark success if FV ≥ target for that r.
- Report per-rate results, plus an "overall_success_rate" = (#successes / 3).
- Also compute sip_needed per r to hit target if starting today (0 if already on track):
    sip_needed = max(0, (target - corpus*(1+rm)^months) * rm / ((1+rm)^months - 1))

Endpoints:
- GET /health
- POST /probability-simple

How to run locally
------------------
python -m venv .venv && . .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install fastapi uvicorn[standard] pydantic
uvicorn app_simple:app --reload --port 8000

Render/Netlify usage
--------------------
On Render Web Service:
- Build: pip install fastapi uvicorn[standard] pydantic
- Start: uvicorn app_simple:app --host 0.0.0.0 --port $PORT

Example cURL
------------
curl -X POST http://localhost:8000/probability-simple \
  -H "Content-Type: application/json" \
  -d '{"corpus": 1000000, "sip": 20000, "years": 10, "target": 10000000}'
"""
from __future__ import annotations

from typing import List
from math import isfinite

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, confloat

RATES = [0.12, 0.14, 0.15]

class InputSimple(BaseModel):
    corpus: confloat(ge=0) = Field(..., description="Existing corpus (INR)")
    sip: confloat(ge=0) = Field(..., description="Monthly SIP amount (INR)")
    years: confloat(gt=0, le=60) = Field(..., description="Time horizon in years")
    target: confloat(gt=0) = Field(..., description="Target corpus (INR)")

class PerRateResult(BaseModel):
    rate: float
    months: int
    final_value: float
    success: bool
    sip_needed: float

class SimpleResult(BaseModel):
    input: InputSimple
    results: List[PerRateResult]
    overall_success_rate: float

app = FastAPI(title="Simple MF Probability API", version="1.0.0")

# --- Apply CORS AFTER app is created ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],        # later restrict to your domains
    allow_credentials=True,
    allow_methods=["*"],        # includes OPTIONS for preflight
    allow_headers=["*"],
)

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/probability-simple", response_model=SimpleResult)
def probability_simple(data: InputSimple):
    m = int(round(float(data.years) * 12))
    results: List[PerRateResult] = []

    for r in RATES:
        rm = (1.0 + r) ** (1.0 / 12.0) - 1.0
        growth_factor = (1.0 + rm) ** m
        # FV with monthly SIP at start of period
        fv = float(data.corpus) * growth_factor + float(data.sip) * ((growth_factor - 1.0) / rm)
        success = fv >= float(data.target)
        # SIP needed to reach target from now
        denom = (growth_factor - 1.0) / rm if rm != 0 else float("inf")
        diff = float(data.target) - float(data.corpus) * growth_factor
        sip_needed = 0.0 if diff <= 0 else (diff / denom if denom > 0 else float("inf"))
        if not isfinite(sip_needed):
            sip_needed = 0.0

        results.append(PerRateResult(
            rate=r,
            months=m,
            final_value=fv,
            success=success,
            sip_needed=sip_needed
        ))

    overall = sum(1 for r in results if r.success) / len(results)
    return SimpleResult(input=data, results=results, overall_success_rate=overall)
