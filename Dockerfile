FROM python:3.12-slim-trixie AS base
WORKDIR /lab
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 suricata && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
ENV OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONUNBUFFERED=1
FROM base
COPY app app
COPY web web
COPY tests tests
COPY data data
CMD ["python","-m","app.server"]
