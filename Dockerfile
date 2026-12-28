FROM python:3.12-slim-trixie AS base
WORKDIR /lab
RUN echo 'deb https://deb.debian.org/debian trixie-backports main' > /etc/apt/sources.list.d/backports.list && \
    apt-get update && apt-get upgrade -y && \
    apt-get install -y --no-install-recommends libgomp1 suricata/trixie-backports && \
    rm -rf /var/lib/apt/lists/* && install -d -m 0700 -o 10001 -g 10001 /state
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip==26.3.1 && pip install --no-cache-dir -r requirements.txt
ENV PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONUNBUFFERED=1
FROM base
# No package installation or bootstrap tooling is needed at runtime.
RUN python -m pip check && python -m pip uninstall -y pip && rm -rf /usr/local/lib/python3.12/ensurepip
COPY app app
COPY web web
COPY Haven-Gemini/manifest.json Haven-Gemini/prompt.js Haven-Gemini/presence.js Haven-Gemini/draft.js /lab/helper/
RUN cp helper/prompt.js web/router-prompt.js && cd helper && python -m zipfile -c ../web/Haven-Gemini.zip manifest.json prompt.js presence.js draft.js
USER 10001:10001
COPY data data
CMD ["python","-m","app.server"]
