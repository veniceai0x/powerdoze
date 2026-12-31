FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY pyproject.toml README.md LICENSE ./
COPY app ./app
COPY web ./web

RUN pip install --no-cache-dir . \
    && useradd --uid 65532 --no-create-home --shell /usr/sbin/nologin powerdoze \
    && mkdir -p /data \
    && chown -R 65532:65532 /data

USER 65532:65532
ENV POWERDOZE_DB=/data/powerdoze.db

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
