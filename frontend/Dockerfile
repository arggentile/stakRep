FROM node:20-alpine

WORKDIR /app

# pnpm fijo a una versión estable y compatible (no "latest" para evitar sorpresas)
RUN corepack enable && corepack prepare pnpm@9.15.0 --activate

# Copiar primero manifests para cachear la capa de dependencias
COPY package.json pnpm-lock.yaml* ./

# Si hay lockfile usa frozen, si no genera uno nuevo
RUN if [ -f pnpm-lock.yaml ]; then \
      pnpm install --frozen-lockfile; \
    else \
      pnpm install; \
    fi

COPY . .

EXPOSE 3000

CMD ["pnpm", "dev"]
