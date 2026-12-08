"""Componentes de tela compartilhados por Compras, Vendas e Ordens de Serviço.

- Lista de itens (carrinho) mantida em `st.session_state`.
- Seleção de forma de pagamento / vencimento.
- Formatação de status e datas.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any, Literal

import pandas as pd
import streamlit as st

from services import financeiro_service as fin
from views.ui_helpers import brl, show_table, to_dataframe

ModoEstoque = Literal["ignorar", "avisar", "bloquear"]

DATETIME_FMT = "DD/MM/YYYY HH:mm"
DATE_FMT = "DD/MM/YYYY"
PRAZO_PADRAO_DIAS = 30

_STATUS_ICONES: dict[str, str] = {
    "ABERTA": "🟡",
    "PENDENTE": "🟡",
    "RECEBIDA": "🟢",
    "CONCLUIDA": "🟢",
    "PAGO": "🟢",
    "CANCELADA": "🔴",
    "CANCELADO": "🔴",
}


# ---------------------------------------------------------------------
# Formatação
# ---------------------------------------------------------------------
def rotulo_status(status: str | None) -> str:
    """Status com indicador colorido (ex.: '🟢 RECEBIDA')."""
    if not status:
        return "—"
    return f"{_STATUS_ICONES.get(status, '⚪')} {status}"


def data_br(valor: date | datetime | None, com_hora: bool = False) -> str:
    """Formata data (e hora, opcional) no padrão brasileiro."""
    if not valor:
        return "—"
    return valor.strftime("%d/%m/%Y %H:%M" if com_hora else "%d/%m/%Y")


def vencimento_padrao() -> date:
    """Data de vencimento sugerida para pagamentos a prazo."""
    return date.today() + timedelta(days=PRAZO_PADRAO_DIAS)


# ---------------------------------------------------------------------
# Estado de formulário (contador para limpar campos após salvar)
# ---------------------------------------------------------------------
def seq(nome: str) -> int:
    """Contador usado nas `key`s dos campos (trocar o valor = campos limpos)."""
    return int(st.session_state.get(f"seq_{nome}", 0))


def avancar_seq(nome: str) -> None:
    """Incrementa o contador, forçando campos vazios no próximo rerun."""
    st.session_state[f"seq_{nome}"] = seq(nome) + 1


# ---------------------------------------------------------------------
# Carrinho de itens (st.session_state)
# ---------------------------------------------------------------------
def _k(prefixo: str, nome: str) -> str:
    return f"{prefixo}_{nome}"


def obter_itens(prefixo: str) -> list[dict[str, Any]]:
    """Itens atuais do carrinho identificado por `prefixo`."""
    return st.session_state.setdefault(_k(prefixo, "itens"), [])


def limpar_itens(prefixo: str) -> None:
    """Esvazia o carrinho."""
    st.session_state[_k(prefixo, "itens")] = []
    st.session_state.pop(_k(prefixo, "remover_sel"), None)


def total_itens(itens: list[dict[str, Any]], campo_valor: str) -> float:
    """Soma `quantidade * campo_valor` dos itens do carrinho."""
    return round(sum(int(i["quantidade"]) * float(i[campo_valor]) for i in itens), 2)


def _mensagem(prefixo: str, tipo: str, texto: str) -> None:
    st.session_state[_k(prefixo, "msg")] = (tipo, texto)


def _adicionar_item(
    prefixo: str,
    produto: dict[str, Any],
    campo_valor: str,
    modo_estoque: ModoEstoque,
) -> None:
    """Callback do botão Adicionar: lê os campos do `session_state` e inclui o item."""
    pid = int(produto["id"])
    descricao = f"{produto['sku']} - {produto['nome']}"
    qtd = int(st.session_state.get(_k(prefixo, f"qtd_{pid}"), 1))
    valor = round(float(st.session_state.get(_k(prefixo, f"valor_{pid}"), 0.0)), 2)
    saldo = int(produto["estoque_atual"])
    itens = obter_itens(prefixo)

    if any(i["produto_id"] == pid for i in itens):
        _mensagem(prefixo, "warning",
                  f"A peça **{descricao}** já está na lista. Remova-a para alterar quantidade ou valor.")
        return
    if modo_estoque == "bloquear" and qtd > saldo:
        _mensagem(prefixo, "error",
                  f"Estoque insuficiente para **{descricao}**: disponível {saldo}, solicitado {qtd}.")
        return

    itens.append({
        "produto_id": pid,
        "sku": produto["sku"],
        "nome": produto["nome"],
        "quantidade": qtd,
        campo_valor: valor,
    })
    if modo_estoque == "avisar" and qtd > saldo:
        _mensagem(prefixo, "warning",
                  f"**{descricao}** adicionada, mas o estoque atual ({saldo}) é menor que a "
                  f"quantidade ({qtd}). A baixa só será possível com saldo suficiente.")
    else:
        _mensagem(prefixo, "success", f"**{descricao}** adicionada ({qtd} un.).")

    # Limpa a seleção para a próxima peça.
    st.session_state[_k(prefixo, "produto_sel")] = None
    st.session_state.pop(_k(prefixo, f"qtd_{pid}"), None)
    st.session_state.pop(_k(prefixo, f"valor_{pid}"), None)


def _remover_item(prefixo: str) -> None:
    """Callback do botão Remover."""
    idx = st.session_state.get(_k(prefixo, "remover_sel"))
    itens = obter_itens(prefixo)
    if idx is not None and 0 <= idx < len(itens):
        removido = itens.pop(idx)
        _mensagem(prefixo, "info", f"**{removido['sku']} - {removido['nome']}** removida da lista.")
    st.session_state[_k(prefixo, "remover_sel")] = None


def _limpar_itens_callback(prefixo: str) -> None:
    limpar_itens(prefixo)
    _mensagem(prefixo, "info", "Lista de peças limpa.")


def render_carrinho(
    prefixo: str,
    produtos: dict[int, dict[str, Any]],
    campo_valor: str,
    rotulo_valor: str,
    valor_sugerido: Callable[[dict[str, Any]], float],
    modo_estoque: ModoEstoque = "ignorar",
) -> list[dict[str, Any]]:
    """Seleção de peças + tabela de itens com subtotal, remoção e limpeza.

    Retorna a lista de itens (`produto_id`, `quantidade`, `campo_valor`, `sku`, `nome`).
    """
    itens = obter_itens(prefixo)

    if not produtos:
        st.info("Nenhuma peça ativa cadastrada. Cadastre peças no módulo **Cadastros**.")
    else:
        c1, c2, c3, c4 = st.columns([5, 1.3, 1.8, 1.6], vertical_alignment="bottom")
        pid = c1.selectbox(
            "Peça",
            options=list(produtos),
            index=None,
            placeholder="Selecione uma peça para adicionar...",
            format_func=lambda i: f"{produtos[i]['sku']} - {produtos[i]['nome']} "
            f"(estoque: {produtos[i]['estoque_atual']})",
            key=_k(prefixo, "produto_sel"),
        )
        if pid is not None:
            p = produtos[pid]
            c2.number_input("Qtd.", min_value=1, step=1, value=1, key=_k(prefixo, f"qtd_{pid}"))
            c3.number_input(rotulo_valor, min_value=0.0, step=0.01, format="%.2f",
                            value=float(valor_sugerido(p)), key=_k(prefixo, f"valor_{pid}"))
            c4.button("➕ Adicionar", key=_k(prefixo, "btn_add"), width="stretch",
                      on_click=_adicionar_item, args=(prefixo, p, campo_valor, modo_estoque))
            info = (f"📦 Estoque disponível: **{p['estoque_atual']}** un. · "
                    f"💲 Preço de venda sugerido: **{brl(p['preco_venda'])}** · "
                    f"Último custo: **{brl(p['preco_custo'])}**")
            if p.get("localizacao"):
                info += f" · 📍 {p['localizacao']}"
            st.caption(info)
            if modo_estoque != "ignorar" and int(p["estoque_atual"]) <= 0:
                st.warning("Esta peça está sem estoque.")

    msg = st.session_state.pop(_k(prefixo, "msg"), None)
    if msg:
        getattr(st, msg[0])(msg[1])

    if not itens:
        st.info("Nenhuma peça adicionada.")
        return itens

    df = pd.DataFrame(itens)
    df["subtotal"] = df["quantidade"] * df[campo_valor]
    show_table(
        df[["sku", "nome", "quantidade", campo_valor, "subtotal"]],
        column_config={
            "sku": "SKU",
            "nome": "Peça",
            "quantidade": "Qtd.",
            campo_valor: st.column_config.NumberColumn(rotulo_valor, format="R$ %.2f"),
            "subtotal": st.column_config.NumberColumn("Subtotal", format="R$ %.2f"),
        },
    )

    c1, c2, c3 = st.columns([4, 1.4, 1.4], vertical_alignment="bottom")
    c1.selectbox(
        "Remover item",
        options=list(range(len(itens))),
        index=None,
        placeholder="Selecione um item para remover...",
        format_func=lambda i: f"{itens[i]['sku']} - {itens[i]['nome']} ({itens[i]['quantidade']} un.)",
        key=_k(prefixo, "remover_sel"),
    )
    c2.button("🗑️ Remover", key=_k(prefixo, "btn_remover"), width="stretch",
              disabled=st.session_state.get(_k(prefixo, "remover_sel")) is None,
              on_click=_remover_item, args=(prefixo,))
    c3.button("🧹 Limpar itens", key=_k(prefixo, "btn_limpar"), width="stretch",
              on_click=_limpar_itens_callback, args=(prefixo,))
    return itens


# ---------------------------------------------------------------------
# Pagamento
# ---------------------------------------------------------------------
def render_pagamento(key: str) -> tuple[str | None, date]:
    """Forma de pagamento + vencimento. À vista: vencimento = hoje (lançamento PAGO)."""
    c1, c2 = st.columns(2)
    forma = c1.selectbox(
        "Forma de pagamento *",
        options=list(fin.FORMAS_PAGAMENTO),
        index=None,
        placeholder="Selecione a forma de pagamento...",
        key=f"{key}_forma",
    )
    if fin.eh_a_vista(forma):
        c2.date_input("Vencimento", value=date.today(), format=DATE_FMT, disabled=True,
                      key=f"{key}_venc_avista")
        st.caption("💵 Pagamento à vista: o lançamento financeiro será registrado como **PAGO**.")
        return forma, date.today()

    vencimento = c2.date_input("Vencimento *", value=vencimento_padrao(), format=DATE_FMT,
                               key=f"{key}_venc_prazo")
    if forma:
        st.caption("🗓️ Pagamento a prazo: o lançamento ficará **PENDENTE** até a baixa no Financeiro.")
    return forma, vencimento


# ---------------------------------------------------------------------
# Tabela de itens já gravados (detalhe de compra/venda/OS)
# ---------------------------------------------------------------------
def mostrar_itens_gravados(rows: list[dict[str, Any]], campo_valor: str, rotulo_valor: str) -> None:
    """Exibe os itens gravados no banco (com SKU, peça, qtd., valor e subtotal)."""
    df = to_dataframe(rows, (campo_valor, "subtotal"))
    if not df.empty:
        df = df[["sku", "produto", "quantidade", campo_valor, "subtotal"]]
    show_table(
        df,
        column_config={
            "sku": "SKU",
            "produto": "Peça",
            "quantidade": "Qtd.",
            campo_valor: st.column_config.NumberColumn(rotulo_valor, format="R$ %.2f"),
            "subtotal": st.column_config.NumberColumn("Subtotal", format="R$ %.2f"),
        },
    )
