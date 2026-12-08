"""Acesso a dados do financeiro (tabela `lancamentos_financeiros`)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from psycopg2.extensions import connection as PGConnection

from repositories.sql_helpers import execute, insert_returning_id


def inserir_lancamento(
    conn: PGConnection,
    tipo: str,
    categoria: str,
    descricao: str,
    valor: Decimal,
    status: str,
    data_vencimento: date,
    data_pagamento: datetime | None,
    forma_pagamento: str | None,
    origem: str,
    origem_id: int | None,
    usuario_email: str,
) -> int:
    """Insere um lançamento na transação de `conn` e retorna o id.

    Se `status = 'PAGO'` e `data_pagamento` não for informada, grava `CURRENT_TIMESTAMP`.
    """
    return insert_returning_id(
        conn,
        """
        INSERT INTO lancamentos_financeiros
               (tipo, categoria, descricao, valor, status, data_vencimento,
                data_pagamento, forma_pagamento, origem, origem_id, usuario_email)
        VALUES (%s, %s, %s, %s, %s, %s,
                COALESCE(%s::timestamp, CASE WHEN %s = 'PAGO' THEN CURRENT_TIMESTAMP END),
                %s, %s, %s, %s)
        RETURNING id
        """,
        (tipo, categoria, descricao, valor, status, data_vencimento,
         data_pagamento, status, forma_pagamento, origem, origem_id, usuario_email),
    )


def cancelar_por_origem(conn: PGConnection, origem: str, origem_id: int) -> int:
    """Marca como CANCELADO os lançamentos ainda ativos de uma origem; retorna linhas afetadas."""
    return execute(
        conn,
        """
        UPDATE lancamentos_financeiros
           SET status = 'CANCELADO'
         WHERE origem = %s
           AND origem_id = %s
           AND status <> 'CANCELADO'
        """,
        (origem, origem_id),
    )
