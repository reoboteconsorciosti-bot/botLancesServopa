# Deploy no EasyPanel

Duas peças, dois "apps" no mesmo projeto EasyPanel:

1. **backend** — Docker, usa o `Dockerfile` na raiz do repo
2. **frontend** — Node/Nixpacks (sem Dockerfile), aponta pra pasta `frontend/`

> ⚠️ **O `Dockerfile` deste repo não foi testado com Docker de verdade ainda**
> (não há Docker instalado na máquina onde ele foi escrito). Antes de confiar
> em produção, rode `docker build .` uma vez — local ou já no EasyPanel — e
> confirme que o container sobe e o Firefox headless funciona.

---

## 1. Backend

**Tipo de app no EasyPanel:** Docker, Dockerfile na raiz (`/Dockerfile`), contexto = raiz do repo.

**Volume persistente (obrigatório):** monte um volume em `/data`. Sem isso, a cada
redeploy você perde: todos os PDFs de comprovante (`Lances/`), o banco de
usuários e auditoria (`app.db`) e os logs. `DATA_DIR=/data` já vem fixado no
Dockerfile.

**Variáveis de ambiente a definir no EasyPanel** (não suba um `.env` dentro da
imagem — configure pela UI):

| Variável | Valor |
|---|---|
| `SERVOPA_URL` | `https://www.consorcioservopa.com.br/vendas/login/` |
| `CPF_CNPJ` | seu CPF/CNPJ real |
| `SENHA` | sua senha real do Servopa |
| `WEB_USERNAME` / `WEB_PASSWORD` | só valem na primeiríssima subida (criam o admin inicial) |
| `SESSION_SECRET` | **obrigatório**, senão o servidor recusa subir. Gere com `python -c "import secrets; print(secrets.token_hex(32))"` |
| `MAX_CONCURRENT_PROCESSOS` | comece com `2` num servidor pequeno (cada processo = 1 Firefox headless, ~300-600MB de RAM) |
| `RETENTION_DAYS` | dias até apagar PDFs automaticamente (`0` desliga) |
| `FRONTEND_ORIGIN` | ver seção 3 (roteamento) |
| `SESSION_COOKIE_SAMESITE` / `SESSION_COOKIE_HTTPS_ONLY` | ver seção 3 |

**Não precisa definir** (já fixados no Dockerfile): `GECKODRIVER_PATH`,
`FIREFOX_BINARY_PATH`, `DATA_DIR`.

**Porta:** 8000. **Healthcheck:** `GET /api/me` (já configurado no Dockerfile).

---

## 2. Frontend

**Tipo de app no EasyPanel:** Node.js/Nixpacks (não Docker) — aponta pro
subdiretório `frontend/` do repo. Build command `npm run build`, start
command `npm start`, porta 3000.

**Variável de ambiente:**
- `NEXT_PUBLIC_API_BASE` — ver seção 3. Deixe **vazio** se seguir a opção
  recomendada (mesmo domínio); defina se usar subdomínios separados.

---

## 3. Como front e back se encontram (escolha uma)

### Opção A — mesmo domínio com rota por caminho (recomendada, é o que o código já espera por padrão)

No EasyPanel, os dois apps no mesmo domínio (`painel.suaempresa.com.br`), com
regra de caminho: `/api/*` e `/ws/*` → backend, resto → frontend.

- Backend: `FRONTEND_ORIGIN` pode ficar com o valor padrão (CORS nem entra em
  jogo — é tudo same-origin do ponto de vista do navegador).
- Frontend: `NEXT_PUBLIC_API_BASE` **vazio**.
- `SESSION_COOKIE_SAMESITE=lax`, `SESSION_COOKIE_HTTPS_ONLY=true` (o EasyPanel
  já serve com HTTPS).

### Opção B — subdomínios separados (mais simples de configurar no EasyPanel se a Opção A der trabalho)

`app.suaempresa.com.br` (frontend) e `api.suaempresa.com.br` (backend).

- Backend: `FRONTEND_ORIGIN=https://app.suaempresa.com.br`
- Frontend: `NEXT_PUBLIC_API_BASE=https://api.suaempresa.com.br`
- **Obrigatório** nesse caso: `SESSION_COOKIE_SAMESITE=none` e
  `SESSION_COOKIE_HTTPS_ONLY=true` (cookie cross-site exige `SameSite=None` +
  `Secure`, ou seja, HTTPS nos dois — o EasyPanel já cobre isso).

---

## 4. ⚠️ CAPTCHA em servidor headless (leia antes de ir pra produção)

O fluxo original (desktop) resolvia o CAPTCHA do Servopa **uma vez, manualmente**,
numa janela visível do Firefox, usando um perfil persistente que guardava a
sessão confiável depois disso. Num servidor headless **não existe janela pra
ninguém ver e resolver** — se o CAPTCHA aparecer, o processo simplesmente falha
(o código já detecta e reporta isso como erro, não trava silenciosamente, mas
também não há como intervir remotamente hoje).

Mitigação possível sem construir a funcionalidade de "assistir ao vivo e
intervir" (que não existe ainda): gerar um perfil do Firefox já autenticado
localmente (como foi feito no passado, ver `context_summary.txt`), copiá-lo
para dentro do volume `/data` do servidor, e apontar `FIREFOX_PROFILE_PATH`
para esse caminho. Não elimina o risco por completo (sessões expiram), mas
reduz bastante a frequência do problema.

---

## 5. Testar a imagem localmente antes de mandar pro EasyPanel

```
docker compose up --build
```

Sobe só o backend em `http://localhost:8000` (usa seu `.env` local, mas
sobrescreve os caminhos de Firefox/geckodriver para os do container — ver
`docker-compose.yml`). Rode o frontend à parte com `cd frontend && npm run dev`
apontando `NEXT_PUBLIC_API_BASE=http://localhost:8000`.
