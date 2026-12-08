-- =====================================================================
-- AutoGestor ERP - Carga Inicial de Dados (SQL Puro Idempotente)
-- =====================================================================

-- 1. FORNECEDORES
INSERT INTO fornecedores (nome, cnpj, telefone, email, ativo) VALUES
('Distribuidora Automotiva Nordeste Ltda', '11222333000181', '8133224455', 'vendas@autonordeste.com.br', TRUE),
('Bosch & Freios Peças S.A.', '22333444000172', '1140028922', 'pedidos@boschfreios.com.br', TRUE),
('LubriTech Óleos e Filtros Ltda', '33444555000163', '81988776655', 'comercial@lubritech.com.br', TRUE),
('Suspensão Total Atacadista', '44555666000154', '8737612030', 'contato@suspensaototal.com.br', TRUE)
ON CONFLICT (cnpj) DO NOTHING;

-- 2. CLIENTES
INSERT INTO clientes (nome, cpf_cnpj, telefone, email, ativo) VALUES
('Carlos Eduardo Almeida', '12345678909', '87999112233', 'carlos.almeida@email.com', TRUE),
('Mariana Ferreira Santos', '98765432100', '87988445566', 'mariana.santos@email.com', TRUE),
('Oficina Mecânica São Cristóvão Ltda', '55666777000145', '8737621100', 'oficina.saocristovao@email.com', TRUE),
('Transportadora Agreste Expresso', '66777888000136', '8737619988', 'frota@agresteexpresso.com.br', TRUE),
('Roberto Nascimento Silva', '45678912304', '87996554433', 'roberto.nsilva@email.com', TRUE)
ON CONFLICT (cpf_cnpj) DO NOTHING;

-- 3. PRODUTOS / PEÇAS (inclui 2 itens abaixo do mínimo para validar alertas)
INSERT INTO produtos (sku, nome, categoria, marca, preco_custo, preco_venda, estoque_atual, estoque_minimo, localizacao, ativo) VALUES
('FLT-101', 'Filtro de Óleo Motor 1.0/1.6', 'Filtros', 'Mann-Filter', 22.50, 45.00, 28, 10, 'Corredor A - Prat. 01', TRUE),
('FLT-102', 'Filtro de Ar do Motor', 'Filtros', 'Tecfil', 28.00, 54.90, 18, 8, 'Corredor A - Prat. 02', TRUE),
('FLT-103', 'Filtro de Combustível Flex', 'Filtros', 'Fram', 16.00, 34.00, 4, 10, 'Corredor A - Prat. 03', TRUE),
('LUB-201', 'Óleo Sintético 5W30 1L', 'Lubrificantes', 'Mobil', 34.00, 58.00, 40, 15, 'Corredor B - Prat. 01', TRUE),
('LUB-202', 'Óleo Semissintético 15W40 1L', 'Lubrificantes', 'Shell', 26.50, 46.00, 24, 12, 'Corredor B - Prat. 02', TRUE),
('FRD-301', 'Jogo Pastilha de Freio Dianteira', 'Freios', 'Cobreq', 68.00, 129.90, 12, 6, 'Corredor C - Prat. 01', TRUE),
('FRD-302', 'Par Disco de Freio Ventilado', 'Freios', 'Fremax', 145.00, 259.00, 3, 5, 'Corredor C - Prat. 02', TRUE),
('SUS-401', 'Amortecedor Dianteiro Turbogás', 'Suspensão', 'Cofap', 185.00, 319.90, 10, 4, 'Corredor D - Prat. 01', TRUE),
('SUS-402', 'Kit Batente e Coifa Amortecedor', 'Suspensão', 'Axios', 42.00, 82.00, 14, 6, 'Corredor D - Prat. 02', TRUE),
('IGN-501', 'Jogo de Velas de Ignição (4 un.)', 'Ignição', 'NGK', 54.00, 98.00, 16, 6, 'Corredor E - Prat. 01', TRUE),
('COR-601', 'Kit Correia Dentada + Tensor', 'Motor', 'Gates', 112.00, 199.00, 9, 4, 'Corredor E - Prat. 02', TRUE),
('ELE-701', 'Bateria Automotiva 60Ah', 'Elétrica', 'Moura', 295.00, 449.00, 7, 3, 'Setor B - Piso', TRUE)
ON CONFLICT (sku) DO NOTHING;

