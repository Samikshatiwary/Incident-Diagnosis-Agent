# Builds the React SPA and bakes it into a Caddy image that also reverse-proxies
# to the Django backend. Build context is the repo root.

# --- Stage 1: build the frontend static bundle ---
FROM node:20-slim AS build
WORKDIR /app
COPY frontend/package*.json ./
RUN npm install
COPY frontend/ .
RUN npm run build          # outputs /app/dist

# --- Stage 2: Caddy serving the bundle + proxying /api ---
FROM caddy:2-alpine
COPY deploy/Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv
