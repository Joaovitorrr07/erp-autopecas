"""Conexão com o PostgreSQL (Supabase) e funções auxiliares de consulta."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from typing import Any

import psycopg2
import streamlit as st
from psycopg2.extensions import connection as PGConnection
from psycopg2.extras import RealDictCursor

Params = Sequence[Any] | Mapping[str, Any] | None


def _get_database_url() -> str:
    """Lê a URL de conexão do PostgreSQL em `st.secrets`."""
    return st.secrets["database"]["url"]


@contextmanager
def get_connection() -> Iterator[PGConnection]:
    """Abre uma conexão; faz commit ao sair sem erro e rollback em caso de exceção."""
    conn = psycopg2.connect(_get_database_url())
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def fetch_all(query: str, params: Params = None) -> list[dict[str, Any]]:
    """Executa um SELECT e retorna todas as linhas como lista de dicts."""
    with get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(query, params)
            return [dict(row) for row in cur.fetchall()]


def execute_query(
    query: str,
    params: Params = None,
    fetch_one: bool = False,
) -> dict[str, Any] | int:
    """Executa INSERT/UPDATE/DELETE.

    Se `fetch_one=True`, retorna a primeira linha (ex.: `RETURNING id`) como dict
    (ou `{}` se não houver linha); caso contrário, retorna o número de linhas afetadas.
    """
    with get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(query, params)
            if fetch_one:
                row = cur.fetchone()
                return dict(row) if row else {}
            return cur.rowcount


def test_connection() -> tuple[bool, str]:
    """Verifica se o banco está acessível. Retorna (sucesso, mensagem)."""
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT version();")
                version: str = cur.fetchone()[0]
        return True, version
    except KeyError:
        return False, "Seção [database] não encontrada em .streamlit/secrets.toml."
    except Exception as exc:  # noqa: BLE001 - exibimos qualquer falha ao usuário
        return False, f"{type(exc).__name__}: {exc}"
