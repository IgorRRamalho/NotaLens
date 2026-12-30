FROM python:3.11-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_THREAD_LIMIT=1 DATABASE=/data/notalens.db
WORKDIR /srv
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-por && rm -rf /var/lib/apt/lists/* && mkdir /data && chown 10001 /data
COPY api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

FROM node:24-bookworm-slim AS ui
WORKDIR /site
ENV NEXT_TELEMETRY_DISABLED=1
COPY web/package*.json ./
RUN npm ci --no-audit --no-fund
COPY web/ .
RUN npm run build

FROM runtime
COPY api/*.py api/
COPY --from=ui /site/out web/out
USER 10001
EXPOSE 8000
CMD ["uvicorn","api.main:app","--host","0.0.0.0","--port","8000","--no-access-log"]
