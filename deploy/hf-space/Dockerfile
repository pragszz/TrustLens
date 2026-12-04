# Hugging Face Space (Docker SDK): always-on backup demo in the mock profile (free CPU tier).
FROM node:20-alpine AS ui
WORKDIR /ui
COPY frontend/ ./
RUN npm install && npm run build

FROM python:3.11-slim
ENV TRUSTLENS_PROFILE=mock TRUSTLENS_ROOT=/app TRUSTLENS_UI_DIST=/app/frontend/dist PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY . .
COPY --from=ui /ui/dist /app/frontend/dist
RUN pip install --no-cache-dir -e . && useradd -m -u 1000 user && chown -R user /app
USER user
EXPOSE 7860
CMD ["trustlens", "demo", "--port", "7860"]