-- 4. MOVIMENTAÇÕES TRANSACIONAIS (Compras, Vendas, OS e Lançamentos Financeiros)
WITH
guard AS (
    SELECT 1 AS ok
    WHERE NOT EXISTS (
        SELECT 1 FROM lancamentos_financeiros WHERE descricao LIKE '[SEED]%'
    )
),
c1 AS (
    INSERT INTO compras (fornecedor_id, status, valor_total, observacao, usuario_email, data_compra)
    SELECT f.id, 'RECEBIDA', 1130.00, '[SEED] Reposição mensal de óleo e filtros', 'admin@autogestor.com', CURRENT_TIMESTAMP - INTERVAL '5 days'
    FROM fornecedores f, guard
    WHERE f.cnpj = '33444555000163'
    RETURNING id
),
ci1 AS (
    INSERT INTO compra_itens (compra_id, produto_id, quantidade, custo_unitario, subtotal)
    SELECT c1.id, p.id, v.qtd, v.custo, v.sub
    FROM c1
    CROSS JOIN (VALUES
        ('LUB-201', 20, 34.00, 680.00),
        ('FLT-101', 20, 22.50, 450.00)
    ) AS v(sku, qtd, custo, sub)
    JOIN produtos p ON p.sku = v.sku
),
mov_c1 AS (
    INSERT INTO movimentacoes_estoque (produto_id, tipo, quantidade, saldo_anterior, saldo_posterior, origem, origem_id, observacao, usuario_email, data_movimentacao)
    SELECT p.id, 'ENTRADA', v.qtd, v.ant, v.pos, 'COMPRA', c1.id, '[SEED] Recebimento Compra #' || c1.id, 'admin@autogestor.com', CURRENT_TIMESTAMP - INTERVAL '5 days'
    FROM c1
    CROSS JOIN (VALUES
        ('LUB-201', 20, 20, 40),
        ('FLT-101', 20, 8, 28)
    ) AS v(sku, qtd, ant, pos)
    JOIN produtos p ON p.sku = v.sku
),
fin_c1 AS (
    INSERT INTO lancamentos_financeiros (tipo, categoria, descricao, valor, status, data_vencimento, forma_pagamento, origem, origem_id, usuario_email)
    SELECT 'PAGAR', 'Compra de Mercadorias', '[SEED] Fatura Compra #' || c1.id || ' - LubriTech', 1130.00, 'PENDENTE', (CURRENT_DATE + INTERVAL '10 days')::date, 'Boleto/Prazo', 'COMPRA', c1.id, 'admin@autogestor.com'
    FROM c1
),
c2 AS (
    INSERT INTO compras (fornecedor_id, status, valor_total, observacao, usuario_email, data_compra)
    SELECT f.id, 'ABERTA', 1475.00, '[SEED] Pedido de baterias em trânsito', 'admin@autogestor.com', CURRENT_TIMESTAMP - INTERVAL '1 day'
    FROM fornecedores f, guard
    WHERE f.cnpj = '11222333000181'
    RETURNING id
),
ci2 AS (
    INSERT INTO compra_itens (compra_id, produto_id, quantidade, custo_unitario, subtotal)
    SELECT c2.id, p.id, 5, 295.00, 1475.00
    FROM c2
    JOIN produtos p ON p.sku = 'ELE-701'
),
v1 AS (
    INSERT INTO vendas (cliente_id, status, forma_pagamento, valor_total, observacao, usuario_email, data_venda)
    SELECT c.id, 'CONCLUIDA', 'PIX', 277.00, '[SEED] Troca de óleo completa balcão', 'admin@autogestor.com', CURRENT_TIMESTAMP - INTERVAL '3 days'
    FROM clientes c, guard
    WHERE c.cpf_cnpj = '12345678909'
    RETURNING id
),
vi1 AS (
    INSERT INTO venda_itens (venda_id, produto_id, quantidade, preco_unitario, subtotal)
    SELECT v1.id, p.id, v.qtd, v.preco, v.sub
    FROM v1
    CROSS JOIN (VALUES
        ('LUB-201', 4, 58.00, 232.00),
        ('FLT-101', 1, 45.00, 45.00)
    ) AS v(sku, qtd, preco, sub)
    JOIN produtos p ON p.sku = v.sku
),
mov_v1 AS (
    INSERT INTO movimentacoes_estoque (produto_id, tipo, quantidade, saldo_anterior, saldo_posterior, origem, origem_id, observacao, usuario_email, data_movimentacao)
    SELECT p.id, 'SAIDA', v.qtd, v.ant, v.pos, 'VENDA', v1.id, '[SEED] Saída Venda #' || v1.id, 'admin@autogestor.com', CURRENT_TIMESTAMP - INTERVAL '3 days'
    FROM v1
    CROSS JOIN (VALUES
        ('LUB-201', 4, 44, 40),
        ('FLT-101', 1, 29, 28)
    ) AS v(sku, qtd, ant, pos)
    JOIN produtos p ON p.sku = v.sku
),
fin_v1 AS (
    INSERT INTO lancamentos_financeiros (tipo, categoria, descricao, valor, status, data_vencimento, data_pagamento, forma_pagamento, origem, origem_id, usuario_email)
    SELECT 'RECEBER', 'Venda de Peças', '[SEED] Venda #' || v1.id || ' - Carlos Eduardo', 277.00, 'PAGO', (CURRENT_DATE - INTERVAL '3 days')::date, CURRENT_TIMESTAMP - INTERVAL '3 days', 'PIX', 'VENDA', v1.id, 'admin@autogestor.com'
    FROM v1
),
v2 AS (
    INSERT INTO vendas (cliente_id, status, forma_pagamento, valor_total, observacao, usuario_email, data_venda)
    SELECT c.id, 'CONCLUIDA', 'Boleto/Prazo', 1108.60, '[SEED] Pedido frota caminhões leves', 'admin@autogestor.com', CURRENT_TIMESTAMP - INTERVAL '2 days'
    FROM clientes c, guard
    WHERE c.cpf_cnpj = '66777888000136'
    RETURNING id
),
vi2 AS (
    INSERT INTO venda_itens (venda_id, produto_id, quantidade, preco_unitario, subtotal)
    SELECT v2.id, p.id, v.qtd, v.preco, v.sub
    FROM v2
    CROSS JOIN (VALUES
        ('FRD-301', 2, 129.90, 259.80),
        ('ELE-701', 1, 449.00, 449.00),
        ('LUB-201', 6, 58.00, 348.00),
        ('FLT-101', 1, 51.80, 51.80)
    ) AS v(sku, qtd, preco, sub)
    JOIN produtos p ON p.sku = v.sku
),
fin_v2 AS (
    INSERT INTO lancamentos_financeiros (tipo, categoria, descricao, valor, status, data_vencimento, forma_pagamento, origem, origem_id, usuario_email)
    SELECT 'RECEBER', 'Venda de Peças', '[SEED] Venda #' || v2.id || ' - Transportadora Agreste', 1108.60, 'PENDENTE', (CURRENT_DATE + INTERVAL '15 days')::date, 'Boleto/Prazo', 'VENDA', v2.id, 'admin@autogestor.com'
    FROM v2
),
os1 AS (
    INSERT INTO ordens_servico (cliente_id, veiculo_placa, veiculo_modelo, descricao_servico, valor_mao_obra, valor_pecas, valor_total, status, usuario_email, data_abertura, data_conclusao)
    SELECT c.id, 'RTA-4B21', 'VW Polo 1.6 MSI', '[SEED] Revisão sistema de ignição e freios dianteiros', 150.00, 227.90, 377.90, 'CONCLUIDA', 'admin@autogestor.com', CURRENT_TIMESTAMP - INTERVAL '4 days', CURRENT_TIMESTAMP - INTERVAL '4 days'
    FROM clientes c, guard
    WHERE c.cpf_cnpj = '55666777000145'
    RETURNING id
),
osi1 AS (
    INSERT INTO os_itens (os_id, produto_id, quantidade, preco_unitario, subtotal)
    SELECT os1.id, p.id, v.qtd, v.preco, v.sub
    FROM os1
    CROSS JOIN (VALUES
        ('FRD-301', 1, 129.90, 129.90),
        ('IGN-501', 1, 98.00, 98.00)
    ) AS v(sku, qtd, preco, sub)
    JOIN produtos p ON p.sku = v.sku
),
fin_os1 AS (
    INSERT INTO lancamentos_financeiros (tipo, categoria, descricao, valor, status, data_vencimento, data_pagamento, forma_pagamento, origem, origem_id, usuario_email)
    SELECT 'RECEBER', 'Ordem de Serviço', '[SEED] OS #' || os1.id || ' - Placa RTA-4B21', 377.90, 'PAGO', (CURRENT_DATE - INTERVAL '4 days')::date, CURRENT_TIMESTAMP - INTERVAL '4 days', 'Cartão Débito', 'ORDEM_SERVICO', os1.id, 'admin@autogestor.com'
    FROM os1
),
os2 AS (
    INSERT INTO ordens_servico (cliente_id, veiculo_placa, veiculo_modelo, descricao_servico, valor_mao_obra, valor_pecas, valor_total, status, usuario_email, data_abertura)
    SELECT c.id, 'PDX-9A10', 'Fiat Toro 1.8 Flex', '[SEED] Troca de óleo, filtro e diagnóstico elétrico', 90.00, 277.00, 367.00, 'ABERTA', 'admin@autogestor.com', CURRENT_TIMESTAMP - INTERVAL '2 hours'
    FROM clientes c, guard
    WHERE c.cpf_cnpj = '12345678909'
    RETURNING id
),
osi2 AS (
    INSERT INTO os_itens (os_id, produto_id, quantidade, preco_unitario, subtotal)
    SELECT os2.id, p.id, v.qtd, v.preco, v.sub
    FROM os2
    CROSS JOIN (VALUES
        ('LUB-201', 4, 58.00, 232.00),
        ('FLT-101', 1, 45.00, 45.00)
    ) AS v(sku, qtd, preco, sub)
    JOIN produtos p ON p.sku = v.sku
)
INSERT INTO lancamentos_financeiros (tipo, categoria, descricao, valor, status, data_vencimento, data_pagamento, forma_pagamento, origem, origem_id, usuario_email)
SELECT v.tipo, v.cat, v.descr, v.val, v.st, v.venc, v.pgto, v.forma, 'MANUAL', NULL, 'admin@autogestor.com'
FROM guard
CROSS JOIN (VALUES
    ('PAGAR', 'Aluguel e Condomínio', '[SEED] Aluguel Galpão Loja - Mês Atual', 1850.00, 'PAGO', (CURRENT_DATE - INTERVAL '2 days')::date, CURRENT_TIMESTAMP - INTERVAL '2 days', 'PIX'),
    ('PAGAR', 'Energia, Água e Internet', '[SEED] Energia Elétrica Oficina/Loja', 420.50, 'PENDENTE', (CURRENT_DATE - INTERVAL '1 day')::date, NULL::timestamp, 'Boleto/Prazo'),
    ('PAGAR', 'Impostos e Taxas', '[SEED] Guia DAS Simples Nacional', 615.00, 'PENDENTE', (CURRENT_DATE + INTERVAL '12 days')::date, NULL::timestamp, 'PIX')
) AS v(tipo, cat, descr, val, st, venc, pgto, forma);