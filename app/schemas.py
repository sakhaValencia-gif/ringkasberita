from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints


class SummarizeRequest(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50000)]
    mode: Literal["pendek", "sedang"] = "sedang"


class SummarizeResponse(BaseModel):
    ringkasan: str
    mode: Literal["pendek", "sedang"]
    jumlah_kata_awal: int
    jumlah_kata_ringkasan: int
    waktu_inferensi_ms: float
    input_tokens: int
    input_terpotong: bool
    chunking_digunakan: bool = False
