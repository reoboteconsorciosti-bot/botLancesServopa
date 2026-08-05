# Documentação do Projeto: Automação Servopa (Bot & Painel Web)

## 📌 1. Visão Geral do Projeto
O **Painel de Automação Servopa** é um sistema completo desenvolvido para automatizar o envio e gerenciamento de lances no portal do Consórcio Servopa. O projeto evoluiu de um script local com GUI em Tkinter para uma solução web distribuída, escalável e conteinerizada via Docker/EasyPanel.

### Principais Destaques:
- **Automação Web Resiliente**: Selenium WebDriver (Firefox Headless) com mecanismos avançados de tratamento de erros, watchdog de execução e pré-checagem inteligente para evitar envios duplicados.
- **Painel Web Moderno**: Interface em Next.js / React permitindo acionamento de lances, monitoramento em tempo real (logs e transmissão de tela ao vivo via WebSockets), gestão de usuários com controle de perfil (admin/consultor) e logs de auditoria.
- **Inteligência no Tratamento de PDFs**: Leitura, validação, organização em duas passadas (quarentena/conflitos) e deduplicação de comprovantes de lance em formato PDF (`pdf_parser.py`).
- **Persistência Centralizada**: Todos os PDFs e o banco de dados SQLite residem no volume persistente no servidor, permitindo que qualquer usuário autenticado navegue e baixe comprovantes a qualquer momento.

---

## 🛠️ 2. Arquitetura do Sistema

O sistema é dividido em três camadas principais:

### 2.1. Backend API & Gerenciador de Processos (`web/`)
- **Tecnologia**: Python 3.10+, FastAPI, Uvicorn, SQLite, Starlette Sessions.
- **`web/main.py`**: Definição das rotas RESTful para autenticação, controle de processos, gestão de usuários, auditoria e download de arquivos PDF/ZIP.
- **`web/processo_manager.py`**: Gerenciador de processos em background que executa os trabalhos de automação em threads dedicadas e gerencia a concorrência (`MAX_CONCURRENT_PROCESSOS`).
- **`web/logging_router.py`**: Roteador WebSocket que faz streaming dos logs de execução em tempo real para os clientes conectados.
- **`web/db.py`**: Camada de banco de dados SQLite (`app.db`) com hashing seguro de senhas (PBKDF2-HMAC-SHA256) e histórico completo de auditoria.

### 2.2. Robô de Automação & Leitor PDF
- **`automacao_servopa_corrigido.py`**: Script mestre de automação responsável pelo fluxo completo (login no portal Servopa, navegação, inserção dos valores de lance, captura de erros e salvamento de comprovantes).
- **`pdf_parser.py`**: Módulo especializado para leitura de PDFs com `pypdf`, extração regex de grupo/cota/contrato, pré-checagem numérica de cotas já salvas e organização dos PDFs no destino final.
- **`locators.py`**: Centraliza os XPaths e seletores de elementos do portal Servopa.
- **`run_automacao.py`**: Interface de desktop legada desenvolvida em Tkinter (`sv-ttk`).

### 2.3. Frontend Web (`frontend/`)
- **Tecnologia**: Next.js (React), Tailwind CSS, Lucide Icons.
- **Páginas e Componentes**:
  - `Dashboard.jsx`: Monitoramento de processos ativos e envio de novos lances.
  - `ProcessoCard.jsx`: Cartão visual de cada processo com status, atalhos de pausa/retomada/parada, logs ao vivo e visualização da tela do robô.
  - `ScreenModal.jsx`: Modal de transmissão da tela do Firefox headless via WebSocket em tempo real.
  - `FilesPage.jsx`: Navegador de comprovantes PDF por consultor e mês, com download direto e geração de pacotes `.zip`.
  - `UsersPage.jsx` & Auditoria: Painel administrativo para gestão de acessos e monitoramento de logs de auditoria.

---

## ⚠️ 3. REGRAS OBRIGATÓRIAS E DIRETRIZES DE DESENVOLVIMENTO

### 3.1. Regra de Histórico Git e Resgate de Repositório

> [!IMPORTANT]
> **Histórico Reescrito no Repositório Remoto (`git push --force-with-lease`)**
> 
> Devido ao vazamento acidental de credenciais reais nos primeiros commits do projeto, o histórico do repositório remoto no GitHub foi completamente reescrito e enviado via `force-with-lease`.
> 
> **Consequência**: Os commits antigos (e.g., `966669a` para trás) foram eliminados e substituídos por um novo histórico com SHAs diferentes. Qualquer clone local que ainda esteja baseado na árvore antiga entrará em **divergência direta** se executar `git pull`. O Git tentará mesclar dois históricos incompatíveis, o que gera marcadores de conflito (`<<<<<<<` / `=======` / `>>>>>>>`) corrompendo scripts Python e arquivos de código.

