# Builds the Evidence dashboard (D12) from data/dashboard.duckdb into a static site.
# compose.yaml runs it after the pipeline, then nginx serves what it built.
FROM node:24-slim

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
