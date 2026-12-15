# syntax=docker/dockerfile:1.7
# Image for the Next.js web app (standalone server output).
# Build context: repository root (the app depends on the @pulse/contracts workspace).

FROM node:26-alpine AS base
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
# Served at /third-party-notices: read at build time (apps/web/src/app/third-party-notices).
COPY THIRD_PARTY_NOTICES.md ./
# After the build: drop sharp and its LGPL libvips binaries, which Turbopack's trace keeps
# although the optimiser is off (images.unoptimized), then put back the license files the
# standalone output leaves out.
RUN npm run build --workspace @pulse/web \
 && rm -rf apps/web/.next/standalone/node_modules/sharp apps/web/.next/standalone/node_modules/@img \
 && node apps/web/scripts/restore-licenses.mjs /src apps/web/.next/standalone

# --- Runtime: standalone server only, unprivileged user ------------------------------------
FROM base AS runtime
WORKDIR /app
ENV NODE_ENV=production \
    HOSTNAME=0.0.0.0 \
    PORT=3000
COPY --from=build --chown=node:node /src/apps/web/.next/standalone ./
COPY --from=build --chown=node:node /src/apps/web/.next/static ./apps/web/.next/static
COPY --chown=node:node LICENSE THIRD_PARTY_NOTICES.md ./
USER node
EXPOSE 3000
CMD ["node", "apps/web/server.js"]
