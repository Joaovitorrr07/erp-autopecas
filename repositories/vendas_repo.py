"""Acesso a dados de vendas (`vendas` e `venda_itens`)."""

from __future__ import annotations

from decimal import Decimal

from psycopg2.extensions import connection as PGConnection

from repositories.sql_helpers import Row, execute, insert_returning_id, query_all, query_one


# ---------------------------------------------------------------------
# Leituras
# ---------------------------------------------------------------------
def listar_vendas(status: str | None = None, limite: int = 500) -> list[Row]:
    """Lista vendas com cliente, quantidade de itens e status do lançamento financeiro."""
    return query_all(
        """
        SELECT v.id, v.data_venda, v.cliente_id, c.nome AS cliente,
               v.forma_pagamento, v.valor_total, v.status, v.observacao, v.usuario_email,
               (SELECT COUNT(*) FROM venda_itens i WHERE i.venda_id = v.id) AS qtd_itens,
               (SELECT l.status
                  FROM lancamentos_financeiros l
                 WHERE l.origem = 'VENDA' AND l.origem_id = v.id
                 ORDER BY l.id DESC
                 LIMIT 1) AS status_financeiro
          FROM vendas v
          LEFT JOIN clientes c ON c.id = v.cliente_id
         WHERE (%s::text IS NULL OR v.status = %s)
         ORDER BY v.data_venda DESC, v.id DESC
         LIMIT %s
        """,
        (status, status, limite),
    )


def listar_itens(venda_id: int, conn: PGConnection | None = None) -> list[Row]:
    """Lista os itens de uma venda com SKU e nome do produto."""
    return query_all(
        """
        SELECT i.id, i.produto_id, p.sku, p.nome AS produto,
               i.quantidade, i.preco_unitario, i.subtotal
          FROM venda_itens i
          JOIN produtos p ON p.id = i.produto_id
         WHERE i.venda_id = %s
         ORDER BY i.id
        """,
        (venda_id,),
        conn,
    )


# ---------------------------------------------------------------------
# Operações transacionais (exigem conexão aberta por quem chama)
# ---------------------------------------------------------------------
def buscar_cliente(conn: PGConnection, cliente_id: int) -> Row | None:
    """Retorna id, nome e status (ativo) do cliente."""
    return query_one("SELECT id, nome, ativo FROM clientes WHERE id = %s", (cliente_id,), conn)


def bloquear_venda(conn: PGConnection, venda_id: int) -> Row | None:
    """Bloqueia a venda (`FOR UPDATE`) e retorna seus dados com o nome do cliente."""
    return query_one(
        """
        SELECT v.id, v.cliente_id, c.nome AS cliente, v.status,
               v.forma_pagamento, v.valor_total
          FROM vendas v
          LEFT JOIN clientes c ON c.id = v.cliente_id
         WHERE v.id = %s
           FOR UPDATE OF v
        """,
        (venda_id,),
        conn,
    )


def inserir_venda(
    conn: PGConnection,
    cliente_id: int,
    forma_pagamento: str,
    valor_total: Decimal,
    observacao: str | None,
    usuario_email: str,
) -> int:
    """Insere o cabeçalho da venda com status 'CONCLUIDA' e retorna o id."""
    return insert_returning_id(
        conn,
        """
        INSERT INTO vendas (cliente_id, status, forma_pagamento, valor_total,
                            observacao, usuario_email)
        VALUES (%s, 'CONCLUIDA', %s, %s, %s, %s)
        RETURNING id
        """,
        (cliente_id, forma_pagamento, valor_total, observacao, usuario_email),
    )


def inserir_item(
    conn: PGConnection,
    venda_id: int,
    produto_id: int,
    quantidade: int,
    preco_unitario: Decimal,
    subtotal: Decimal,
) -> int:
    """Insere um item da venda e retorna o id."""
    return insert_returning_id(
        conn,
        """
        INSERT INTO venda_itens (venda_id, produto_id, quantidade, preco_unitario, subtotal)
        VALUES (%s, %s, %s, %s, %s)
        RETURNING id
        """,
        (venda_id, produto_id, quantidade, preco_unitario, subtotal),
    )


def atualizar_status(conn: PGConnection, venda_id: int, status: str) -> int:
    """Atualiza o status da venda."""
    return execute(conn, "UPDATE vendas SET status = %s WHERE id = %s", (status, venda_id))
