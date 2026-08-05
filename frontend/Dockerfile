# ─────────────────────────────────────────────────────────────────────────────
# Dockerfile — FRONTEND (Next.js + Prisma)
#
# IMPORTANTE: O contexto de build deve ser a RAIZ do repositório,
# e este Dockerfile deve ser especificado com -f:
#
#   docker build -t botlances-frontend -f frontend/Dockerfile .
#
# O contexto precisa ser a raiz porque o schema Prisma (prisma/schema.prisma)
# está na raiz e o Docker não pode acessar arquivos fora do contexto de build.
#
# No EasyPanel:
#   - Dockerfile Path: frontend/Dockerfile
#   - Build Context:   . (raiz do repositório)
#   - Porta:           3000
#   - Variáveis de ambiente obrigatórias:
#       DATABASE_URL          -> URL do PostgreSQL
#       JWT_SECRET            -> mínimo 32 chars aleatórios
#       FASTAPI_BASE_URL      -> URL interna do backend (ex: http://backend:8000)
#       FASTAPI_ADMIN_USERNAME-> admin
#       FASTAPI_ADMIN_PASSWORD-> senha do admin no FastAPI
# ─────────────────────────────────────────────────────────────────────────────

# ── Estágio 1: dependências ───────────────────────────────────────────────────
FROM node:22-alpine AS deps

WORKDIR /app

# Copia manifests de dependências do frontend
COPY frontend/package.json frontend/package-lock.json ./

# Copia schema Prisma (está na raiz do repo)
COPY prisma ./prisma

# Instala todas as dependências (inclui Prisma CLI)
RUN npm ci --prefer-offline

# Gera o Prisma Client compilado para Linux/Alpine
RUN npx prisma generate --schema=./prisma/schema.prisma


# ── Estágio 2: build ──────────────────────────────────────────────────────────
FROM node:22-alpine AS builder

WORKDIR /app

# Variáveis que o Next.js precisa em build-time.
# Passadas via --build-arg ou pelo painel do EasyPanel (não ficam no bundle
# — só NEXT_PUBLIC_* são embutidas no JavaScript do cliente).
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

# Copia o código-fonte do frontend
COPY frontend/ .

# Garante que o next.config.mjs encontra o schema Prisma correto
# (ele está em ../prisma/ relativo ao frontend, mas aqui já está em ./prisma/)
RUN npm run build


# ── Estágio 3: imagem de produção (mínima) ────────────────────────────────────
FROM node:22-alpine AS runner

WORKDIR /app

ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000

# Usuário não-root para segurança
RUN addgroup --system --gid 1001 nodejs && \
    adduser  --system --uid 1001 nextjs

# Output standalone do Next.js: apenas o necessário para rodar
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static     ./.next/static
COPY --from=builder --chown=nextjs:nodejs /app/public           ./public 2>/dev/null || true

# Prisma Client (engine binário para Linux)
COPY --from=deps    --chown=nextjs:nodejs /app/node_modules/.prisma  ./node_modules/.prisma
COPY --from=deps    --chown=nextjs:nodejs /app/node_modules/@prisma  ./node_modules/@prisma
COPY --from=builder --chown=nextjs:nodejs /app/prisma                ./prisma

USER nextjs

EXPOSE 3000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD wget -qO- http://localhost:3000/api/db/me || exit 1

# server.js é gerado automaticamente pelo output standalone do Next.js
CMD ["node", "server.js"]
