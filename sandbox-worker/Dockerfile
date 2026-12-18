FROM python:3.11.11-slim-bookworm

WORKDIR /srv/sandbox-worker

RUN useradd --create-home --shell /usr/sbin/nologin worker

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY runtimes ./runtimes

USER worker
EXPOSE 8090

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8090/healthz')"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8090"]
