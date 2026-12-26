# Only trusted, operator-resolved digest references are passed at provisioning.
# No repository source, npm installs, or package lifecycle scripts.
ARG NODE_BASE
ARG PYTHON_BASE
FROM ${NODE_BASE} AS node_runtime
FROM ${PYTHON_BASE}
COPY --from=node_runtime /usr/local/bin/node /usr/local/bin/node
RUN /usr/local/bin/python --version && /usr/local/bin/node --version
