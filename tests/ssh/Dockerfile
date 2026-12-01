FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends openssh-server openssh-client && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/node
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY --from=wheelhouse / /opt/wheels/
RUN python -m pip install --no-index --find-links=/opt/wheels setuptools==80.9.0 && \
    python -m pip install --no-index --no-build-isolation --find-links=/opt/wheels .
RUN python -m variko_katago_node.runtime_stamp --write /opt/node/runtime-stamp.json
ENV KATAGO_NODE_BUILD_STAMP=/opt/node/runtime-stamp.json
COPY tests/ssh/sshd_config /etc/ssh/sshd_config
COPY tests/ssh/site.py /opt/node/site.py
RUN useradd -m -s /bin/sh node && passwd -d node && mkdir -p /run/sshd && ssh-keygen -A
ENTRYPOINT ["/bin/sh", "-c", "/usr/sbin/sshd -D & exec python /opt/node/site.py"]
