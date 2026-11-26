"""
Production AI Agent — Part 6 Final Project.

Luồng của POST /ask: API key → rate limit → kiểm budget → gọi LLM → ghi chi phí.
Kiểm tra: python check_production_ready.py
"""
import json
import logging
import sys
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import redis
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.auth import verify_api_key
from app.config import settings
from app.cost_guard import check_budget, record_cost
from app.rate_limiter import check_rate_limit
from app.redis_client import r, redis_healthy
from utils.mock_llm import ask as llm_ask


# ── Structured logging: mỗi dòng là một JSON object ──
class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "lvl": record.levelname,
            "event": record.getMessage(),
            **getattr(record, "fields", {}),
        }
        if record.exc_info:
            entry["exc"] = self.formatException(record.exc_info)
        # json.dumps tự escape dấu ngoặc kép và xuống dòng
        return json.dumps(entry, ensure_ascii=False)


handler = logging.StreamHandler(sys.stdout)
handler.setFormatter(JsonFormatter())
logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
logger = logging.getLogger("agent")


def log(event: str, level: int = logging.INFO, **fields) -> None:
    logger.log(level, event, extra={"fields": fields})


# ── Graceful shutdown ──
# uvicorn tự bắt SIGTERM: ngừng nhận request mới, đợi request đang chạy xong,
# rồi chạy phần sau `yield`. Không tự đăng ký signal handler để khỏi ghi đè uvicorn.
@asynccontextmanager
async def lifespan(app: FastAPI):
    log("startup", environment=settings.environment, port=settings.port)
    if not settings.agent_api_key:
        log("AGENT_API_KEY is not set, /ask will reject every request", logging.WARNING)
    yield
    r.close()
    log("shutdown")


app = FastAPI(title="Production AI Agent", lifespan=lifespan)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    log(
        "request",
        method=request.method,
        path=request.url.path,
        status=response.status_code,
        ms=round((time.perf_counter() - start) * 1000, 1),
    )
    return response


# ── Xử lý lỗi: client nhận mã lỗi rõ ràng, không thấy stack trace ──
@app.exception_handler(redis.RedisError)
def redis_error(request: Request, exc: redis.RedisError):
    log("redis_error", logging.ERROR, error=type(exc).__name__)
    return JSONResponse(status_code=503, content={"detail": "Storage unavailable"})


@app.exception_handler(Exception)
def unexpected_error(request: Request, exc: Exception):
    log("unhandled_error", logging.ERROR, error=type(exc).__name__)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


class AskRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)  # "   " bị coi là rỗng → 422

    question: str = Field(..., min_length=1, max_length=2000)
    user_id: str | None = Field(None, max_length=100)


@app.get("/health")
def health():
    """Liveness: không đụng tới Redis, process còn chạy là 200."""
    return {"status": "ok"}


@app.get("/ready")
def ready():
    """Readiness: Redis không kết nối được → 503."""
    if not redis_healthy():
        return JSONResponse(status_code=503, content={"status": "not ready", "redis": False})
    return {"status": "ready", "redis": True}


@app.post("/ask")
def ask(body: AskRequest, api_key: str = Depends(verify_api_key)):
    check_rate_limit(api_key)
    check_budget()
    answer = llm_ask(body.question)
    # Mock LLM không trả usage nên ước lượng 2 token mỗi từ
    cost = record_cost(len(body.question.split()) * 2, len(answer.split()) * 2)
    return {"question": body.question, "answer": answer, "cost_usd": round(cost, 8)}
