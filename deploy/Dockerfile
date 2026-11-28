# Runtime recipe only: no engine/model/credentials are redistributed.
# Before a release, replace PYTHON_IMAGE with an operator-reviewed digest.
ARG PYTHON_IMAGE=python:3.12-slim
FROM ${PYTHON_IMAGE}
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 KATAGO_NODE_CONTEXT=container
WORKDIR /opt/node
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN python -m pip install --no-cache-dir .
WORKDIR /workspace
ENTRYPOINT ["variko-katago-node"]
