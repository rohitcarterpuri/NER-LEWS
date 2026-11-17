# NER LEWS: one image that serves the API, the live-map PWA and the project page (FastAPI on $PORT).
# Built by Render from render.yaml; also works anywhere Docker runs:
#   docker build -t ner-lews .  &&  docker run -p 8000:10000 ner-lews     -> http://localhost:8000

# ---- 1. build the web app (React/Vite PWA + project page) -> frontend/dist
FROM node:22-slim AS web
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- 2. runtime: FastAPI + risk engine + road network, reading the precomputed files in data/processed
FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PORT=10000
WORKDIR /app
COPY requirements-deploy.txt .
RUN pip install -r requirements-deploy.txt
COPY backend/ backend/
COPY ml/ ml/
COPY pipeline/ pipeline/
COPY data/processed/ data/processed/
COPY --from=web /src/frontend/dist frontend/dist
EXPOSE 10000
# --proxy-headers: behind Render's proxy, the login throttle must see the visitor's IP, not the proxy's
CMD ["sh", "-c", "exec uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
