ARG PYTHON_IMAGE=python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
FROM ${PYTHON_IMAGE}
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
COPY configs ./configs
COPY docs ./docs
RUN pip install --no-cache-dir .
RUN useradd --create-home annotabench && chown -R annotabench:annotabench /app
USER annotabench
ENV ANNOTABENCH_WORKSPACE=/app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).close()"]
CMD ["uvicorn", "annotabench.api:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
