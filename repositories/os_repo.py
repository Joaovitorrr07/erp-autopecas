"""Acesso a dados de ordens de serviço (`ordens_servico` e `os_itens`)."""

from __future__ import annotations

from decimal import Decimal

from psycopg2.extensions import connection as PGConnection

from repositories.sql_helpers import Row, execute, insert_returning_id, query_all, query_one


# ---------------------------------------------------------------------
# Leituras
# ---------------------------------------------------------------------
def listar_os(status: str | None = None, limite: int = 500) -> list[Row]:
    """Lista ordens de serviço com cliente, quantidade de peças e status financeiro."""
    return query_all(
        """
        SELECT o.id, o.data_abertura, o.data_conclusao, o.cliente_id, c.nome AS cliente,
               o.veiculo_placa, o.veiculo_modelo, o.descricao_servico,
               o.valor_mao_obra, o.valor_pecas, o.valor_total, o.status, o.usuario_email,
               (SELECT COUNT(*) FROM os_itens i WHERE i.os_id = o.id) AS qtd_itens,
               (SELECT l.status
                  FROM lancamentos_financeiros l
                 WHERE l.origem = 'ORDEM_SERVICO' AND l.origem_id = o.id
                 ORDER BY l.id DESC
                 LIMIT 1) AS status_financeiro
          FROM ordens_servico o
          JOIN clientes c ON c.id = o.cliente_id
         WHERE (%s::text IS NULL OR o.status = %s)
         ORDER BY o.data_abertura DESC, o.id DESC
         LIMIT %s
        """,
        (status, status, limite),
    )


def listar_itens(os_id: int, conn: PGConnection | None = None) -> list[Row]:
    """Lista as peças de uma OS com SKU e nome do produto."""
    return query_all(
        """
        SELECT i.id, i.produto_id, p.sku, p.nome AS produto,
               i.quantidade, i.preco_unitario, i.subtotal
          FROM os_itens i
          JOIN produtos p ON p.id = i.produto_id
         WHERE i.os_id = %s
         ORDER BY i.id
        """,
        (os_id,),
        conn,
    )


# ---------------------------------------------------------------------
# Operações transacionais (exigem conexão aberta por quem chama)
# ---------------------------------------------------------------------
def buscar_cliente(conn: PGConnection, cliente_id: int) -> Row | None:
    """Retorna id, nome e status (ativo) do cliente."""
    return query_one("SELECT id, nome, ativo FROM clientes WHERE id = %s", (cliente_id,), conn)


def bloquear_os(conn: PGConnection, os_id: int) -> Row | None:
    """Bloqueia a OS (`FOR UPDATE`) e retorna seus dados com o nome do cliente."""
    return query_one(
        """
        SELECT o.id, o.cliente_id, c.nome AS cliente, o.veiculo_placa, o.veiculo_modelo,
               o.valor_mao_obra, o.valor_pecas, o.valor_total, o.status
          FROM ordens_servico o
          JOIN clientes c ON c.id = o.cliente_id
         WHERE o.id = %s
           FOR UPDATE OF o
        """,
        (os_id,),
        conn,
    )


def inserir_os(
    conn: PGConnection,
    cliente_id: int,
    veiculo_placa: str,
    veiculo_modelo: str,
    descricao_servico: str,
    valor_mao_obra: Decimal,
    valor_pecas: Decimal,
    valor_total: Decimal,
    usuario_email: str,
) -> int:
    """Insere a OS com status 'ABERTA' e retorna o id."""
    return insert_returning_id(
        conn,
        """
        INSERT INTO ordens_servico
               (cliente_id, veiculo_placa, veiculo_modelo, descricao_servico,
                valor_mao_obra, valor_pecas, valor_total, status, usuario_email)
        VALUES (%s, %s, %s, %s, %s, %s, %s, 'ABERTA', %s)
        RETURNING id
        """,
        (cliente_id, veiculo_placa, veiculo_modelo, descricao_servico,
         valor_mao_obra, valor_pecas, valor_total, usuario_email),
    )


def inserir_item(
    conn: PGConnection,
    os_id: int,
    produto_id: int,
    quantidade: int,
    preco_unitario: Decimal,
    subtotal: Decimal,
) -> int:
    """Insere uma peça utilizada na OS e retorna o id."""
    return insert_returning_id(
        conn,
        """
        INSERT INTO os_itens (os_id, produto_id, quantidade, preco_unitario, subtotal)
        VALUES (%s, %s, %s, %s, %s)
        RETURNING id
        """,
        (os_id, produto_id, quantidade, preco_unitario, subtotal),
    )


def marcar_concluida(conn: PGConnection, os_id: int) -> int:
    """Define status 'CONCLUIDA' e `data_conclusao = CURRENT_TIMESTAMP`."""
    return execute(
        conn,
        """
        UPDATE ordens_servico
           SET status = 'CONCLUIDA', data_conclusao = CURRENT_TIMESTAMP
         WHERE id = %s
        """,
        (os_id,),
    )


def atualizar_status(conn: PGConnection, os_id: int, status: str) -> int:
    """Atualiza o status da OS."""
    return execute(conn, "UPDATE ordens_servico SET status = %s WHERE id = %s", (status, os_id))
