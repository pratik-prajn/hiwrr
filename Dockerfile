FROM python:3.11-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 AGENT_MODE=offline LOG_PATH=/app/logs/requests.jsonl FINTECH_DATA_ROOT=/app
COPY pyproject.toml README.md ./
COPY src/ ./src/
COPY kb/ ./kb/
COPY data/ ./data/
RUN pip install --no-cache-dir . && mkdir -p /app/logs && useradd -u 10001 -m appuser && chown -R appuser:appuser /app/logs
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 CMD python -c 'import urllib.request; urllib.request.urlopen("http://127.0.0.1:8000/health",timeout=3)'
CMD ["uvicorn", "fintech_agent.api:app", "--host", "0.0.0.0", "--port", "8000"]
