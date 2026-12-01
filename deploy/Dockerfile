# Runtime recipe only: no engine/model/credentials are redistributed.
# Before a release, replace PYTHON_IMAGE with an operator-reviewed digest.
ARG PYTHON_IMAGE=python:3.12-slim-bookworm
FROM ${PYTHON_IMAGE} AS base
RUN apt-get update && apt-get install -y --no-install-recommends openssh-client libgomp1 libzip4 libzstd1 && rm -rf /var/lib/apt/lists/*
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 KATAGO_NODE_CONTEXT=container
WORKDIR /opt/node
COPY pyproject.toml README.md LICENSE ./
COPY src ./src

# Optional local/offline acceptance build: --target offline --build-context wheelhouse=...
FROM base AS offline
COPY --from=wheelhouse / /opt/wheels/
RUN python -m pip install --no-index --find-links=/opt/wheels setuptools==80.9.0 && \
    python -m pip install --no-index --no-build-isolation --find-links=/opt/wheels .
RUN python -m variko_katago_node.runtime_stamp --write /opt/node/runtime-stamp.json
ENV KATAGO_NODE_BUILD_STAMP=/opt/node/runtime-stamp.json
WORKDIR /workspace
ENTRYPOINT ["variko-katago-node"]

# Normal operator build keeps the original dependency installation path.
FROM base AS online
RUN python -m pip install --no-cache-dir .
RUN python -m variko_katago_node.runtime_stamp --write /opt/node/runtime-stamp.json
ENV KATAGO_NODE_BUILD_STAMP=/opt/node/runtime-stamp.json
WORKDIR /workspace
ENTRYPOINT ["variko-katago-node"]
