### Diagrama Entidade-Relacionamento (MER)

```text
+---------------+       1:N       +---------------+       1:N       +-------------------+
| FORNECEDORES  |---------------->|    COMPRAS    |---------------->|   COMPRA_ITENS    |
+---------------+                 +---------------+                 +-------------------+
                                                                              | N:1
                                                                              v
+---------------+       1:N       +---------------+       1:N       +-------------------+
|   CLIENTES    |---------------->|    VENDAS     |---------------->|    VENDA_ITENS    |
+---------------+                 +---------------+                 +-------------------+
        |                                                                     | N:1
        | 1:N                                                                 v
        v                                                           +-------------------+
+---------------+       1:N       +---------------+       N:1       |     PRODUTOS      |
|ORDENS_SERVICO |---------------->|   OS_ITENS    |---------------->|  (Estoque/Preços) |
+---------------+                 +---------------+                 +-------------------+
                                                                              | 1:N
+---------------+                 +-----------------------+                   v
|   USUARIOS    |                 |LANCAMENTOS_FINANCEIROS|         +-------------------+
| (Google OAuth)|                 |  (Pagar / Receber)    |         |MOVIMENTACOES_EST. |
+---------------+                 +-----------------------+         |     (Kardex)      |
                                                                    +-------------------+
```

# Documentação Técnica — AutoGestor ERP

## 1. Visão Geral do Sistema

O AutoGestor ERP é uma aplicação web desenvolvida para gerenciar as operações centrais de uma loja de autopeças com oficina mecânica integrada. O sistema centraliza o controle cadastral, a movimentação física de mercadorias e os reflexos financeiros decorrentes das operações de compra, venda e prestação de serviços.

### Objetivos Principais
- Garantir integridade entre o estoque físico e os registros contábeis/financeiros por meio de operações transacionais.
- Manter rastreabilidade completa de entradas e saídas de peças (Kardex) vinculadas ao usuário responsável e ao documento de origem.
- Automatizar a geração de contas a pagar e a receber a partir dos módulos operacionais.

---

## 2. Arquitetura da Aplicação

A aplicação adota uma arquitetura em camadas sobre Python e Streamlit, isolando a interface gráfica das regras de negócio e do acesso ao banco de dados relacional PostgreSQL:

1. **Camada de Apresentação (`views/`):** Responsável pela renderização dos componentes visuais, filtros, formulários, validação inicial de entrada e gerenciamento de estado de sessão (`st.session_state`). Não contém instruções SQL diretas.
2. **Camada de Serviços (`services/`):** Concentra as regras de negócio, validações de domínio (CPF/CNPJ, saldos mínimos, status válidos), cálculos financeiros e coordenação de transações atômicas entre múltiplos repositórios.
3. **Camada de Repositórios (`repositories/`):** Encapsula todas as consultas e comandos SQL utilizando parâmetros preparados (`%s`) contra injeção de SQL e bloqueio pessimista (`SELECT ... FOR UPDATE`) em operações críticas de estoque e baixa financeira.
4. **Camada de Configuração (`config/`):** Gerencia a conexão com o banco de dados PostgreSQL via `psycopg2` com contexto transacional (`get_connection()`) e o fluxo de autenticação OAuth 2.0 (`auth.py`).

---

## 3. Modelagem de Dados

O banco de dados relacional é composto por 12 tabelas normalizadas, integradas por chaves estrangeiras e restrições de domínio (`CHECK` e `UNIQUE`):

### 3.1 Autenticação e Cadastros Base
- **`usuarios`:** Armazena `id`, `email` (único), `nome` e `ultimo_acesso`, sincronizados automaticamente após o login via Google.
- **`fornecedores`:** Cadastro de distribuidores e fabricantes (`id`, `nome`, `cnpj` único, `telefone`, `email`, `ativo`).
- **`clientes`:** Cadastro de clientes de balcão, oficinas parceiras e frotistas (`id`, `nome`, `cpf_cnpj` único, `telefone`, `email`, `ativo`).
- **`produtos`:** Catálogo de peças automotivas (`id`, `sku` único, `nome`, `categoria`, `marca`, `preco_custo`, `preco_venda`, `estoque_atual`, `estoque_minimo`, `localizacao`, `ativo`).

### 3.2 Operações Comerciais e Oficina
- **`compras` e `compra_itens`:** Registra pedidos de reposição vinculados a um fornecedor (`fornecedor_id`), controlando os estados `ABERTA`, `RECEBIDA` e `CANCELADA`, além dos itens adquiridos e custos unitários.
- **`vendas` e `venda_itens`:** Registra vendas de balcão vinculadas opcionalmente a um cliente (`cliente_id`), forma de pagamento, valor total e status (`CONCLUIDA` ou `CANCELADA`).
- **`ordens_servico` e `os_itens`:** Registra atendimentos da oficina mecânica contendo identificação do veículo (`veiculo_placa`, `veiculo_modelo`), descrição técnica, valor de mão de obra, valor de peças, valor total e status (`ABERTA`, `CONCLUIDA`, `CANCELADA`).

