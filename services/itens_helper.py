"""Validações compartilhadas de itens (peças) de compras, vendas e ordens de serviço."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from psycopg2.extensions import connection as PGConnection

from repositories import estoque_repo

CENTAVOS = Decimal("0.01")
ZERO = Decimal("0.00")


def dinheiro(valor: Any, rotulo: str = "Valor") -> Decimal:
    """Converte para `Decimal` com 2 casas (arredondamento comercial)."""
    try:
        numero = Decimal(str(valor)) if valor is not None else None
    except (InvalidOperation, ValueError):
        numero = None
    if numero is None or not numero.is_finite():
        raise ValueError(f"{rotulo} inválido.")
    return numero.quantize(CENTAVOS, rounding=ROUND_HALF_UP)


def normalizar_itens(
    itens: Iterable[Mapping[str, Any]] | None,
    campo_valor: str,
    rotulo_valor: str,
    obrigatorio: bool = True,
) -> list[dict[str, Any]]:
    """Valida a lista de itens e calcula o subtotal de cada um.

    Cada item deve ter `produto_id`, `quantidade > 0` e `campo_valor >= 0`
    (ex.: `custo_unitario` ou `preco_unitario`). Peças repetidas não são aceitas.
    """
    lista = list(itens or [])
    if obrigatorio and not lista:
        raise ValueError("Adicione pelo menos 1 peça.")

    normalizados: list[dict[str, Any]] = []
    vistos: set[int] = set()
    for pos, item in enumerate(lista, start=1):
        try:
            produto_id = int(item["produto_id"])
            quantidade = int(item["quantidade"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Item {pos}: peça e quantidade são obrigatórias.") from exc
        if quantidade <= 0:
            raise ValueError(f"Item {pos}: a quantidade deve ser maior que zero.")
        if produto_id in vistos:
            raise ValueError(f"Item {pos}: a mesma peça foi informada mais de uma vez.")
        valor = dinheiro(item.get(campo_valor), f"Item {pos}: {rotulo_valor}")
        if valor < 0:
            raise ValueError(f"Item {pos}: {rotulo_valor} não pode ser negativo.")
        vistos.add(produto_id)
        normalizados.append({
            "produto_id": produto_id,
            "quantidade": quantidade,
            campo_valor: valor,
            "subtotal": (valor * quantidade).quantize(CENTAVOS, rounding=ROUND_HALF_UP),
        })
    return normalizados


def somar_subtotais(itens: Iterable[Mapping[str, Any]]) -> Decimal:
    """Soma os subtotais dos itens."""
    return sum((Decimal(str(i["subtotal"])) for i in itens), ZERO)


def bloquear_produtos(
    conn: PGConnection,
    itens: Iterable[Mapping[str, Any]],
    exigir_ativos: bool = True,
    exigir_saldo: bool = False,
) -> dict[int, dict[str, Any]]:
    """Bloqueia (`FOR UPDATE`) os produtos dos itens e valida existência, status e saldo.

    Retorna um dict `{produto_id: produto}`. Se `exigir_saldo=True`, todas as peças
    sem saldo suficiente são listadas na mensagem de erro.
    """
    quantidades: dict[int, int] = {}
    for item in itens:
        pid = int(item["produto_id"])
        quantidades[pid] = quantidades.get(pid, 0) + int(item["quantidade"])
    if not quantidades:
        return {}

    produtos = {int(p["id"]): p for p in estoque_repo.bloquear_produtos(conn, sorted(quantidades))}

    faltando = [str(pid) for pid in quantidades if pid not in produtos]
    if faltando:
        raise ValueError(f"Peça(s) não encontrada(s) (id): {', '.join(faltando)}.")

    if exigir_ativos:
        inativos = [f"{p['sku']} - {p['nome']}" for p in produtos.values() if not p["ativo"]]
        if inativos:
            raise ValueError(f"Peça(s) inativa(s) não podem ser utilizadas: {'; '.join(inativos)}.")

    if exigir_saldo:
        insuficientes = [
            f"{produtos[pid]['sku']} - {produtos[pid]['nome']} "
            f"(saldo {produtos[pid]['estoque_atual']}, solicitado {qtd})"
            for pid, qtd in quantidades.items()
            if int(produtos[pid]["estoque_atual"]) < qtd
        ]
        if insuficientes:
            raise ValueError("Estoque insuficiente para: " + "; ".join(insuficientes) + ".")

    return produtos
