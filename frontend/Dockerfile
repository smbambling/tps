# Production image: the site is built here and served by unprivileged nginx. Node is only in
# the build stage. Development keeps the Vite dev server (docker-compose.yml's `frontend`).
FROM node:22 AS build
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.29-alpine
COPY docker/default.conf /etc/nginx/conf.d/default.conf
COPY --chmod=0755 docker/05-api-proxy.sh /docker-entrypoint.d/05-api-proxy.sh
COPY --from=build /src/dist /usr/share/nginx/html
EXPOSE 8080
