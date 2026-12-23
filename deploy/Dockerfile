# One recipe, two images: the witness (no training code, no PyTorch) and the simulated plant.
FROM python:3.13-slim-bookworm AS build
COPY --from=ghcr.io/astral-sh/uv:0.10 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/app/venv
WORKDIR /src
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY runtime runtime
COPY plant plant
COPY ml/pyproject.toml ml/pyproject.toml
ARG PACKAGE=gaugewitness
ARG EXTRA=services
RUN uv sync --frozen --no-dev --no-editable --package ${PACKAGE} --extra ${EXTRA}

FROM python:3.13-slim-bookworm AS witness
RUN useradd --system --uid 10001 witness
COPY --from=build /app/venv /app/venv
COPY models /app/models
COPY advice /app/advice
COPY web/dist /app/web
COPY deploy/site.json /app/site.json
ENV PATH=/app/venv/bin:$PATH PYTHONUNBUFFERED=1 WITNESS_MODELS=/app/models WITNESS_ADVICE=/app/advice \
    WITNESS_SITE=/app/site.json WITNESS_WEB=/app/web
USER witness
ENTRYPOINT ["python", "-m", "gaugewitness.services"]

FROM python:3.13-slim-bookworm AS plant
RUN useradd --system --uid 10002 plant
COPY --from=build /app/venv /app/venv
ENV PATH=/app/venv/bin:$PATH PYTHONUNBUFFERED=1 PLANT_HOST=0.0.0.0
USER plant
ENTRYPOINT ["python", "-m", "gaugewitness_plant"]
