/** @type {import('next').NextConfig} */
const nextConfig = {
  // Habilita output standalone para Docker — Next.js copia apenas os arquivos
  // necessários para rodar em produção (node_modules mínimo + server.js).
  // Reduz o tamanho da imagem final de ~1GB para ~200MB.
  output: 'standalone',

  // Em dev local, redireciona /ws/* para o backend FastAPI (porta 8000).
  // Rotas de API normais (/api/*) são servidas pelo próprio Next.js (Route Handlers).
  // As rotas do FastAPI são proxyadas pelo handler catch-all [...path]/route.js
  // para garantir o encaminhamento correto de cookies de sessão.
  async rewrites() {
    const backendBase = process.env.FASTAPI_BASE_URL || 'http://localhost:8000'
    return {
      beforeFiles: [],
      afterFiles: [
        {
          source: '/ws/:path*',
          destination: `${backendBase}/ws/:path*`,
        },
      ],
      fallback: [],
    }
  },
};

export default nextConfig;
