# The finished Shoebox app (part 2): upload, search and ask.
FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.12.0 /uv /uvx /bin/
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1 \
    SHOEBOX_DB=/state/shoebox.db SHOEBOX_FILES=/state/files
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY shoebox/ shoebox/
COPY scripts/ scripts/
RUN uv sync --frozen --no-dev \
 && useradd --system --uid 10001 app && mkdir -p /state && chown app /state
USER app
ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
CMD ["uvicorn", "shoebox.app:app", "--host", "0.0.0.0", "--port", "8000"]
