FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /usr/local/bin/uv

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 \
    UPLOAD_DIR=/data/uploads

WORKDIR /app

# Dependencies first so code changes don't invalidate this layer.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project

COPY notes/ ./notes/
RUN uv sync --frozen --no-dev

# Fixed UID so bind-mounted upload dirs can be chowned on the host (chown 1000).
RUN useradd -r -u 1000 app && mkdir -p /data/uploads && chown app /data/uploads
USER app

ENV PATH=/app/.venv/bin:$PATH
EXPOSE 8000

# gthread workers heartbeat from the main thread, so slow uploads are not killed by --timeout;
# 1 worker x 8 threads = at most 8 concurrent requests (nginx buffers uploads, see docs/nginx.conf.example).
# Keep -w 1: the login rate limiter and migrate-on-start assume a single process.
CMD ["gunicorn", "-w", "1", "--threads", "8", "--timeout", "300", "-b", "0.0.0.0:8000", "--access-logfile", "-", "notes:create_app()"]