### 3.3 Rastreabilidade de Estoque e Financeiro
- **`movimentacoes_estoque`:** Histórico auditável (Kardex) de toda alteração de saldo (`tipo`: `ENTRADA`, `SAIDA`, `AJUSTE`), registrando `saldo_anterior`, `saldo_posterior`, `origem` (`COMPRA`, `VENDA`, `ORDEM_SERVICO`, `AJUSTE_MANUAL`), `origem_id` e `usuario_email`.
- **`lancamentos_financeiros`:** Centraliza contas a pagar (`PAGAR`) e a receber (`RECEBER`), categoria, descrição, valor, status (`PENDENTE`, `PAGO`, `CANCELADO`), `data_vencimento`, `data_pagamento`, `forma_pagamento` e vínculo com o documento gerador (`origem` e `origem_id`).

---

## 4. Regras de Negócio e Fluxos de Integração

Todas as operações que alteram mais de uma tabela executam dentro de um único bloco transacional (`with get_connection() as conn:`), assegurando atomicidade (commit integral ou rollback em caso de falha).

### 4.1 Controle de Estoque e Prevenção de Saldo Negativo
- Toda movimentação bloqueia a linha do produto (`FOR UPDATE`) antes de calcular o novo saldo.
- Saídas por venda, ordem de serviço ou ajuste manual validam previamente se `estoque_atual >= quantidade`. Caso contrário, a operação é interrompida e a transação sofre rollback completo.

### 4.2 Fluxo de Compras
- Uma compra pode ser registrada como `ABERTA` (sem impacto imediato) ou `RECEBIDA`.
- Ao efetivar o recebimento, o sistema atualiza o status da compra, registra `ENTRADA` no estoque para cada item, atualiza o `preco_custo` do produto com o último custo praticado e gera automaticamente uma conta a pagar (`PAGAR`, status `PENDENTE`) vinculada à compra.

### 4.3 Fluxo de Vendas e Ordens de Serviço
- **Vendas:** Ao finalizar uma venda, o sistema valida o estoque de todos os itens, registra a saída no Kardex e cria o lançamento financeiro (`RECEBER`). Formas de pagamento à vista (`Dinheiro`, `PIX`, `Cartão Débito`) geram lançamentos já liquidados (`PAGO`), enquanto vendas a prazo (`Cartão Crédito`, `Boleto/Prazo`) geram títulos pendentes (`PENDENTE`). O cancelamento estorna as peças ao estoque e cancela o título financeiro.
- **Ordens de Serviço:** Podem ser abertas em andamento (`ABERTA`, sem baixa de peças) e concluídas posteriormente. Na conclusão, as peças aplicadas são baixadas do estoque e o valor total (mão de obra + peças) gera automaticamente o título a receber.

### 4.4 Gestão Financeira
- Consolida indicadores em tempo real: Saldo Realizado (recebido pago menos pago), Contas a Receber Pendentes, Contas a Pagar Pendentes, alertas de títulos vencidos (`data_vencimento < CURRENT_DATE`) e Saldo Projetado.
- Permite a liquidação (baixa) de títulos pendentes e o lançamento manual de despesas operacionais (aluguel, energia, impostos, folha) ou receitas avulsas.

---

## 5. Segurança e Autenticação

- **Autenticação Delegada:** O acesso ao sistema exige autenticação via Google OAuth 2.0 (`require_auth()`), impedindo acesso anônimo às rotas internas.
- **Auditoria por Usuário:** O e-mail do usuário autenticado é gravado em compras, vendas, ordens de serviço, movimentações de estoque e lançamentos financeiros.
- **Proteção de Credenciais:** Chaves de API, segredos OAuth e a string de conexão com o banco de dados residem exclusivamente em `.streamlit/secrets.toml`, arquivo ignorado pelo controle de versão (`.gitignore`).

---

## 6. Implantação e Verificação

1. Executar `sql/01_schema.sql` no PostgreSQL para criar a estrutura e os índices.
2. Executar `sql/02_seed.sql` para carregar cadastros iniciais e histórico operacional.
3. Configurar as variáveis em `.streamlit/secrets.toml` (ambiente local) ou nos *Secrets* do Streamlit Community Cloud (ambiente em nuvem) e iniciar a aplicação via `streamlit run app.py`.