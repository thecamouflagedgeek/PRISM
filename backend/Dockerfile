# PRISM backend: FastAPI + OCR toolchain. Build context: ./backend
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng poppler-utils \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app/backend
# requirements.lock pins every package, so rebuilding gives the same environment.
COPY requirements.lock .
RUN pip install -r requirements.lock
COPY . .
RUN useradd --create-home --uid 10001 prism && mkdir -p /data/documents && chown -R prism /data /app
USER prism
ENV PRISM_DOCUMENT_STORAGE_ROOT=/data/documents
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=40s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/ready', timeout=4).status==200 else 1)"
# Apply migrations, then serve. Sessions/OTPs live in PostgreSQL, so several workers are safe.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn main:app --host 0.0.0.0 --port 8000 --workers 2 --proxy-headers"]
