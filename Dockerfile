FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DEPLOYLENS_DB=/data/incidents.sqlite3
WORKDIR /app
COPY pyproject.toml README.md LICENSE requirements-tested.txt ./
COPY src ./src
RUN pip install --no-cache-dir -r requirements-tested.txt . \
    && useradd --create-home --uid 10001 deploylens \
    && mkdir /data && chown deploylens:deploylens /data
USER deploylens
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2)"
CMD ["deploylens", "serve", "--host", "0.0.0.0", "--port", "8000"]
