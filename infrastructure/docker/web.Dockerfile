# syntax=docker/dockerfile:1.7
# Image for the Next.js web app (standalone server output).
# Build context: repository root (the app depends on the @pulse/contracts workspace).

FROM node:24-alpine AS base
ENV NEXT_TELEMETRY_DISABLED=1

# --- Dependencies: only the web app and the contract package -----------------------------
FROM base AS deps
WORKDIR /src
COPY package.json package-lock.json ./
COPY apps/web/package.json apps/web/
COPY packages/contracts/package.json packages/contracts/
COPY tests/e2e/package.json tests/e2e/
RUN --mount=type=cache,target=/root/.npm \
    npm ci --workspace @pulse/web --workspace @pulse/contracts --include-workspace-root=false

# --- Build ---------------------------------------------------------------------------------
FROM deps AS build
COPY packages/contracts/ packages/contracts/
COPY apps/web/ apps/web/
RUN npm run build --workspace @pulse/web

# --- Runtime: standalone server only, unprivileged user ------------------------------------
FROM base AS runtime
WORKDIR /app
ENV NODE_ENV=production \
    HOSTNAME=0.0.0.0 \
    PORT=3000
COPY --from=build --chown=node:node /src/apps/web/.next/standalone ./
COPY --from=build --chown=node:node /src/apps/web/.next/static ./apps/web/.next/static
USER node
EXPOSE 3000
CMD ["node", "apps/web/server.js"]
