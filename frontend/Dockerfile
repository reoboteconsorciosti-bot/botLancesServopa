# ─────────────────────────────────────────────────────────────────────────────
# Dockerfile — FRONTEND (Next.js + Prisma)
# Contexto de build: raiz do repositório  (EasyPanel: -f frontend/Dockerfile .)
# ─────────────────────────────────────────────────────────────────────────────

# ── Estágio 1: dependências ───────────────────────────────────────────────────
FROM node:22-alpine AS deps

WORKDIR /app

# Copia arquivos de dependência do frontend a partir da raiz do repositório
COPY frontend/package.json frontend/package-lock.json ./

# Copia pasta do Prisma da raiz do repositório
COPY prisma ./prisma

# Instala todas as dependências (inclui Prisma CLI)
RUN npm install --prefer-offline

# Gera o Prisma Client compilado para Linux/Alpine
RUN npx prisma generate --schema=./prisma/schema.prisma


# ── Estágio 2: build ──────────────────────────────────────────────────────────
FROM node:22-alpine AS builder

WORKDIR /app

ARG DATABASE_URL
ARG JWT_SECRET
ARG FASTAPI_BASE_URL=http://backend:8000
ARG FASTAPI_ADMIN_USERNAME=admin
ARG FASTAPI_ADMIN_PASSWORD

ENV DATABASE_URL=$DATABASE_URL \
    JWT_SECRET=$JWT_SECRET \
    FASTAPI_BASE_URL=$FASTAPI_BASE_URL \
    FASTAPI_ADMIN_USERNAME=$FASTAPI_ADMIN_USERNAME \
    FASTAPI_ADMIN_PASSWORD=$FASTAPI_ADMIN_PASSWORD \
    NEXT_TELEMETRY_DISABLED=1

# Copia dependências já resolvidas (node_modules + Prisma client Linux)
COPY --from=deps /app/node_modules ./node_modules
COPY --from=deps /app/prisma       ./prisma

# Copia todo o código da pasta frontend para a raiz de trabalho /app
COPY frontend/ .

# Garante que public/ exista mesmo que o projeto não tenha ativos públicos
RUN mkdir -p ./public

RUN npm run build


# ── Estágio 3: imagem de produção (mínima) ────────────────────────────────────
FROM node:22-alpine AS runner

WORKDIR /app

ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000 \
    HOSTNAME=0.0.0.0

# Usuário não-root para segurança
RUN addgroup --system --gid 1001 nodejs && \
    adduser  --system --uid 1001 nextjs

# Output standalone do Next.js
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static     ./.next/static
COPY --from=builder --chown=nextjs:nodejs /app/public           ./public

# Prisma Client (engine binário para Linux)
COPY --from=deps    --chown=nextjs:nodejs /app/node_modules/.prisma  ./node_modules/.prisma
COPY --from=deps    --chown=nextjs:nodejs /app/node_modules/@prisma  ./node_modules/@prisma
COPY --from=builder --chown=nextjs:nodejs /app/prisma                ./prisma

USER nextjs

EXPOSE 3000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD wget -qO- http://localhost:3000/api/db/me || exit 1

CMD ["node", "server.js"]
