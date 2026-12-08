"""Regras de negócio de vendas: venda de balcão (estoque + financeiro) e cancelamento com estorno."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date
from typing import Any

from config.database import get_connection
from repositories import vendas_repo as repo
from services import itens_helper
from services.estoque_service import registrar_movimentacao
from services.financeiro_service import (
    cancelar_lancamentos_da_origem,
    registrar_lancamento_automatico,
    validar_pagamento,
)

STATUS: tuple[str, ...] = ("CONCLUIDA", "CANCELADA")
CATEGORIA_FINANCEIRA = "Venda de Peças"
OBS_ESTORNO = "Estorno por cancelamento de venda"


def _texto(valor: str | None) -> str | None:
    """Remove espaços extras; `None` para vazio."""
    valor = (valor or "").strip()
    return valor or None


def registrar_venda(
    cliente_id: int | None,
    forma_pagamento: str | None,
    data_vencimento: date | None,
    itens: Iterable[Mapping[str, Any]],
    usuario_email: str,
    observacao: str | None = None,
) -> int:
    """Registra uma venda CONCLUIDA em transação única e retorna o id.

    Valida saldo, grava venda e itens, baixa o estoque e gera a conta a receber
    (PAGO se à vista; PENDENTE se a prazo). Qualquer erro desfaz toda a venda.
    """
    if cliente_id is None:
        raise ValueError("Selecione o cliente.")
    if not usuario_email:
        raise ValueError("Usuário responsável é obrigatório.")
    forma, vencimento, status_fin = validar_pagamento(forma_pagamento, data_vencimento)
    itens_ok = itens_helper.normalizar_itens(itens, "preco_unitario", "Preço unitário")
    valor_total = itens_helper.somar_subtotais(itens_ok)

    with get_connection() as conn:
        cliente = repo.buscar_cliente(conn, int(cliente_id))
        if cliente is None:
            raise ValueError("Cliente não encontrado.")
        if not cliente["ativo"]:
            raise ValueError(f"O cliente {cliente['nome']} está inativo.")
        itens_helper.bloquear_produtos(conn, itens_ok, exigir_ativos=True, exigir_saldo=True)

        venda_id = repo.inserir_venda(
            conn, int(cliente_id), forma, valor_total, _texto(observacao), usuario_email
        )
        for item in itens_ok:
            repo.inserir_item(
                conn, venda_id, item["produto_id"], item["quantidade"],
                item["preco_unitario"], item["subtotal"],
            )
            registrar_movimentacao(
                conn,
                produto_id=item["produto_id"],
                tipo="SAIDA",
                quantidade=item["quantidade"],
                origem="VENDA",
                origem_id=venda_id,
                observacao=f"Venda #{venda_id}",
                usuario_email=usuario_email,
            )

        if valor_total > 0:  # venda sem valor (ex.: brinde) não gera conta a receber
            registrar_lancamento_automatico(
                conn,
                tipo="RECEBER",
                categoria=CATEGORIA_FINANCEIRA,
                descricao=f"Venda #{venda_id} - {cliente['nome']}",
                valor=valor_total,
                data_vencimento=vencimento,
                forma_pagamento=forma,
                origem="VENDA",
                origem_id=venda_id,
                usuario_email=usuario_email,
                status=status_fin,
            )

    return venda_id


def cancelar_venda(venda_id: int, usuario_email: str) -> None:
    """Cancela uma venda CONCLUIDA: estorna o estoque e cancela o lançamento financeiro."""
    if not usuario_email:
        raise ValueError("Usuário responsável é obrigatório.")

    with get_connection() as conn:
        venda = repo.bloquear_venda(conn, venda_id)
        if venda is None:
            raise ValueError(f"Venda #{venda_id} não encontrada.")
        if venda["status"] != "CONCLUIDA":
            raise ValueError(
                f"Somente vendas CONCLUÍDAS podem ser canceladas (status atual: {venda['status']})."
            )

        repo.atualizar_status(conn, venda_id, "CANCELADA")
        for item in repo.listar_itens(venda_id, conn):
            registrar_movimentacao(
                conn,
                produto_id=int(item["produto_id"]),
                tipo="ENTRADA",
                quantidade=int(item["quantidade"]),
                origem="VENDA",
                origem_id=venda_id,
                observacao=OBS_ESTORNO,
                usuario_email=usuario_email,
            )
        cancelar_lancamentos_da_origem(conn, "VENDA", venda_id)


def listar_vendas(status: str | None = None) -> list[dict[str, Any]]:
    """Lista vendas (opcionalmente filtradas por status)."""
    return repo.listar_vendas(status)


def listar_itens(venda_id: int) -> list[dict[str, Any]]:
    """Lista os itens de uma venda."""
    return repo.listar_itens(venda_id)
