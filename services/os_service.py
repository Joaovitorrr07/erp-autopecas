"""Regras de negócio das ordens de serviço: abertura, conclusão (estoque + financeiro) e cancelamento."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from datetime import date
from decimal import Decimal
from typing import Any

from psycopg2.extensions import connection as PGConnection

from config.database import get_connection
from repositories import os_repo as repo
from services import itens_helper
from services.estoque_service import registrar_movimentacao
from services.financeiro_service import (
    StatusLancamento,
    registrar_lancamento_automatico,
    validar_pagamento,
)

STATUS: tuple[str, ...] = ("ABERTA", "CONCLUIDA", "CANCELADA")
CATEGORIA_FINANCEIRA = "Ordem de Serviço"


def _validar_cabecalho(
    cliente_id: int | None,
    veiculo_placa: str | None,
    veiculo_modelo: str | None,
    descricao_servico: str | None,
    valor_mao_obra: float | int | None,
) -> tuple[int, str, str, str, Decimal]:
    """Valida e normaliza os dados principais da OS."""
    if cliente_id is None:
        raise ValueError("Selecione o cliente.")
    placa = re.sub(r"[\s-]+", "", veiculo_placa or "").upper()
    if not placa:
        raise ValueError("Informe a placa do veículo.")
    if len(placa) > 15:
        raise ValueError("A placa deve ter no máximo 15 caracteres.")
    modelo = (veiculo_modelo or "").strip()
    if not modelo:
        raise ValueError("Informe o modelo do veículo.")
    if len(modelo) > 100:
        raise ValueError("O modelo do veículo deve ter no máximo 100 caracteres.")
    descricao = (descricao_servico or "").strip()
    if not descricao:
        raise ValueError("Descreva o serviço a ser realizado.")
    mao_obra = itens_helper.dinheiro(valor_mao_obra, "Valor da mão de obra")
    if mao_obra < 0:
        raise ValueError("O valor da mão de obra não pode ser negativo.")
    return int(cliente_id), placa, modelo, descricao, mao_obra


def _efetivar_conclusao(
    conn: PGConnection,
    ordem: Mapping[str, Any],
    forma_pagamento: str,
    data_vencimento: date,
    status_financeiro: StatusLancamento,
    usuario_email: str,
) -> None:
    """Conclui a OS na transação de `conn`: baixa das peças, status e conta a receber."""
    os_id = int(ordem["id"])
    if ordem["status"] != "ABERTA":
        raise ValueError(
            f"Somente OS ABERTAS podem ser concluídas (status atual: {ordem['status']})."
        )

    itens = repo.listar_itens(os_id, conn)
    if itens:
        # Peça inativada após a abertura ainda pode ser baixada; o saldo é obrigatório.
        itens_helper.bloquear_produtos(conn, itens, exigir_ativos=False, exigir_saldo=True)
    for item in itens:
        registrar_movimentacao(
            conn,
            produto_id=int(item["produto_id"]),
            tipo="SAIDA",
            quantidade=int(item["quantidade"]),
            origem="ORDEM_SERVICO",
            origem_id=os_id,
            observacao=f"Peça utilizada na OS #{os_id}",
            usuario_email=usuario_email,
        )

    repo.marcar_concluida(conn, os_id)

    valor_total = Decimal(str(ordem["valor_total"]))
    if valor_total > 0:  # OS sem valor (ex.: garantia) não gera conta a receber
        registrar_lancamento_automatico(
            conn,
            tipo="RECEBER",
            categoria=CATEGORIA_FINANCEIRA,
            descricao=f"OS #{os_id} - {ordem['cliente']} - {ordem['veiculo_placa']}",
            valor=valor_total,
            data_vencimento=data_vencimento,
            forma_pagamento=forma_pagamento,
            origem="ORDEM_SERVICO",
            origem_id=os_id,
            usuario_email=usuario_email,
            status=status_financeiro,
        )


def abrir_os(
    cliente_id: int | None,
    veiculo_placa: str | None,
    veiculo_modelo: str | None,
    descricao_servico: str | None,
    valor_mao_obra: float | int | None,
    itens: Iterable[Mapping[str, Any]] | None,
    usuario_email: str,
    concluir: bool = False,
    forma_pagamento: str | None = None,
    data_vencimento: date | None = None,
) -> int:
    """Abre uma OS (status ABERTA, sem baixar estoque) e, opcionalmente, já a conclui.

    `valor_pecas` = soma dos itens; `valor_total` = mão de obra + peças.
    Com `concluir=True`, tudo ocorre na mesma transação. Retorna o id da OS.
    """
    if not usuario_email:
        raise ValueError("Usuário responsável é obrigatório.")
    cli_id, placa, modelo, descricao, mao_obra = _validar_cabecalho(
        cliente_id, veiculo_placa, veiculo_modelo, descricao_servico, valor_mao_obra
    )
    itens_ok = itens_helper.normalizar_itens(itens, "preco_unitario", "Preço unitário",
                                             obrigatorio=False)
    valor_pecas = itens_helper.somar_subtotais(itens_ok)
    valor_total = mao_obra + valor_pecas
    if concluir:
        forma, vencimento, status_fin = validar_pagamento(forma_pagamento, data_vencimento)

    with get_connection() as conn:
        cliente = repo.buscar_cliente(conn, cli_id)
        if cliente is None:
            raise ValueError("Cliente não encontrado.")
        if not cliente["ativo"]:
            raise ValueError(f"O cliente {cliente['nome']} está inativo.")
        if itens_ok:
            itens_helper.bloquear_produtos(conn, itens_ok, exigir_ativos=True)

        os_id = repo.inserir_os(
            conn, cli_id, placa, modelo, descricao, mao_obra, valor_pecas, valor_total,
            usuario_email,
        )
        for item in itens_ok:
            repo.inserir_item(
                conn, os_id, item["produto_id"], item["quantidade"],
                item["preco_unitario"], item["subtotal"],
            )

        if concluir:
            ordem = repo.bloquear_os(conn, os_id)
            _efetivar_conclusao(conn, ordem, forma, vencimento, status_fin,  # type: ignore[arg-type]
                                usuario_email)

    return os_id


def concluir_os(
    os_id: int,
    forma_pagamento: str | None,
    data_vencimento: date | None,
    usuario_email: str,
) -> None:
    """Conclui uma OS ABERTA em transação única (baixa de peças + conta a receber)."""
    if not usuario_email:
        raise ValueError("Usuário responsável é obrigatório.")
    forma, vencimento, status_fin = validar_pagamento(forma_pagamento, data_vencimento)

    with get_connection() as conn:
        ordem = repo.bloquear_os(conn, os_id)
        if ordem is None:
            raise ValueError(f"OS #{os_id} não encontrada.")
        _efetivar_conclusao(conn, ordem, forma, vencimento, status_fin, usuario_email)


def cancelar_os(os_id: int) -> None:
    """Cancela uma OS ABERTA (nenhuma peça foi baixada, nada a estornar)."""
    with get_connection() as conn:
        ordem = repo.bloquear_os(conn, os_id)
        if ordem is None:
            raise ValueError(f"OS #{os_id} não encontrada.")
        if ordem["status"] != "ABERTA":
            raise ValueError(
                f"Somente OS ABERTAS podem ser canceladas (status atual: {ordem['status']})."
            )
        repo.atualizar_status(conn, os_id, "CANCELADA")


def listar_os(status: str | None = None) -> list[dict[str, Any]]:
    """Lista ordens de serviço (opcionalmente filtradas por status)."""
    return repo.listar_os(status)


def listar_itens(os_id: int) -> list[dict[str, Any]]:
    """Lista as peças de uma OS."""
    return repo.listar_itens(os_id)
