# Builds the SPA, then serves it from nginx.
FROM node:22-alpine AS build

WORKDIR /app
COPY package*.json ./
RUN npm ci

COPY . .
# VITE_ variables are inlined at build time, so the API origin has to be known
# here rather than at container start.
ARG VITE_API_BASE_URL=""
ARG VITE_SITE_NAME=Yumgo
ARG VITE_FOUNDED_YEAR=2015
ARG VITE_REVIEW_COUNT=48217
ARG VITE_REVIEW_SCORE=4.8
ARG VITE_SUPPORT_EMAIL=yumgo.admin@gmail.com
RUN npm run build

FROM nginx:1.27-alpine
COPY --from=build /app/dist /var/www/yumgo
COPY ../deploy/errors /var/www/yumgo/errors
COPY ../deploy/nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80 443
