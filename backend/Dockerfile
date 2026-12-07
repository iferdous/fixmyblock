FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/data/hf_cache

WORKDIR /app

# Install CPU-only PyTorch wheels first so CUDA libraries are never pulled into the image.
COPY requirements.txt ./
RUN grep -E '^(torch|torchvision)==' requirements.txt > /tmp/torch-requirements.txt \
    && pip install --no-deps --constraint requirements.txt \
      --index-url https://download.pytorch.org/whl/cpu -r /tmp/torch-requirements.txt \
    && pip install -r requirements.txt \
    && rm -f /tmp/torch-requirements.txt

# Copy only application code, route tables, and checked-in aggregate evaluation receipts.
# Never bake model weights or raw data directories into the container image.
COPY backend/ ./backend/
COPY ml/ ./ml/
COPY pipeline/ ./pipeline/
COPY docs/measurements/train-report-2026-12-05.json ./docs/measurements/train-report-2026-12-05.json
COPY docs/measurements/eval-text-2026-12-05.json ./docs/measurements/eval-text-2026-12-05.json

RUN useradd --create-home --shell /usr/sbin/nologin appuser \
    && mkdir -p /data/hf_cache /data/pilot \
    && chown -R appuser:appuser /app /data

USER appuser

EXPOSE 8000

CMD ["python", "-B", "-m", "backend.app", "--host", "0.0.0.0", "--port", "8000"]
