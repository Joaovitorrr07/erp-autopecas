"""Acesso a dados do financeiro (tabela `lancamentos_financeiros`)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from psycopg2.extensions import connection as PGConnection

from repositories.sql_helpers import execute, insert_returning_id, query_all, query_one

Row = dict[str, Any]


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
    """Insere um lançamento na transação de `conn` e retorna o id."""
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
        (
            tipo,
            categoria,
            descricao,
            valor,
            status,
            data_vencimento,
            data_pagamento,
            status,
            forma_pagamento,
            origem,
            origem_id,
            usuario_email,
        ),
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


def listar_lancamentos(
    tipo: str | None = None,
    status: str | None = None,
    somente_vencidos: bool = False,
    origem: str | None = None,
    busca: str | None = None,
    limite: int = 500,
) -> list[Row]:
    """Lista lançamentos financeiros com filtros opcionais."""
    condicoes: list[str] = ["1=1"]
    params: list[Any] = []

    if tipo:
        condicoes.append("tipo = %s")
        params.append(tipo)

    if somente_vencidos:
        condicoes.append("status = 'PENDENTE' AND data_vencimento < CURRENT_DATE")
    elif status:
        condicoes.append("status = %s")
        params.append(status)

    if origem:
        condicoes.append("origem = %s")
        params.append(origem)

    if busca:
        condicoes.append("(descricao ILIKE %s OR categoria ILIKE %s)")
        termo = f"%{busca.strip()}%"
        params.extend([termo, termo])

    params.append(limite)
    where_sql = " AND ".join(condicoes)

    return query_all(
        f"""
        SELECT id,
               tipo,
               categoria,
               descricao,
               valor,
               status,
               data_vencimento,
               data_pagamento,
               forma_pagamento,
               origem,
               origem_id,
               usuario_email,
               created_at
          FROM lancamentos_financeiros
         WHERE {where_sql}
         ORDER BY
               CASE WHEN status = 'PENDENTE' THEN 0 ELSE 1 END,
               data_vencimento ASC,
               id DESC
         LIMIT %s
        """,
        tuple(params),
    )


def obter_resumo_financeiro() -> Row:
    """Retorna totais consolidados de contas a pagar, a receber, vencidos e realizados."""
    row = query_one(
        """
        SELECT
            COALESCE(SUM(CASE WHEN tipo = 'RECEBER' AND status = 'PAGO' THEN valor ELSE 0 END), 0) AS recebido_pago,
            COALESCE(SUM(CASE WHEN tipo = 'RECEBER' AND status = 'PENDENTE' THEN valor ELSE 0 END), 0) AS a_receber_pendente,
            COALESCE(SUM(CASE WHEN tipo = 'RECEBER' AND status = 'PENDENTE' AND data_vencimento < CURRENT_DATE THEN valor ELSE 0 END), 0) AS a_receber_vencido,
            COALESCE(SUM(CASE WHEN tipo = 'PAGAR' AND status = 'PAGO' THEN valor ELSE 0 END), 0) AS pago_total,
            COALESCE(SUM(CASE WHEN tipo = 'PAGAR' AND status = 'PENDENTE' THEN valor ELSE 0 END), 0) AS a_pagar_pendente,
            COALESCE(SUM(CASE WHEN tipo = 'PAGAR' AND status = 'PENDENTE' AND data_vencimento < CURRENT_DATE THEN valor ELSE 0 END), 0) AS a_pagar_vencido
          FROM lancamentos_financeiros
        """
    )
    return row or {
        "recebido_pago": Decimal("0.00"),
        "a_receber_pendente": Decimal("0.00"),
        "a_receber_vencido": Decimal("0.00"),
        "pago_total": Decimal("0.00"),
        "a_pagar_pendente": Decimal("0.00"),
        "a_pagar_vencido": Decimal("0.00"),
    }


def resumo_por_categoria() -> list[Row]:
    """Agrupa valores pagos e pendentes por tipo e categoria."""
    return query_all(
        """
        SELECT tipo,
               categoria,
               COALESCE(SUM(CASE WHEN status = 'PENDENTE' THEN valor ELSE 0 END), 0) AS pendente,
               COALESCE(SUM(CASE WHEN status = 'PAGO' THEN valor ELSE 0 END), 0) AS pago,
               COALESCE(SUM(CASE WHEN status <> 'CANCELADO' THEN valor ELSE 0 END), 0) AS total
          FROM lancamentos_financeiros
         WHERE status <> 'CANCELADO'
         GROUP BY tipo, categoria
         ORDER BY tipo DESC, total DESC
        """
    )


def bloquear_lancamento(conn: PGConnection, lancamento_id: int) -> Row | None:
    """Bloqueia a linha do lançamento para atualização transacional segura."""
    return query_one(
        """
        SELECT *
          FROM lancamentos_financeiros
         WHERE id = %s
           FOR UPDATE
        """,
        (lancamento_id,),
        conn=conn,
    )


def baixar_lancamento(
    conn: PGConnection,
    lancamento_id: int,
    data_pagamento: datetime,
    forma_pagamento: str,
) -> int:
    """Marca um lançamento pendente como PAGO."""
    return execute(
        conn,
        """
        UPDATE lancamentos_financeiros
           SET status = 'PAGO',
               data_pagamento = %s,
               forma_pagamento = %s
         WHERE id = %s
        """,
        (data_pagamento, forma_pagamento, lancamento_id),
    )


def cancelar_lancamento(conn: PGConnection, lancamento_id: int) -> int:
    """Marca um lançamento pendente como CANCELADO."""
    return execute(
        conn,
        """
        UPDATE lancamentos_financeiros
           SET status = 'CANCELADO'
         WHERE id = %s
        """,
        (lancamento_id,),
    )