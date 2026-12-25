FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 \
    MATRIX_OS_HOME=/app MATRIX_BRAIN_HOST=0.0.0.0 PORT=7860 \
    MATRIX_BRAIN_DB=/home/matrix/data/brain.sqlite3

# puttygen reads PuTTY (.ppk) keys for the SSH terminal
RUN apt-get update && apt-get install -y --no-install-recommends putty-tools \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
RUN useradd --create-home --uid 1000 matrix && mkdir -p /home/matrix/data \
    && chown -R matrix:matrix /home/matrix/data
COPY pyproject.toml README.md LICENSE ./
COPY matrix_os/ matrix_os/
COPY contracts/ contracts/
COPY policies/ policies/
COPY evals/ evals/
COPY frontend/ frontend/
# Matrix Knowledge reads the sources of the knowledge engine
RUN python -m pip install --no-cache-dir '.[terminal]' \
    https://github.com/ruslanmv/matrix-knowledge/archive/cf9a7b1cd747ddb0f2946a431ef7c11e3ee91118.zip

USER matrix
EXPOSE 7860
# Deliberately do not use matrix-os serve: that local console exposes /api/run.
CMD ["python", "-m", "matrix_os.brain_server"]
