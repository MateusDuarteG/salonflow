Markdown
# SalonFlow

Plataforma multi-tenant de gestão e agendamento desenvolvida para barbearias, estúdios e salões, com isolamento de dados por empresa e unidade, agendamento público online, painel operacional e console central de **Super Admin** para provisionamento e controle de assinaturas/trials.

## Visão Geral

O SalonFlow foi projetado para operar em dois ambientes integrados:

- **Painel de Gestão (`/`):** visão geral com métricas do dia, comparativo com a semana passada e série dos últimos 7 dias, quadro de atendimentos (Kanban com arrastar e soltar e lembrete via WhatsApp), agenda, clientes, profissionais, serviços, unidades e configurações.
- **Agendamento Público (`/cliente`, `/agendar`, `/cliente.html`):** página pública por unidade para consulta de serviços/profissionais, verificação de horários ocupados no dia e solicitação de agendamento.
- **Painel Super Admin (`/super-admin`):** console restrito para criação de novas empresas/clientes, definição de modalidade (`Teste Grátis — 7 dias`, `Teste Grátis — 15 dias` ou `Assinatura Ativa`), acompanhamento de vencimentos e último login, além de ações para ativar assinatura fixa, estender trials (`+7d trial`, `+15d trial`) ou suspender/reativar contas.

## Arquitetura e Segurança Multi-Tenant

- **Isolamento por empresa (`company_id`) e unidade (`unit_id`):** consultas administrativas filtram os registros pela empresa da sessão ativa e respeitam as regras de unidade e compartilhamento de catálogo.
- **Sem cadastro público aberto:** a rota `/register` não libera criação livre de contas; usuários sem sessão vão para `/login` e o Super Admin é direcionado para `/super-admin`.
- **Controle de acesso ao Super Admin:** validado via `super_admin_required` e `is_super_admin`, combinando a `role == "super_admin"` com a variável de ambiente `SUPER_ADMIN_EMAILS`.
- **Atalho condicional na interface:** o link para `/super-admin` no menu lateral do painel principal é exibido apenas quando `/api/me` confirma `is_super_admin: true` para a sessão autenticada, preservando o layout e o rodapé da barra lateral.
- **Controle de ciclo de vida e trial:** empresas em período `trial` possuem `trial_days` e `trial_expires_at`; contas inativas/suspensas ou com trial expirado são bloqueadas no login para usuários não Super Admin.

## Stack Tecnológica

- **Backend:** Python, Flask, Flask-SQLAlchemy, Werkzeug Security, Gunicorn, python-dotenv
- **Banco de Dados:** PostgreSQL (Supabase em produção) e SQLite em desenvolvimento local
- **Frontend:** HTML5, CSS3, JavaScript (Vanilla JS com consumo de APIs REST via `fetch`)
- **Hospedagem / Deploy:** Render (`gunicorn app:app`)

## Estrutura do Projeto

- `app.py` — modelos (`Company`, `Unit`, `User`, `Client`, `Professional`, `Service`, `Appointment`, `CompanySetting`), autenticação, regras multi-tenant, rotas de agendamento público e endpoints `/api/super-admin/*`.
- `templates/` — `index.html`, `login.html`, `cliente.html` e `super_admin.html`.
- `static/` — `app.js`, `auth.js`, `client.js` e `styles.css`.
- `postgres_constraints.sql` — constraints e ajustes estruturais para PostgreSQL.
- `requirements.txt` — dependências Python do projeto.

## Variáveis de Ambiente

Configure as variáveis no `.env` local e no painel do **Render** (lembrando de salvar e aguardar o deploy ficar `Live`):

| Variável | Descrição | Exemplo |
| :--- | :--- | :--- |
| `SECRET_KEY` | Chave secreta da sessão Flask | `sua-chave-secreta-forte` |
| `DATABASE_URL` | String de conexão do banco (PostgreSQL ou SQLite) | `postgresql://usuario:senha@host:5432/db` |
| `SUPER_ADMIN_EMAILS` | E-mails autorizados como Super Admin (separados por vírgula) | `admin@seudominio.com` |
| `COOKIE_SECURE` | Define `SESSION_COOKIE_SECURE` (`true` em HTTPS em produção) | `true` |
| `FLASK_DEBUG` | Ativa ou desativa o modo debug local | `false` |

## Como Rodar Localmente

1. Crie e ative um ambiente virtual e instale as dependências:

   ```bash
   python -m venv .venv
   # Windows (PowerShell):
   .venv\Scripts\Activate.ps1
   # Linux/macOS:
   source .venv/bin/activate

   pip install -r requirements.txt
Configure o arquivo .env na raiz do projeto com SECRET_KEY, DATABASE_URL e SUPER_ADMIN_EMAILS.

Inicie a aplicação:

Bash
python app.py
Acesse http://127.0.0.1:5000/login para entrar ou http://127.0.0.1:5000/cliente para testar o agendamento público.

Deploy no Render
Build Command: pip install -r requirements.txt

Start Command: gunicorn app:app

Após alterar variáveis de ambiente no Render, confirme o salvamento e verifique nos logs se o Gunicorn subiu sem erros antes de testar /login e /super-admin.


Quer ajustar algum detalhe específico nesse `README.md` — como incluir instruções de seed inicial ou prints/seção de roadmap para as próximas versões?