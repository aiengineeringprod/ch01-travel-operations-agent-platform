# Backend image: FastAPI API, Alembic migrations, idempotent seed, pytest suite.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
# Dependencies are pinned with == in pyproject.toml; requirements.lock records the resolved set.
COPY pyproject.toml alembic.ini ./
COPY app ./app
RUN pip install ".[dev]" && rm -rf build *.egg-info
COPY requirements.lock ./requirements.lock
COPY alembic ./alembic
COPY fixtures ./fixtures
COPY tests ./tests

RUN useradd --create-home --uid 10001 appuser && chown -R appuser /app
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=12 CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2).status==200 else 1)"
CMD ["sh", "-c", "alembic upgrade head && python -m app.seed && uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers"]
