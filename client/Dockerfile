# The website for the live server, served by Caddy.
# Step 1 builds the website. Step 2 copies only the finished files into a
# small Caddy image, so Node and the source code aren't in what we ship.
# The Caddyfile (how Caddy serves it) comes from deploy/docker-compose.yml.

# Step 1: build the website (the same as `npm run build`).
FROM node:22-alpine AS build
WORKDIR /app
# Install packages first, so Docker can reuse this step when only the code changes.
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

# Step 2: Caddy, with the built website in /srv.
FROM caddy:2.10-alpine
COPY --from=build /app/dist /srv
