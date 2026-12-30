FROM python:3.14-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 APP_ENV=production PORT=8010 UPLOAD_DIR=/data/uploads
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend backend
COPY frontend frontend
RUN useradd --create-home fitnova && mkdir -p /data/uploads && chown -R fitnova /data
USER fitnova
WORKDIR /srv/backend
EXPOSE 8010
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s CMD python -c "import os,urllib.request as u; u.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/api/health')"
# Migrates, loads the recipe and exercise library (safe to repeat), then serves.
CMD ["sh", "-c", "alembic upgrade head && python -m app.seed.loader && exec uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips \"${FORWARDED_ALLOW_IPS:-127.0.0.1}\""]
