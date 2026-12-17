import os
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import ValidationError

from app.schemas import SummarizeRequest, SummarizeResponse
from app.metrics import install_metrics


@asynccontextmanager
async def lifespan(app: FastAPI):
    base_url = os.getenv("MODEL_SERVICE_URL", "http://127.0.0.1:8001")
    with httpx.Client(base_url=base_url, timeout=httpx.Timeout(180.0, connect=5.0)) as client:
        app.state.client = client
        yield


app = FastAPI(title="RingkasBencana Backend API", lifespan=lifespan)
install_metrics(app, "backend")


@app.get("/health/live")
def live():
    return {"status": "ok"}


@app.get("/health/ready")
def ready():
    try:
        app.state.client.get("/health/ready", timeout=3.0).raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(503, "Model service belum siap") from exc
    return {"status": "ready"}


@app.post("/summarize", response_model=SummarizeResponse)
def summarize(request: SummarizeRequest):
    try:
        response = app.state.client.post("/summarize", json=request.model_dump())
        response.raise_for_status()
        return SummarizeResponse.model_validate(response.json())
    except httpx.TimeoutException as exc:
        raise HTTPException(504, "Inferensi model melebihi batas waktu") from exc
    except httpx.RequestError as exc:
        raise HTTPException(503, "Model service tidak dapat dihubungi") from exc
    except (httpx.HTTPStatusError, ValidationError, ValueError) as exc:
        raise HTTPException(502, "Respons model service tidak valid") from exc
