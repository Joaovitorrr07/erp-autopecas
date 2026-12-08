"""Acesso a dados de estoque: saldos, kardex e gravação atômica de movimentações."""

from __future__ import annotations

from typing import Any

from psycopg2.extensions import connection as PGConnection
from psycopg2.extras import RealDictCursor

from config.database import fetch_all

Row = dict[str, Any]


def listar_saldos(busca: str | None = None, somente_criticos: bool = False) -> list[Row]:
    """Lista o saldo dos produtos ativos com indicador de estoque baixo."""
    termo = f"%{busca.strip()}%" if busca and busca.strip() else None
    return fetch_all(
        """
        SELECT id, sku, nome, categoria, marca, localizacao,
               estoque_atual, estoque_minimo, preco_custo, preco_venda,
               (estoque_atual <= estoque_minimo) AS estoque_baixo
          FROM produtos
         WHERE ativo = TRUE
           AND (%s::text IS NULL OR sku ILIKE %s OR nome ILIKE %s OR marca ILIKE %s)
           AND (%s = FALSE OR estoque_atual <= estoque_minimo)
         ORDER BY (estoque_atual <= estoque_minimo) DESC, nome
        """,
        (termo, termo, termo, termo, somente_criticos),
    )


def obter_totais_estoque() -> Row:
    """Retorna totais agregados dos produtos ativos."""
    rows = fetch_all(
        """
        SELECT COUNT(*)                                              AS total_produtos,
               COUNT(*) FILTER (WHERE estoque_atual <= estoque_minimo) AS estoque_baixo,
               COALESCE(SUM(estoque_atual * preco_custo), 0)         AS valor_custo,
               COALESCE(SUM(estoque_atual * preco_venda), 0)         AS valor_venda
          FROM produtos
         WHERE ativo = TRUE
        """
    )
    return rows[0]


def listar_movimentacoes(
    produto_id: int | None = None,
    tipo: str | None = None,
    origem: str | None = None,
    limite: int = 500,
) -> list[Row]:
    """Lista o histórico de movimentações (kardex) com SKU e nome do produto."""
    return fetch_all(
        """
        SELECT m.id, m.data_movimentacao, p.sku, p.nome AS produto,
               m.tipo, m.quantidade, m.saldo_anterior, m.saldo_posterior,
               m.origem, m.origem_id, m.observacao, m.usuario_email
          FROM movimentacoes_estoque m
          JOIN produtos p ON p.id = m.produto_id
         WHERE (%s::int IS NULL OR m.produto_id = %s)
           AND (%s::text IS NULL OR m.tipo = %s)
           AND (%s::text IS NULL OR m.origem = %s)
         ORDER BY m.data_movimentacao DESC, m.id DESC
         LIMIT %s
        """,
        (produto_id, produto_id, tipo, tipo, origem, origem, limite),
    )


# ---------------------------------------------------------------------
# Operações transacionais (exigem conexão aberta por quem chama)
# ---------------------------------------------------------------------
def bloquear_produto(conn: PGConnection, produto_id: int) -> Row | None:
    """Bloqueia a linha do produto (`FOR UPDATE`) e retorna id, sku, nome e saldo."""
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """
            SELECT id, sku, nome, estoque_atual
              FROM produtos
             WHERE id = %s
               FOR UPDATE
            """,
            (produto_id,),
        )
        row = cur.fetchone()
        return dict(row) if row else None


def bloquear_produtos(conn: PGConnection, produto_ids: list[int]) -> list[Row]:
    """Bloqueia várias linhas de produto (`FOR UPDATE`, ordenadas por id para evitar deadlock)."""
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """
            SELECT id, sku, nome, estoque_atual, ativo
              FROM produtos
             WHERE id = ANY(%s)
             ORDER BY id
               FOR UPDATE
            """,
            (list(produto_ids),),
        )
        return [dict(row) for row in cur.fetchall()]


def gravar_movimentacao(
    conn: PGConnection,
    produto_id: int,
    tipo: str,
    quantidade: int,
    saldo_anterior: int,
    saldo_posterior: int,
    origem: str,
    origem_id: int | None,
    observacao: str | None,
    usuario_email: str,
) -> int:
    """Atualiza `produtos.estoque_atual` e insere a movimentação na mesma transação."""
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            "UPDATE produtos SET estoque_atual = %s WHERE id = %s",
            (saldo_posterior, produto_id),
        )
        cur.execute(
            """
            INSERT INTO movimentacoes_estoque
                   (produto_id, tipo, quantidade, saldo_anterior, saldo_posterior,
                    origem, origem_id, observacao, usuario_email)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (produto_id, tipo, quantidade, saldo_anterior, saldo_posterior,
             origem, origem_id, observacao, usuario_email),
        )
        return int(cur.fetchone()["id"])
