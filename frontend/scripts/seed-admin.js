/**
 * Script de seed — cria o usuário admin inicial no PostgreSQL (Prisma).
 * Execute com: node scripts/seed-admin.js
 *
 * Apague ou desative este arquivo após o primeiro uso em produção.
 */

const { PrismaClient } = require('@prisma/client')
const bcrypt = require('bcryptjs')

const prisma = new PrismaClient()

async function main() {
  const email = 'admin@servopa.com'
  const password = 'Admin@1234'
  const name = 'Administrador'
  const role = 'admin'

  const hash = await bcrypt.hash(password, 12)

  const user = await prisma.user.upsert({
    where: { email },
    update: { password: hash, role, name },
    create: { email, password: hash, name, role },
  })

  console.log('✅ Usuário admin criado/atualizado com sucesso:')
  console.log(`   Nome  : ${user.name}`)
  console.log(`   E-mail: ${user.email}`)
  console.log(`   Papel : ${user.role}`)
  console.log(`   Senha : ${password}  ← troque após o primeiro login!`)
}

main()
  .catch((e) => { console.error('❌ Erro:', e); process.exit(1) })
  .finally(() => prisma.$disconnect())
