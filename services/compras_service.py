"""Regras de negócio de compras: registro, recebimento (estoque + financeiro) e cancelamento."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date
from decimal import Decimal
from typing import Any, Literal

from psycopg2.extensions import connection as PGConnection

from config.database import get_connection
from repositories import compras_repo as repo
from services import itens_helper
from services.estoque_service import registrar_movimentacao
from services.financeiro_service import registrar_lancamento_automatico

StatusInicialCompra = Literal["ABERTA", "RECEBIDA"]

STATUS: tuple[str, ...] = ("ABERTA", "RECEBIDA", "CANCELADA")
STATUS_INICIAIS: tuple[str, ...] = ("ABERTA", "RECEBIDA")
CATEGORIA_FINANCEIRA = "Compra de Mercadorias"


def _texto(valor: str | None) -> str | None:
    """Remove espaços extras; `None` para vazio."""
    valor = (valor or "").strip()
    return valor or None


def _efetivar_recebimento(
    conn: PGConnection,
    compra: Mapping[str, Any],
    data_vencimento: date,
    usuario_email: str,
) -> None:
    """Recebe a compra na transação de `conn`: status, entrada no estoque, custo e conta a pagar."""
    compra_id = int(compra["id"])
    itens = repo.listar_itens(compra_id, conn)
    if not itens:
        raise ValueError(f"A compra #{compra_id} não possui itens.")

    repo.atualizar_status(conn, compra_id, "RECEBIDA")

    for item in itens:
        registrar_movimentacao(
            conn,
            produto_id=int(item["produto_id"]),
            tipo="ENTRADA",
            quantidade=int(item["quantidade"]),
            origem="COMPRA",
            origem_id=compra_id,
            observacao=f"Recebimento da compra #{compra_id}",
            usuario_email=usuario_email,
        )
        repo.atualizar_preco_custo(conn, int(item["produto_id"]), item["custo_unitario"])

    valor_total = Decimal(str(compra["valor_total"]))
    if valor_total > 0:  # compra sem custo (ex.: bonificação) não gera conta a pagar
        registrar_lancamento_automatico(
            conn,
            tipo="PAGAR",
            categoria=CATEGORIA_FINANCEIRA,
            descricao=f"Compra #{compra_id} - {compra['fornecedor']}",
            valor=valor_total,
            data_vencimento=data_vencimento,
            forma_pagamento=None,
            origem="COMPRA",
            origem_id=compra_id,
            usuario_email=usuario_email,
            status="PENDENTE",
        )


def registrar_compra(
    fornecedor_id: int | None,
    itens: Iterable[Mapping[str, Any]],
    data_vencimento: date | None,
    status_inicial: StatusInicialCompra,
    usuario_email: str,
    observacao: str | None = None,
) -> int:
    """Registra uma compra em transação única e retorna o id.

    Com `status_inicial='RECEBIDA'`, dá entrada no estoque, atualiza o custo das peças
    e gera a conta a pagar na mesma transação.
    """
    if status_inicial not in STATUS_INICIAIS:
        raise ValueError("Status inicial da compra deve ser ABERTA ou RECEBIDA.")
    if fornecedor_id is None:
        raise ValueError("Selecione o fornecedor.")
    if data_vencimento is None:
        raise ValueError("Informe a data de vencimento da fatura.")
    if not usuario_email:
        raise ValueError("Usuário responsável é obrigatório.")
    itens_ok = itens_helper.normalizar_itens(itens, "custo_unitario", "Custo unitário")
    valor_total = itens_helper.somar_subtotais(itens_ok)

    with get_connection() as conn:
        fornecedor = repo.buscar_fornecedor(conn, int(fornecedor_id))
        if fornecedor is None:
            raise ValueError("Fornecedor não encontrado.")
        if not fornecedor["ativo"]:
            raise ValueError(f"O fornecedor {fornecedor['nome']} está inativo.")
        itens_helper.bloquear_produtos(conn, itens_ok, exigir_ativos=True)

        compra_id = repo.inserir_compra(
            conn, int(fornecedor_id), valor_total, _texto(observacao), usuario_email
        )
        for item in itens_ok:
            repo.inserir_item(
                conn, compra_id, item["produto_id"], item["quantidade"],
                item["custo_unitario"], item["subtotal"],
            )

        if status_inicial == "RECEBIDA":
            compra = repo.bloquear_compra(conn, compra_id)
            _efetivar_recebimento(conn, compra, data_vencimento, usuario_email)  # type: ignore[arg-type]

    return compra_id


def confirmar_recebimento(compra_id: int, data_vencimento: date | None, usuario_email: str) -> None:
    """Confirma o recebimento de uma compra ABERTA (estoque + custo + conta a pagar)."""
    if data_vencimento is None:
        raise ValueError("Informe a data de vencimento da fatura.")
    if not usuario_email:
        raise ValueError("Usuário responsável é obrigatório.")

    with get_connection() as conn:
        compra = repo.bloquear_compra(conn, compra_id)
        if compra is None:
            raise ValueError(f"Compra #{compra_id} não encontrada.")
        if compra["status"] != "ABERTA":
            raise ValueError(
                f"Somente compras ABERTAS podem ser recebidas (status atual: {compra['status']})."
            )
        _efetivar_recebimento(conn, compra, data_vencimento, usuario_email)


def cancelar_compra(compra_id: int) -> None:
    """Cancela uma compra ABERTA (sem movimentar estoque nem financeiro)."""
    with get_connection() as conn:
        compra = repo.bloquear_compra(conn, compra_id)
        if compra is None:
            raise ValueError(f"Compra #{compra_id} não encontrada.")
        if compra["status"] != "ABERTA":
            raise ValueError(
                f"Somente compras ABERTAS podem ser canceladas (status atual: {compra['status']})."
            )
        repo.atualizar_status(conn, compra_id, "CANCELADA")


def listar_compras(status: str | None = None) -> list[dict[str, Any]]:
    """Lista compras (opcionalmente filtradas por status)."""
    return repo.listar_compras(status)


def listar_itens(compra_id: int) -> list[dict[str, Any]]:
    """Lista os itens de uma compra."""
    return repo.listar_itens(compra_id)
