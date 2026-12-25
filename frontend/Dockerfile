# Stage 1: build the static bundle with a clean, locked install.
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

# Stage 2: serve the bundle and proxy /api to the FastAPI service, as an unprivileged user.
# No secrets are baked in: the image contains only the static bundle and nginx configuration.
FROM nginx:1.27-alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx/main.conf /etc/nginx/nginx.conf
COPY nginx.conf /etc/nginx/conf.d/default.conf
RUN rm -f /etc/nginx/conf.d/default.conf.orig
USER 101:101
EXPOSE 8080
