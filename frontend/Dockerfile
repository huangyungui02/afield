FROM node:22-bookworm-slim AS development
WORKDIR /app
RUN corepack enable
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY . .
CMD ["pnpm", "dev", "--host", "0.0.0.0"]

FROM development AS build
ENV VITE_API_BASE_URL=""
RUN pnpm build

FROM caddy:2-alpine
COPY --from=build /app/build /srv
