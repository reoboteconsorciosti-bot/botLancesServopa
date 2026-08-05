/**
 * Proxy reverso para o FastAPI — captura todas as rotas /api/* que não
 * pertencem ao Next.js (/api/db/* tem route handlers próprios e tem
 * precedência por ser mais específico).
 *
 * Este proxy encaminha EXPLICITAMENTE:
 *   - Todos os headers originais (incluindo Cookie)
 *   - O corpo da requisição
 *   - Os headers da resposta do FastAPI (incluindo Set-Cookie)
 *
 * Isso resolve o problema do rewrite do Next.js/Turbopack não encaminhar
 * cookies para o destino do proxy.
 */

const FASTAPI_BASE = process.env.FASTAPI_BASE_URL || 'http://localhost:8000'

// Métodos suportados pelo proxy
const SUPPORTED_METHODS = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS', 'HEAD']

// Headers que NÃO devem ser encaminhados para o FastAPI
const HOP_BY_HOP_HEADERS = new Set([
  'connection', 'keep-alive', 'proxy-authenticate', 'proxy-authorization',
  'te', 'trailers', 'transfer-encoding', 'upgrade',
  'host', // o host muda para o FastAPI
])

async function proxyHandler(request, { params }) {
  const segments = (await params).path || []
  const pathname = '/api/' + segments.join('/')

  // Preserva a query string original
  const { search } = new URL(request.url)
  const targetUrl = `${FASTAPI_BASE}${pathname}${search}`

  // Copia os headers do browser, removendo apenas os hop-by-hop.
  // IMPORTANTE: O Starlette/itsdangerous (FastAPI) rejeita assinaturas de sessão
  // se o cookie contiver "=" URL-encoded como "%3D". Fazemos o replace para garantir
  // que o FastAPI receba o cookie no formato nativo correto.
  const forwardHeaders = new Headers()
  const incomingCookie = request.headers.get('cookie') || ''
  const decodedCookie = incomingCookie.replace(/%3D/g, '=')
  console.log(`[Proxy] Recebendo request para ${pathname}. Cookies do browser decodificados: "${decodedCookie}"`)

  for (const [key, value] of request.headers.entries()) {
    if (!HOP_BY_HOP_HEADERS.has(key.toLowerCase())) {
      if (key.toLowerCase() === 'cookie') {
        forwardHeaders.set(key, decodedCookie)
      } else {
        forwardHeaders.set(key, value)
      }
    }
  }

  // Corpo da requisição (para POST/PUT/PATCH)
  let body = undefined
  if (!['GET', 'HEAD', 'DELETE'].includes(request.method)) {
    body = await request.arrayBuffer()
  }

  console.log(`[Proxy] Encaminhando para ${targetUrl} com cookies: "${forwardHeaders.get('cookie') || ''}"`)

  // Encaminha para o FastAPI
  const upstreamRes = await fetch(targetUrl, {
    method: request.method,
    headers: forwardHeaders,
    body: body || undefined,
    // Necessário para que o Node.js não tente seguir redirecionamentos
    redirect: 'manual',
  })

  // Copia os headers da resposta do FastAPI para o browser
  const responseHeaders = new Headers()
  for (const [key, value] of upstreamRes.headers.entries()) {
    if (!HOP_BY_HOP_HEADERS.has(key.toLowerCase())) {
      responseHeaders.append(key, value)
    }
  }

  const responseBody = await upstreamRes.arrayBuffer()

  return new Response(responseBody, {
    status: upstreamRes.status,
    statusText: upstreamRes.statusText,
    headers: responseHeaders,
  })
}

export const GET = proxyHandler
export const POST = proxyHandler
export const PUT = proxyHandler
export const PATCH = proxyHandler
export const DELETE = proxyHandler
export const OPTIONS = proxyHandler
export const HEAD = proxyHandler
