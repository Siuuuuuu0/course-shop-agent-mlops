FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
ENV DATABASE_PATH=/tmp/shop.db LOG_PATH=/tmp/requests.jsonl TRACE_DIR=/tmp/traces
WORKDIR /app

COPY requirements-service.txt .
RUN pip install --no-cache-dir -r requirements-service.txt

COPY . .
RUN python -m pipeline.run_pipeline --model candidate --threshold 0.80
RUN useradd --create-home --uid 10001 agent
USER agent

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

