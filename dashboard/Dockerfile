# Builds the Evidence dashboard (D12) from data/dashboard.duckdb into a static site.
# compose.yaml runs it after the pipeline, then nginx serves what it built.
FROM node:24-slim@sha256:f3690d9da7fcdea20facb2f14f08cbd0f6e442164d8b4bae44f11e850597b48f

WORKDIR /app/dashboard
# Dependencies first, so a page change doesn't reinstall them.
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN chown -R node:node /app
USER node
# The site goes to /site, a volume nginx reads. Evidence empties its own build/
# folder on each build, which can't be a mount point, so the result is copied.
CMD ["sh", "-c", "npm run sources && npm run build && rm -rf /site/* && cp -r build/. /site/"]
