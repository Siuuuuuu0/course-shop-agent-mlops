from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.agent import SupportAgent
from app.config import Settings
from app.llm_agent import LLMSupportAgent


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    email: str | None = None
    confirm: bool = False
    confirmation_token: str | None = None
    reason: str = Field(default="запрос покупателя", max_length=200)


class ChatResponse(BaseModel):
    request_id: str
    intent: str
    confidence: float
    status: str
    answer: str
    model_version: str
    latency_ms: float
    steps: int
    source: str | None = None
    confirmation_token: str | None = None


@lru_cache
def get_agent() -> SupportAgent | LLMSupportAgent:
    settings = Settings()
    if settings.agent_backend == "llm":
        return LLMSupportAgent(settings)
    return SupportAgent(settings)


app = FastAPI(title="Course Shop Support Agent", version="1.0.0")
WEB_DIR = Path(__file__).with_name("web")
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/version")
def version() -> dict[str, str]:
    settings = Settings()
    model_version = getattr(get_agent(), "model_version", None)
    if model_version is None:
        model_version = getattr(get_agent().classifier, "version", settings.model_version)
    return {"app_version": settings.app_version, "model_version": model_version}


@app.post("/ask", response_model=ChatResponse)
def ask(payload: ChatRequest) -> dict:
    try:
        return get_agent().run(
            message=payload.message,
            email=payload.email,
            confirm=payload.confirm,
            confirmation_token=payload.confirmation_token,
            reason=payload.reason,
        ).to_dict()
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Внутренняя ошибка агента") from exc


@app.get("/", response_class=HTMLResponse)
def interface() -> str:
    return (WEB_DIR / "index.html").read_text(encoding="utf-8")



