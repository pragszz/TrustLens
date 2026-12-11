# One image for `api`, `mcp` and pipeline jobs. CPU-only torch keeps it ~1.5 GB instead of ~5 GB.
# Build arg EXTRAS: "" for mock/CI images, "models,tracking" for the laptops,
# "tracking" for profile `api` (every model hosted: no torch, image ~400 MB).
FROM python:3.11-slim AS base
ARG EXTRAS="models,tracking"
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    TRUSTLENS_ROOT=/app HF_HOME=/models/hf
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgl1 libglib2.0-0 poppler-utils git curl && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml README.md params.yaml ./
COPY src ./src
RUN pip install --upgrade pip && \
    if echo "$EXTRAS" | grep -q models; then \
      # torch AND torchvision from the CPU index together: PyPI's torchvision is built for a different
      # torch release (-> 'operator torchvision::nms does not exist' when open_clip loads)
      pip install --index-url https://download.pytorch.org/whl/cpu torch torchvision && \
      pip install -e ".[${EXTRAS}]"; \
    elif [ -n "$EXTRAS" ]; then pip install -e ".[${EXTRAS}]"; \
    else pip install -e "."; fi
COPY dvc.yaml ./
RUN useradd -m tl && mkdir -p /app/data /app/artifacts /models && chown -R tl /app /models
USER tl
EXPOSE 8080 7000
HEALTHCHECK --interval=20s --timeout=5s --retries=5 CMD curl -fs http://localhost:8080/api/health || exit 1
CMD ["trustlens", "serve", "--port", "8080"]
