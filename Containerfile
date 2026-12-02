FROM docker.io/library/python:3.15-slim-trixie AS base

FROM base AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy
COPY pyproject.toml uv.lock ./
COPY slack_sheet_sync/ ./slack_sheet_sync/
RUN uv sync --locked --no-dev --no-editable

FROM base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY --from=build /app/.venv /app/.venv
WORKDIR /state
ENTRYPOINT ["/app/.venv/bin/python", "-m", "slack_sheet_sync"]
CMD ["--once"]
