-- =====================================================================
-- AutoGestor ERP - Gestão de AutoPeças
-- Schema PostgreSQL (Supabase) - idempotente
-- =====================================================================

-- ---------------------------------------------------------------------
-- USUÁRIOS (preenchida automaticamente no login via Google OAuth)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS usuarios (
    id              SERIAL PRIMARY KEY,
    email           VARCHAR(150) UNIQUE NOT NULL,
    nome            VARCHAR(150),
    ultimo_acesso   TIMESTAMP,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ---------------------------------------------------------------------
-- CADASTROS
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS fornecedores (
    id          SERIAL PRIMARY KEY,
    nome        VARCHAR(150) NOT NULL,
    cnpj        VARCHAR(18) UNIQUE,
    telefone    VARCHAR(20),
    email       VARCHAR(150),
    ativo       BOOLEAN DEFAULT TRUE,
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS clientes (
    id          SERIAL PRIMARY KEY,
    nome        VARCHAR(150) NOT NULL,
    cpf_cnpj    VARCHAR(18) UNIQUE,
    telefone    VARCHAR(20),
    email       VARCHAR(150),
    ativo       BOOLEAN DEFAULT TRUE,
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS produtos (
    id              SERIAL PRIMARY KEY,
    sku             VARCHAR(50) UNIQUE NOT NULL,
    nome            VARCHAR(150) NOT NULL,
    categoria       VARCHAR(50) NOT NULL,
    marca           VARCHAR(50),
    preco_custo     NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (preco_custo >= 0),
    preco_venda     NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (preco_venda >= 0),
    estoque_atual   INTEGER NOT NULL DEFAULT 0 CHECK (estoque_atual >= 0),
    estoque_minimo  INTEGER NOT NULL DEFAULT 5 CHECK (estoque_minimo >= 0),
    localizacao     VARCHAR(50),
    ativo           BOOLEAN DEFAULT TRUE,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ---------------------------------------------------------------------
-- COMPRAS
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS compras (
    id              SERIAL PRIMARY KEY,
    fornecedor_id   INTEGER NOT NULL REFERENCES fornecedores(id) ON DELETE RESTRICT,
    status          VARCHAR(20) NOT NULL DEFAULT 'ABERTA'
                    CHECK (status IN ('ABERTA', 'RECEBIDA', 'CANCELADA')),
    valor_total     NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (valor_total >= 0),
    observacao      TEXT,
    usuario_email   VARCHAR(150) NOT NULL,
    data_compra     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS compra_itens (
    id              SERIAL PRIMARY KEY,
    compra_id       INTEGER NOT NULL REFERENCES compras(id) ON DELETE CASCADE,
    produto_id      INTEGER NOT NULL REFERENCES produtos(id) ON DELETE RESTRICT,
    quantidade      INTEGER NOT NULL CHECK (quantidade > 0),
    custo_unitario  NUMERIC(12,2) NOT NULL CHECK (custo_unitario >= 0),
    subtotal        NUMERIC(12,2) NOT NULL CHECK (subtotal >= 0),
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ---------------------------------------------------------------------
-- VENDAS
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS vendas (
    id               SERIAL PRIMARY KEY,
    cliente_id       INTEGER REFERENCES clientes(id) ON DELETE RESTRICT, -- NULL = venda balcão
    status           VARCHAR(20) NOT NULL DEFAULT 'CONCLUIDA'
                     CHECK (status IN ('CONCLUIDA', 'CANCELADA')),
    forma_pagamento  VARCHAR(30) NOT NULL,
    valor_total      NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (valor_total >= 0),
    observacao       TEXT,
    usuario_email    VARCHAR(150) NOT NULL,
    data_venda       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS venda_itens (
    id              SERIAL PRIMARY KEY,
    venda_id        INTEGER NOT NULL REFERENCES vendas(id) ON DELETE CASCADE,
    produto_id      INTEGER NOT NULL REFERENCES produtos(id) ON DELETE RESTRICT,
    quantidade      INTEGER NOT NULL CHECK (quantidade > 0),
    preco_unitario  NUMERIC(12,2) NOT NULL CHECK (preco_unitario >= 0),
    subtotal        NUMERIC(12,2) NOT NULL CHECK (subtotal >= 0),
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ---------------------------------------------------------------------
-- ORDENS DE SERVIÇO
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ordens_servico (
    id                 SERIAL PRIMARY KEY,
    cliente_id         INTEGER NOT NULL REFERENCES clientes(id) ON DELETE RESTRICT,
    veiculo_placa      VARCHAR(15) NOT NULL,
    veiculo_modelo     VARCHAR(100) NOT NULL,
    descricao_servico  TEXT NOT NULL,
    valor_mao_obra     NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (valor_mao_obra >= 0),
    valor_pecas        NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (valor_pecas >= 0),
    valor_total        NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (valor_total >= 0),
    status             VARCHAR(20) NOT NULL DEFAULT 'ABERTA'
                       CHECK (status IN ('ABERTA', 'CONCLUIDA', 'CANCELADA')),
    usuario_email      VARCHAR(150) NOT NULL,
    data_abertura      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    data_conclusao     TIMESTAMP,
    created_at         TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_os_data_conclusao
        CHECK (data_conclusao IS NULL OR data_conclusao >= data_abertura)
);

CREATE TABLE IF NOT EXISTS os_itens (
    id              SERIAL PRIMARY KEY,
    os_id           INTEGER NOT NULL REFERENCES ordens_servico(id) ON DELETE CASCADE,
    produto_id      INTEGER NOT NULL REFERENCES produtos(id) ON DELETE RESTRICT,
    quantidade      INTEGER NOT NULL CHECK (quantidade > 0),
    preco_unitario  NUMERIC(12,2) NOT NULL CHECK (preco_unitario >= 0),
    subtotal        NUMERIC(12,2) NOT NULL CHECK (subtotal >= 0),
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ---------------------------------------------------------------------
-- ESTOQUE (kardex / histórico de movimentações)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS movimentacoes_estoque (
    id                 SERIAL PRIMARY KEY,
    produto_id         INTEGER NOT NULL REFERENCES produtos(id) ON DELETE RESTRICT,
    tipo               VARCHAR(20) NOT NULL
                       CHECK (tipo IN ('ENTRADA', 'SAIDA', 'AJUSTE')),
    quantidade         INTEGER NOT NULL CHECK (quantidade > 0),
    saldo_anterior     INTEGER NOT NULL CHECK (saldo_anterior >= 0),
    saldo_posterior    INTEGER NOT NULL CHECK (saldo_posterior >= 0),
    origem             VARCHAR(30) NOT NULL
                       CHECK (origem IN ('COMPRA', 'VENDA', 'ORDEM_SERVICO', 'AJUSTE_MANUAL')),
    origem_id          INTEGER,
    observacao         TEXT,
    usuario_email      VARCHAR(150) NOT NULL,
    data_movimentacao  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ---------------------------------------------------------------------
-- FINANCEIRO (contas a pagar / receber)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS lancamentos_financeiros (
    id               SERIAL PRIMARY KEY,
    tipo             VARCHAR(20) NOT NULL CHECK (tipo IN ('PAGAR', 'RECEBER')),
    categoria        VARCHAR(50) NOT NULL,
    descricao        TEXT NOT NULL,
    valor            NUMERIC(12,2) NOT NULL CHECK (valor > 0),
    status           VARCHAR(20) NOT NULL DEFAULT 'PENDENTE'
                     CHECK (status IN ('PENDENTE', 'PAGO', 'CANCELADO')),
    data_vencimento  DATE NOT NULL,
    data_pagamento   TIMESTAMP,
    forma_pagamento  VARCHAR(30),
    origem           VARCHAR(30) NOT NULL DEFAULT 'MANUAL'
                     CHECK (origem IN ('COMPRA', 'VENDA', 'ORDEM_SERVICO', 'MANUAL')),
    origem_id        INTEGER,
    usuario_email    VARCHAR(150) NOT NULL,
    created_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- =====================================================================
-- ÍNDICES
-- =====================================================================
-- Cadastros
CREATE INDEX IF NOT EXISTS idx_fornecedores_nome      ON fornecedores (nome);
CREATE INDEX IF NOT EXISTS idx_clientes_nome          ON clientes (nome);
CREATE INDEX IF NOT EXISTS idx_produtos_nome          ON produtos (nome);
CREATE INDEX IF NOT EXISTS idx_produtos_categoria     ON produtos (categoria);

-- Compras
CREATE INDEX IF NOT EXISTS idx_compras_fornecedor     ON compras (fornecedor_id);
CREATE INDEX IF NOT EXISTS idx_compras_data           ON compras (data_compra);
CREATE INDEX IF NOT EXISTS idx_compras_status         ON compras (status);
CREATE INDEX IF NOT EXISTS idx_compra_itens_compra    ON compra_itens (compra_id);
CREATE INDEX IF NOT EXISTS idx_compra_itens_produto   ON compra_itens (produto_id);

-- Vendas
CREATE INDEX IF NOT EXISTS idx_vendas_cliente         ON vendas (cliente_id);
CREATE INDEX IF NOT EXISTS idx_vendas_data            ON vendas (data_venda);
CREATE INDEX IF NOT EXISTS idx_vendas_status          ON vendas (status);
CREATE INDEX IF NOT EXISTS idx_venda_itens_venda      ON venda_itens (venda_id);
CREATE INDEX IF NOT EXISTS idx_venda_itens_produto    ON venda_itens (produto_id);

-- Ordens de serviço
CREATE INDEX IF NOT EXISTS idx_os_cliente             ON ordens_servico (cliente_id);
CREATE INDEX IF NOT EXISTS idx_os_status              ON ordens_servico (status);
CREATE INDEX IF NOT EXISTS idx_os_placa               ON ordens_servico (veiculo_placa);
CREATE INDEX IF NOT EXISTS idx_os_data_abertura       ON ordens_servico (data_abertura);
CREATE INDEX IF NOT EXISTS idx_os_itens_os            ON os_itens (os_id);
CREATE INDEX IF NOT EXISTS idx_os_itens_produto       ON os_itens (produto_id);

-- Estoque
CREATE INDEX IF NOT EXISTS idx_mov_estoque_produto    ON movimentacoes_estoque (produto_id);
CREATE INDEX IF NOT EXISTS idx_mov_estoque_data       ON movimentacoes_estoque (data_movimentacao);
CREATE INDEX IF NOT EXISTS idx_mov_estoque_origem     ON movimentacoes_estoque (origem, origem_id);

-- Financeiro
CREATE INDEX IF NOT EXISTS idx_lanc_tipo_status       ON lancamentos_financeiros (tipo, status);
CREATE INDEX IF NOT EXISTS idx_lanc_vencimento        ON lancamentos_financeiros (data_vencimento);
CREATE INDEX IF NOT EXISTS idx_lanc_origem            ON lancamentos_financeiros (origem, origem_id);
