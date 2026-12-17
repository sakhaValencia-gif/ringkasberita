from contextlib import asynccontextmanager
from threading import Lock
from time import perf_counter

from fastapi import FastAPI

from app.schemas import SummarizeRequest, SummarizeResponse
from app.metrics import install_metrics
from model.inference import MAX_INPUT_TOKENS, muat_model, ringkas, ringkas_chunking


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.tokenizer, app.state.model = muat_model()
    app.state.lock = Lock()
    yield


app = FastAPI(title="RingkasBencana Model Service", lifespan=lifespan)
install_metrics(app, "model-service")


@app.get("/health/live")
def live():
    return {"status": "ok"}


@app.get("/health/ready")
def ready():
    return {"status": "ready"}


@app.post("/summarize", response_model=SummarizeResponse)
def summarize(request: SummarizeRequest):
    tokenizer = app.state.tokenizer
    with app.state.lock:
        start = perf_counter()
        input_tokens = len(tokenizer.tokenize(request.text)) + tokenizer.num_special_tokens_to_add()
        pakai_chunking = input_tokens > MAX_INPUT_TOKENS
        metode = ringkas_chunking if pakai_chunking else ringkas
        summary = metode(request.text, tokenizer, app.state.model,
                          max_new_tokens=40 if request.mode == "pendek" else 80)
        elapsed = (perf_counter() - start) * 1000
    return SummarizeResponse(
        ringkasan=summary, mode=request.mode,
        jumlah_kata_awal=len(request.text.split()),
        jumlah_kata_ringkasan=len(summary.split()),
        waktu_inferensi_ms=round(elapsed, 2), input_tokens=input_tokens,
        input_terpotong=False, chunking_digunakan=pakai_chunking,
    )
