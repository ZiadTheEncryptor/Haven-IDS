FROM python:3.12-slim-trixie
RUN pip install playwright==1.55.0 && apt-get update && apt-get install -y --no-install-recommends chromium && rm -rf /var/lib/apt/lists/*

RUN playwright install ffmpeg
