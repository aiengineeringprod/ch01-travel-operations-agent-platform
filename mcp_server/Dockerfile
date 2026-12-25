# MCP server image. Build context is the project root so the backend domain code is shared, not copied by hand.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app/backend:/app

WORKDIR /app
COPY backend /app/backend
RUN pip install "/app/backend[dev]" && rm -rf /app/backend/build /app/backend/*.egg-info
COPY mcp_server /app/mcp_server

RUN useradd --create-home --uid 10002 mcpuser && chown -R mcpuser /app
USER mcpuser

EXPOSE 9000
CMD ["python", "-m", "mcp_server.server"]
