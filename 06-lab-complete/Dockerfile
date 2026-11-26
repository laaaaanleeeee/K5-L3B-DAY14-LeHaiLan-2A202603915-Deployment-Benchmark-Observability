# ── Stage 1: builder — cài dependencies vào một virtualenv riêng ──
FROM python:3.11-slim AS builder

WORKDIR /build
RUN python -m venv /opt/venv

# Copy requirements trước để tận dụng layer cache khi chỉ sửa code
COPY requirements.txt .
RUN /opt/venv/bin/pip install --no-cache-dir -r requirements.txt


# ── Stage 2: runtime — chỉ có Python, virtualenv và source code ──
FROM python:3.11-slim

RUN useradd --system --no-create-home appuser

WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY app ./app
COPY utils ./utils

ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

USER appuser
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/health' % os.getenv('PORT','8000'), timeout=3)" || exit 1

# `exec` để uvicorn là PID 1 và nhận được SIGTERM; PORT do nền tảng cấp
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --timeout-graceful-shutdown 8"]