#### 🔄 Procedimento Correto de Sincronização Local

O comando recomendado para ressincronizar o repositório local com a branch remota atualizada é:
```bash
git fetch origin && git reset --hard origin/main
```

##### Detalhamento Técnico do Comando:
1. `git fetch origin`: Atualiza as referências dos commits remotos no seu repositório local (`.git/`). Não altera nenhum arquivo do projeto. 100% seguro.
2. `git reset --hard origin/main`: Move forçadamente o ponteiro da branch `main` local para coincidir exatamente com o `origin/main` e sobrescreve todo o índice e os arquivos no disco.

> [!WARNING]
> **Atenção**: O parâmetro `--hard` é destrutivo! Ele descarta **sem pedir confirmação** qualquer commit local não enviado ou alterações não commitadas na sua área de trabalho.

##### 📋 Passos Seguros Recomendados Antes de Executar o Reset:
1. Verifique a situação atual da sua workspace:
   ```bash
   git status
   ```
2. **Se o resultado for `working tree clean` e não houver commits à frente**:
   Pode rodar o comando direto com segurança:
   ```bash
   git fetch origin && git reset --hard origin/main
   ```
3. **Se houver alterações não commitadas ou commits locais próprios**:
   Primeiro, crie um backup do seu trabalho em uma branch temporária:
   ```bash
   git branch meu-trabalho-salvo    # Salva o estado local atual em uma branch isolada
   git fetch origin
   git reset --hard origin/main     # Reseta a branch main para bater 100% com o remoto
   ```
   *O seu trabalho antigo permanecerá intacto na branch `meu-trabalho-salvo`, podendo ser comparado ou mesclado manualmente mais tarde.*

---

### 3.2. Regra de Armazenamento e Download de PDFs no EasyPanel

> [!IMPORTANT]
> **Gestão Centralizada de PDFs no Volume Persistente (`/data`)**
> 
> Com a migração da automação para o ambiente de servidor conteinerizado no **EasyPanel**, a retenção e o download dos arquivos PDF de protocolo de lance mudaram:
> 
> 1. **Armazenamento no Volume Persistente**:
>    - Todos os arquivos PDF baixados pelo robô são salvos no volume persistente do EasyPanel montado em `/data` (`/data/Lances/{consultor}`).
>    - Sem o volume `/data`, os comprovantes e o banco de dados `app.db` seriam destruídos a cada redeploy do container.
> 
> 2. **Download pela Interface Web (Frontend)**:
>    - Os arquivos PDF **não dependem mais de armazenamento no computador local do operador**.
>    - O download dos comprovantes é feito diretamente através do **Painel Web** (aba de Arquivos / Comprovantes).
>    - Qualquer usuário autenticado pode acessar a interface web a qualquer momento, visualizar a listagem por consultor/mês, baixar comprovantes individuais em PDF ou realizar o download consolidado em lote via arquivo `.zip`.

---

## 🚀 4. Como Executar o Projeto

### 4.1. Desenvolvimento Local (Backend + Frontend)

#### Backend (FastAPI):
1. Instale as dependências Python:
   ```bash
   pip install -r requirements.txt
   ```
2. Configure as variáveis de ambiente no arquivo `.env` (baseado em `.env.example`).
3. Inicie o servidor FastAPI:
   ```bash
   uvicorn web.main:app --reload --port 8000
   ```

#### Frontend (Next.js):
1. Acesse o diretório do frontend:
   ```bash
   cd frontend
   npm install
   ```
2. Execute o servidor de desenvolvimento:
   ```bash
   npm run dev
   ```
3. Acesse em seu navegador: `http://localhost:3000`.

---

## 🚢 5. Implantação (Deploy no EasyPanel)

Conforme detalhado no arquivo `DEPLOY.md`:
1. **Backend (Docker App)**:
   - Aponta para a raiz deste diretório usando o `Dockerfile`.
   - **Volume Persistente**: Monte um volume em `/data` (definindo `DATA_DIR=/data`).
   - Configure as variáveis obrigatórias (`SESSION_SECRET`, `CPF_CNPJ`, `SENHA`, `MAX_CONCURRENT_PROCESSOS`).
2. **Frontend (Node App)**:
   - Aponta para o subdiretório `frontend/`.
   - Build Command: `npm run build` | Start Command: `npm start`.
