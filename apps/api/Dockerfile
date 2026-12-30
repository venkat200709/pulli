FROM python:3.13-slim@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f AS build
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/pulli HOME=/home/pulli ORT_DISABLE_TELEMETRY=1
RUN --mount=type=secret,id=ca,target=/run/ca.crt \
    if [ -s /run/ca.crt ]; then export PIP_CERT=/run/ca.crt; fi; \
    pip install --no-cache-dir --quiet uv==0.11.32
WORKDIR /src/apps/api
COPY apps/api/pyproject.toml apps/api/uv.lock ./
RUN --mount=type=secret,id=ca,target=/run/ca.crt \
    if [ -s /run/ca.crt ]; then export SSL_CERT_FILE=/run/ca.crt; fi; \
    uv sync --quiet --locked --no-dev --no-install-project
COPY apps/api/src src
RUN --mount=type=secret,id=ca,target=/run/ca.crt \
    if [ -s /run/ca.crt ]; then export SSL_CERT_FILE=/run/ca.crt; fi; \
    uv sync --quiet --locked --no-dev --no-editable \
    && /opt/pulli/bin/python -c "from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2 as M; M()(['ready'])"

FROM python:3.13-slim@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f AS app
RUN useradd --uid 10002 --create-home --shell /usr/sbin/nologin pulli && chmod 755 /home/pulli
COPY --from=build /opt/pulli /opt/pulli
COPY --from=build --chown=10002 /home/pulli/.cache/chroma /home/pulli/.cache/chroma
COPY controls /srv/controls
COPY packages/kolam /srv/kolam
COPY benchmark/results /srv/results
COPY demo /srv/demo
ENV PATH=/opt/pulli/bin:$PATH HOME=/home/pulli PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 ORT_DISABLE_TELEMETRY=1 \
    PULLI_CONTROLS_DIR=/srv/controls PULLI_KOLAM_DIR=/srv/kolam PULLI_RESULTS_DIR=/srv/results PULLI_DEMO_DIR=/srv/demo
WORKDIR /srv
USER 10002
CMD ["uvicorn", "pulli.api.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--timeout-graceful-shutdown", "3"]

FROM app AS runner
COPY --from=docker:29-cli@sha256:cc8dfc3346c62e18fef4a763004e6a4a09edbe23c2796b5a531bc416fea27439 /usr/local/bin/docker /usr/local/bin/docker
USER root
CMD ["uvicorn", "pulli.runner:runner", "--factory", "--uds", "/run/pulli/runner.sock", "--no-access-log"]
