# EAIAG app image. Works on ARM64 (Oracle Ampere) and AMD64: every package here has builds for both.
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY . /app
RUN pip install --no-cache-dir "/app[shorts,postgres]" \
    && useradd --create-home --uid 1000 eaiag \
    && mkdir -p /data/site /data/shorts /data/email-outbox /data/whatsapp \
    && chown -R eaiag:eaiag /data

USER eaiag
WORKDIR /data
ENV EAIAG_SOURCES_FILE=/app/sources.yaml \
    EAIAG_SITE_DIR=/data/site \
    EAIAG_SHORTS_DIR=/data/shorts \
    EAIAG_EMAIL_OUTBOX=/data/email-outbox \
    EAIAG_WHATSAPP_DIR=/data/whatsapp \
    PYTHONUNBUFFERED=1
CMD ["eaiag", "--help"]
