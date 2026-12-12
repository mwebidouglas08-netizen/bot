FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt worker-requirements.txt ./
RUN pip install --no-cache-dir -r worker-requirements.txt \
    && python -m playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/*

COPY app /app/app

# The worker refuses to start unless observation and cloud-session permission
# gates are explicitly set by the operator. Mount only an encrypted persistent
# profile volume at the configured ODIBET_PROFILE_DIR.
CMD ["python", "-m", "app.services.odibet_monitoring.worker_entry"]
