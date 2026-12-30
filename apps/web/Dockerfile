FROM node:24-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202 AS build
ENV COREPACK_ENABLE_DOWNLOAD_PROMPT=0 NEXT_TELEMETRY_DISABLED=1
WORKDIR /src
COPY package.json pnpm-workspace.yaml pnpm-lock.yaml ./
COPY packages packages
COPY apps/web/package.json apps/web/
RUN --mount=type=secret,id=ca,target=/run/ca.crt --mount=type=cache,target=/root/.local/share/pnpm/store \
    if [ -s /run/ca.crt ]; then export NODE_EXTRA_CA_CERTS=/run/ca.crt; fi; \
    corepack enable; \
    n=0; until pnpm install --frozen-lockfile; do n=$((n + 1)); [ $n -lt 5 ] || exit 1; sleep 5; done
COPY apps/web apps/web
RUN pnpm --filter @pulli/web build

FROM node:24-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202
RUN rm -rf /opt/yarn-* /usr/local/lib/node_modules \
    && cd /usr/local/bin && rm -f npm npx corepack yarn yarnpkg
COPY --from=build --chown=node /src/apps/web/.next/standalone /srv
COPY --from=build --chown=node /src/apps/web/.next/static /srv/apps/web/.next/static
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
WORKDIR /srv/apps/web
USER node
CMD ["node", "server.js"]
