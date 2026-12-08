# AutoGestor ERP — Sistema de Gestão para AutoPeças e Oficina

Sistema de Planejamento de Recursos Empresariais (ERP) desenvolvido para gestão integrada de loja de autopeças e serviços mecânicos, cobrindo cadastros, controle de estoque com rastreabilidade (Kardex), compras, vendas de balcão, ordens de serviço e fluxo financeiro.

## Tecnologias Utilizadas

- **Linguagem:** Python 3.13
- **Interface Web:** Streamlit
- **Banco de Dados:** PostgreSQL (hospedado no Supabase)
- **Driver de Conexão:** `psycopg2-binary`
- **Autenticação:** Google OAuth 2.0 nativo (`st.login()`)
- **Manipulação e Visualização de Dados:** Pandas

## Arquitetura do Projeto

O sistema segue uma arquitetura em camadas para separar responsabilidades de interface, regras de negócio e persistência:

```text
erp-autopecas/
├── app.py                      # Ponto de entrada, autenticação e roteamento
├── config/
│   ├── auth.py                 # Integração com Google OAuth e registro de usuários
│   └── database.py             # Pool de conexões e controle transacional PostgreSQL
├── repositories/               # Camada de acesso a dados (consultas SQL parametrizadas)
│   ├── cadastros_repo.py
│   ├── compras_repo.py
│   ├── estoque_repo.py
│   ├── financeiro_repo.py
│   ├── os_repo.py
│   ├── sql_helpers.py
│   └── vendas_repo.py
├── services/                   # Camada de regras de negócio e transações ACID
│   ├── cadastros_service.py
│   ├── compras_service.py
│   ├── estoque_service.py
│   ├── financeiro_service.py
│   ├── itens_helper.py
│   ├── os_service.py
│   └── vendas_service.py
├── views/                      # Camada de apresentação (interfaces Streamlit)
│   ├── cadastros_view.py
│   ├── compras_view.py
│   ├── componentes.py
│   ├── estoque_view.py
│   ├── financeiro_view.py
│   ├── os_view.py
│   ├── ui_helpers.py
│   └── vendas_view.py
├── sql/
│   ├── 01_schema.sql           # Criação das tabelas, restrições e índices
│   └── 02_seed.sql             # Carga inicial de dados para testes e demonstração
├── docs/
│   └── DOCUMENTACAO_TECNICA.md # Especificação arquitetural, modelagem e regras
└── requirements.txt            # Dependências Python
```

## Como Executar Localmente

1. **Clonar o repositório e criar o ambiente virtual:**
   ```bash
   git clone <URL_DO_REPOSITORIO>
   cd erp-autopecas
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. **Configurar as credenciais (`.streamlit/secrets.toml`):**
   Crie o arquivo `.streamlit/secrets.toml` (não versionado no Git) com a URI do PostgreSQL e as chaves do Google Cloud OAuth:
   ```toml
   [database]
   url = "postgresql://usuario:senha@host:5432/postgres"

   [auth]
   redirect_uri = "http://localhost:8501/oauth2callback"
   cookie_secret = "chave_aleatoria_segura"
   client_id = "SEU_CLIENT_ID.apps.googleusercontent.com"
   client_secret = "SEU_CLIENT_SECRET"
   server_metadata_url = "[https://accounts.google.com/.well-known/openid-configuration](https://accounts.google.com/.well-known/openid-configuration)"
   ```

3. **Inicializar o banco de dados:**
   Execute o script `sql/01_schema.sql` e, opcionalmente, `sql/02_seed.sql` no SQL Editor do PostgreSQL/Supabase.

4. **Iniciar a aplicação:**
   ```bash
   streamlit run app.py
   ```