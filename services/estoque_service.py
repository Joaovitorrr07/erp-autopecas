"""Regras de negócio de estoque: movimentações atômicas, ajustes e resumo."""

from __future__ import annotations

from typing import Any, Literal

from psycopg2.extensions import connection as PGConnection

from config.database import get_connection
from repositories import estoque_repo

TipoMovimentacao = Literal["ENTRADA", "SAIDA", "AJUSTE"]
OrigemMovimentacao = Literal["COMPRA", "VENDA", "ORDEM_SERVICO", "AJUSTE_MANUAL"]

TIPOS: tuple[str, ...] = ("ENTRADA", "SAIDA", "AJUSTE")
ORIGENS: tuple[str, ...] = ("COMPRA", "VENDA", "ORDEM_SERVICO", "AJUSTE_MANUAL")


def registrar_movimentacao(
    conn: PGConnection,
    produto_id: int,
    tipo: TipoMovimentacao,
    quantidade: int,
    origem: OrigemMovimentacao,
    origem_id: int | None,
    observacao: str | None,
    usuario_email: str,
    novo_saldo: int | None = None,
) -> int:
    """Registra uma movimentação e atualiza o saldo do produto na transação de `conn`.

    - ENTRADA: soma `quantidade` ao saldo.
    - SAIDA: subtrai `quantidade`, exigindo saldo suficiente.
    - AJUSTE: define o saldo para `novo_saldo` (a quantidade gravada é a diferença absoluta).

    Não faz commit: quem chama controla a transação (ex.: `get_connection()`).
    Retorna o id da movimentação criada.
    """
    if tipo not in TIPOS:
        raise ValueError(f"Tipo de movimentação inválido: {tipo}.")
    if origem not in ORIGENS:
        raise ValueError(f"Origem de movimentação inválida: {origem}.")
    if not usuario_email:
        raise ValueError("Usuário responsável é obrigatório.")

    produto = estoque_repo.bloquear_produto(conn, produto_id)
    if produto is None:
        raise ValueError(f"Produto id {produto_id} não encontrado.")

    saldo_anterior = int(produto["estoque_atual"])
    descricao = f"{produto['sku']} - {produto['nome']}"

    if tipo == "AJUSTE":
        if novo_saldo is None or novo_saldo < 0:
            raise ValueError("Informe um novo saldo válido (>= 0) para o ajuste.")
        saldo_posterior = int(novo_saldo)
        quantidade = abs(saldo_posterior - saldo_anterior)
        if quantidade == 0:
            raise ValueError("O novo saldo é igual ao saldo atual; nada a ajustar.")
    else:
        if quantidade is None or int(quantidade) <= 0:
            raise ValueError("A quantidade deve ser maior que zero.")
        quantidade = int(quantidade)
        if tipo == "ENTRADA":
            saldo_posterior = saldo_anterior + quantidade
        else:  # SAIDA
            if saldo_anterior < quantidade:
                raise ValueError(
                    f"Estoque insuficiente para o produto {descricao}: "
                    f"saldo atual {saldo_anterior}, solicitado {quantidade}."
                )
            saldo_posterior = saldo_anterior - quantidade

    return estoque_repo.gravar_movimentacao(
        conn,
        produto_id=produto_id,
        tipo=tipo,
        quantidade=quantidade,
        saldo_anterior=saldo_anterior,
        saldo_posterior=saldo_posterior,
        origem=origem,
        origem_id=origem_id,
        observacao=observacao,
        usuario_email=usuario_email,
    )


def ajustar_estoque_manual(
    produto_id: int,
    operacao: TipoMovimentacao,
    quantidade: int,
    observacao: str,
    usuario_email: str,
) -> int:
    """Ajuste manual de estoque em transação única.

    `operacao`:
    - "ENTRADA" / "SAIDA": `quantidade` é o quanto somar/subtrair.
    - "AJUSTE": `quantidade` é o novo saldo desejado (inventário).
    A justificativa (`observacao`) é obrigatória. Retorna o id da movimentação.
    """
    observacao = (observacao or "").strip()
    if not observacao:
        raise ValueError("A justificativa do ajuste é obrigatória.")
    if operacao == "AJUSTE":
        if quantidade is None or int(quantidade) < 0:
            raise ValueError("O novo saldo não pode ser negativo.")
    elif quantidade is None or int(quantidade) <= 0:
        raise ValueError("A quantidade deve ser maior que zero.")

    with get_connection() as conn:
        return registrar_movimentacao(
            conn,
            produto_id=produto_id,
            tipo=operacao,
            quantidade=int(quantidade),
            origem="AJUSTE_MANUAL",
            origem_id=None,
            observacao=observacao,
            usuario_email=usuario_email,
            novo_saldo=int(quantidade) if operacao == "AJUSTE" else None,
        )


def obter_resumo_estoque() -> dict[str, Any]:
    """Retorna total de produtos ativos, alertas de estoque baixo e valores em estoque."""
    totais = estoque_repo.obter_totais_estoque()
    return {
        "total_produtos": int(totais["total_produtos"]),
        "estoque_baixo": int(totais["estoque_baixo"]),
        "valor_custo": float(totais["valor_custo"]),
        "valor_venda": float(totais["valor_venda"]),
    }


def listar_saldos(busca: str | None = None, somente_criticos: bool = False) -> list[dict[str, Any]]:
    """Lista a posição de estoque dos produtos ativos."""
    return estoque_repo.listar_saldos(busca, somente_criticos)


def listar_movimentacoes(
    produto_id: int | None = None,
    tipo: str | None = None,
    origem: str | None = None,
) -> list[dict[str, Any]]:
    """Lista o kardex com filtros opcionais."""
    return estoque_repo.listar_movimentacoes(produto_id, tipo, origem)
