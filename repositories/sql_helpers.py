"""Helpers de SQL compartilhados pelos repositórios transacionais.

As funções aceitam uma conexão (`conn`) para participar de uma transação aberta
por quem chama (`with get_connection() as conn:`). Sem `conn`, as leituras usam
uma conexão própria via `fetch_all`.
"""

from __future__ import annotations

from typing import Any

from psycopg2.extensions import connection as PGConnection
from psycopg2.extras import RealDictCursor

from config.database import Params, fetch_all

Row = dict[str, Any]


def query_all(sql: str, params: Params = None, conn: PGConnection | None = None) -> list[Row]:
    """Executa um SELECT e retorna todas as linhas como lista de dicts."""
    if conn is None:
        return fetch_all(sql, params)
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(sql, params)
        return [dict(row) for row in cur.fetchall()]


def query_one(sql: str, params: Params = None, conn: PGConnection | None = None) -> Row | None:
    """Executa um SELECT e retorna a primeira linha ou `None`."""
    rows = query_all(sql, params, conn)
    return rows[0] if rows else None


def execute(conn: PGConnection, sql: str, params: Params = None) -> int:
    """Executa INSERT/UPDATE/DELETE na transação de `conn`; retorna linhas afetadas."""
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.rowcount


def insert_returning_id(conn: PGConnection, sql: str, params: Params = None) -> int:
    """Executa um INSERT ... RETURNING id na transação de `conn` e retorna o id."""
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return int(cur.fetchone()[0])
