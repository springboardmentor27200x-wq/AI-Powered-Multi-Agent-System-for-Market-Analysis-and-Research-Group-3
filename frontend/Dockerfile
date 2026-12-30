# Multi-stage build: compile the Vite app, then serve the static files with nginx.
# No VITE_API_URL is set at build time; the app calls relative /api/... paths, and nginx (below) proxies
# those to the backend container. This keeps the frontend and backend same-origin, which avoids needing
# CORS in production and is the simplest correct setup for this project's size.
FROM node:22-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=3s --retries=3 CMD wget -qO- http://localhost/ > /dev/null || exit 1
