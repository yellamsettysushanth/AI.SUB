# The page is built first, then everything runs as one Python service.
FROM node:22-slim AS web
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend ./
RUN npm run build

FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-liberation && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY run.py ./
COPY app ./app
COPY --from=web /src/app/static/web ./app/static/web
ENV HOST=0.0.0.0 OPEN_BROWSER=false STORAGE_DIR=/data/storage MODELS_DIR=/data/models PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 5050
CMD ["python", "run.py"]
