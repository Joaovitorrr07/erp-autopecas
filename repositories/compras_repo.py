"""Acesso a dados de compras (`compras` e `compra_itens`)."""

from __future__ import annotations

from decimal import Decimal

from psycopg2.extensions import connection as PGConnection

from repositories.sql_helpers import Row, execute, insert_returning_id, query_all, query_one


# ---------------------------------------------------------------------
# Leituras
# ---------------------------------------------------------------------
def listar_compras(status: str | None = None, limite: int = 500) -> list[Row]:
    """Lista compras com fornecedor, quantidade de itens e status do lançamento financeiro."""
    return query_all(
        """
        SELECT c.id, c.data_compra, c.fornecedor_id, f.nome AS fornecedor,
               c.status, c.valor_total, c.observacao, c.usuario_email,
               (SELECT COUNT(*) FROM compra_itens i WHERE i.compra_id = c.id) AS qtd_itens,
               (SELECT l.status
                  FROM lancamentos_financeiros l
                 WHERE l.origem = 'COMPRA' AND l.origem_id = c.id
                 ORDER BY l.id DESC
                 LIMIT 1) AS status_financeiro
          FROM compras c
          JOIN fornecedores f ON f.id = c.fornecedor_id
         WHERE (%s::text IS NULL OR c.status = %s)
         ORDER BY c.data_compra DESC, c.id DESC
         LIMIT %s
        """,
        (status, status, limite),
    )


def listar_itens(compra_id: int, conn: PGConnection | None = None) -> list[Row]:
    """Lista os itens de uma compra com SKU e nome do produto."""
    return query_all(
        """
        SELECT i.id, i.produto_id, p.sku, p.nome AS produto,
               i.quantidade, i.custo_unitario, i.subtotal
          FROM compra_itens i
          JOIN produtos p ON p.id = i.produto_id
         WHERE i.compra_id = %s
         ORDER BY i.id
        """,
        (compra_id,),
        conn,
    )


# ---------------------------------------------------------------------
# Operações transacionais (exigem conexão aberta por quem chama)
# ---------------------------------------------------------------------
def buscar_fornecedor(conn: PGConnection, fornecedor_id: int) -> Row | None:
    """Retorna id, nome e status (ativo) do fornecedor."""
    return query_one(
        "SELECT id, nome, ativo FROM fornecedores WHERE id = %s", (fornecedor_id,), conn
    )


def bloquear_compra(conn: PGConnection, compra_id: int) -> Row | None:
    """Bloqueia a compra (`FOR UPDATE`) e retorna seus dados com o nome do fornecedor."""
    return query_one(
        """
        SELECT c.id, c.fornecedor_id, f.nome AS fornecedor, c.status,
               c.valor_total, c.observacao
          FROM compras c
          JOIN fornecedores f ON f.id = c.fornecedor_id
         WHERE c.id = %s
           FOR UPDATE OF c
        """,
        (compra_id,),
        conn,
    )


def inserir_compra(
    conn: PGConnection,
    fornecedor_id: int,
    valor_total: Decimal,
    observacao: str | None,
    usuario_email: str,
) -> int:
    """Insere o cabeçalho da compra com status 'ABERTA' e retorna o id."""
    return insert_returning_id(
        conn,
        """
        INSERT INTO compras (fornecedor_id, status, valor_total, observacao, usuario_email)
        VALUES (%s, 'ABERTA', %s, %s, %s)
        RETURNING id
        """,
        (fornecedor_id, valor_total, observacao, usuario_email),
    )


def inserir_item(
    conn: PGConnection,
    compra_id: int,
    produto_id: int,
    quantidade: int,
    custo_unitario: Decimal,
    subtotal: Decimal,
) -> int:
    """Insere um item da compra e retorna o id."""
    return insert_returning_id(
        conn,
        """
        INSERT INTO compra_itens (compra_id, produto_id, quantidade, custo_unitario, subtotal)
        VALUES (%s, %s, %s, %s, %s)
        RETURNING id
        """,
        (compra_id, produto_id, quantidade, custo_unitario, subtotal),
    )


def atualizar_status(conn: PGConnection, compra_id: int, status: str) -> int:
    """Atualiza o status da compra."""
    return execute(conn, "UPDATE compras SET status = %s WHERE id = %s", (status, compra_id))


def atualizar_preco_custo(conn: PGConnection, produto_id: int, custo_unitario: Decimal) -> int:
    """Atualiza `produtos.preco_custo` com o último custo de compra."""
    return execute(
        conn, "UPDATE produtos SET preco_custo = %s WHERE id = %s", (custo_unitario, produto_id)
    )
