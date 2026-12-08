"""Regras de negócio do financeiro usadas pelos módulos transacionais."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from psycopg2.extensions import connection as PGConnection

from repositories import financeiro_repo
from services.itens_helper import dinheiro

TipoLancamento = Literal["PAGAR", "RECEBER"]
OrigemLancamento = Literal["COMPRA", "VENDA", "ORDEM_SERVICO", "MANUAL"]
StatusLancamento = Literal["PENDENTE", "PAGO", "CANCELADO"]

TIPOS: tuple[str, ...] = ("PAGAR", "RECEBER")
ORIGENS: tuple[str, ...] = ("COMPRA", "VENDA", "ORDEM_SERVICO", "MANUAL")
STATUS: tuple[str, ...] = ("PENDENTE", "PAGO", "CANCELADO")

FORMAS_PAGAMENTO: tuple[str, ...] = (
    "Dinheiro",
    "PIX",
    "Cartão Débito",
    "Cartão Crédito",
    "Boleto/Prazo",
)
FORMAS_A_VISTA: tuple[str, ...] = ("Dinheiro", "PIX", "Cartão Débito")


def eh_a_vista(forma_pagamento: str | None) -> bool:
    """Indica se a forma de pagamento é liquidada no ato (lançamento já PAGO)."""
    return forma_pagamento in FORMAS_A_VISTA


def validar_pagamento(
    forma_pagamento: str | None,
    data_vencimento: date | None,
) -> tuple[str, date, StatusLancamento]:
    """Valida forma de pagamento/vencimento e retorna `(forma, vencimento, status)`.

    À vista: status 'PAGO' e vencimento = hoje (se não informado).
    A prazo: status 'PENDENTE' e vencimento obrigatório.
    """
    if forma_pagamento not in FORMAS_PAGAMENTO:
        raise ValueError("Selecione uma forma de pagamento válida.")
    if eh_a_vista(forma_pagamento):
        return forma_pagamento, data_vencimento or date.today(), "PAGO"
    if data_vencimento is None:
        raise ValueError("Informe a data de vencimento para pagamento a prazo.")
    return forma_pagamento, data_vencimento, "PENDENTE"


def registrar_lancamento_automatico(
    conn: PGConnection,
    tipo: TipoLancamento,
    categoria: str,
    descricao: str,
    valor: float | int | str,
    data_vencimento: date,
    forma_pagamento: str | None,
    origem: OrigemLancamento,
    origem_id: int | None,
    usuario_email: str,
    status: StatusLancamento = "PENDENTE",
    data_pagamento: datetime | None = None,
) -> int:
    """Insere um lançamento em `lancamentos_financeiros` na transação de `conn`.

    Não faz commit: quem chama controla a transação. Se `status='PAGO'` e
    `data_pagamento` não for informada, grava `CURRENT_TIMESTAMP`.
    Retorna o id do lançamento criado.
    """
    if tipo not in TIPOS:
        raise ValueError(f"Tipo de lançamento inválido: {tipo}. Use PAGAR ou RECEBER.")
    if origem not in ORIGENS:
        raise ValueError(f"Origem de lançamento inválida: {origem}.")
    if status not in STATUS:
        raise ValueError(f"Status de lançamento inválido: {status}.")

    categoria = (categoria or "").strip()
    descricao = (descricao or "").strip()
    if not categoria:
        raise ValueError("A categoria do lançamento é obrigatória.")
    if not descricao:
        raise ValueError("A descrição do lançamento é obrigatória.")
    if data_vencimento is None:
        raise ValueError("A data de vencimento do lançamento é obrigatória.")
    if not usuario_email:
        raise ValueError("Usuário responsável é obrigatório.")

    valor_dec = dinheiro(valor, "Valor do lançamento")
    if valor_dec <= 0:
        raise ValueError("O valor do lançamento financeiro deve ser maior que zero.")

    return financeiro_repo.inserir_lancamento(
        conn,
        tipo=tipo,
        categoria=categoria,
        descricao=descricao,
        valor=valor_dec,
        status=status,
        data_vencimento=data_vencimento,
        data_pagamento=data_pagamento if status == "PAGO" else None,
        forma_pagamento=forma_pagamento,
        origem=origem,
        origem_id=origem_id,
        usuario_email=usuario_email,
    )


def cancelar_lancamentos_da_origem(conn: PGConnection, origem: OrigemLancamento, origem_id: int) -> int:
    """Cancela (status 'CANCELADO') os lançamentos de uma origem na transação de `conn`."""
    if origem not in ORIGENS:
        raise ValueError(f"Origem de lançamento inválida: {origem}.")
    return financeiro_repo.cancelar_por_origem(conn, origem, origem_id)
