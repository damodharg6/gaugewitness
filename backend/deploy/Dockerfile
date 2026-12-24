# One recipe, two images: the witness (no training code, no PyTorch) and the simulated plant.
FROM python:3.13-slim-bookworm AS build
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/app/venv
WORKDIR /src
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY backend backend
COPY simulator simulator
COPY ai/pyproject.toml ai/pyproject.toml
ARG PACKAGE=gaugewitness
ARG EXTRA=services
RUN uv sync --frozen --no-dev --no-editable --package ${PACKAGE} --extra ${EXTRA}

FROM python:3.13-slim-bookworm AS witness
RUN useradd --system --uid 10001 witness
COPY --from=build /app/venv /app/venv
COPY ai/models /app/models
# The network for the search in the advice. The build stops if a file is not exactly the one that was tested.
ARG BGE=https://huggingface.co/Xenova/bge-small-en-v1.5/resolve/ea104dacec62c0de699686887e3f920caeb4f3e3
ADD --chmod=644 --checksum=sha256:6c9c6101a956d62dfb5e7190c538226c0c5bb9cb27b651234b6df063ee7dbfe4 \
    ${BGE}/onnx/model_quantized.onnx /app/models/bge/model_quantized.onnx
ADD --chmod=644 --checksum=sha256:d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66 \
    ${BGE}/tokenizer.json /app/models/bge/tokenizer.json
COPY ai/advice /app/advice
COPY frontend/dist /app/web
COPY backend/deploy/site.json /app/site.json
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
