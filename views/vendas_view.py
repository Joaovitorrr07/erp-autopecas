"""Tela de Vendas: venda de balcão (carrinho) e histórico com cancelamento/estorno."""

from __future__ import annotations
from typing import Any

import pandas as pd
import streamlit as st

from config.auth import AuthUser
from services import cadastros_service, vendas_service as svc
from views.componentes import (
    DATETIME_FMT,
    avancar_seq,
    data_br,
    limpar_itens,
    mostrar_itens_gravados,
    render_carrinho,
    render_pagamento,
    rotulo_status,
    seq,
    total_itens,
)
from views.ui_helpers import brl, flash, format_doc, show_flash, show_table, to_dataframe

_SECOES = ["Nova Venda", "Histórico de Vendas"]
_PREFIXO = "ven"
_SEQ = "nova_venda"


def _nome_cliente(nome: Any) -> str:
    if nome is None or pd.isna(nome) or not str(nome).strip():
        return "Cliente não identificado"
    return str(nome).strip()


# =====================================================================
# NOVA VENDA
# =====================================================================
def _render_nova_venda(user: AuthUser) -> None:
    clientes = {c["id"]: c for c in cadastros_service.listar_clientes()}
    produtos = {p["id"]: p for p in cadastros_service.listar_produtos()}
    if not clientes:
        st.info("Cadastre ao menos um cliente ativo no módulo **Cadastros** para registrar vendas.")
        return

    s = seq(_SEQ)
    st.subheader("1. Cliente")
    cliente_id = st.selectbox(
        "Cliente *",
        options=list(clientes),
        index=None,
        placeholder="Selecione o cliente...",
        format_func=lambda i: clientes[i]["nome"]
        + (f" ({format_doc(clientes[i]['cpf_cnpj'])})" if clientes[i]["cpf_cnpj"] else ""),
        key=f"ven_cliente_{s}",
    )

    st.subheader("2. Carrinho")
    itens = render_carrinho(
        _PREFIXO,
        produtos,
        campo_valor="preco_unitario",
        rotulo_valor="Preço unit. (R$)",
        valor_sugerido=lambda p: float(p["preco_venda"]),
        modo_estoque="bloquear",
    )

    st.subheader("3. Pagamento")
    forma, vencimento = render_pagamento(f"ven_pag_{s}")
    c1, c2 = st.columns(2)
    c1.metric("Itens no carrinho", sum(int(i["quantidade"]) for i in itens), border=True)
    c2.metric("Total da venda", brl(total_itens(itens, "preco_unitario")), border=True)
    observacao = st.text_area("Observação", key=f"ven_obs_{s}")

    if st.button("✅ Finalizar venda", type="primary"):
        if cliente_id is None:
            st.error("Selecione o cliente.")
            return
        if not itens:
            st.error("Adicione pelo menos 1 peça ao carrinho.")
            return
        if forma is None:
            st.error("Selecione a forma de pagamento.")
            return
        try:
            venda_id = svc.registrar_venda(cliente_id, forma, vencimento, itens,
                                           user["email"], observacao)
            situacao = "recebida (**PAGO**)" if forma in ("Dinheiro", "PIX", "Cartão Débito") \
                else f"a receber (**PENDENTE**, vence em {data_br(vencimento)})"
            flash("success", f"Venda **#{venda_id}** finalizada: estoque baixado e conta {situacao}.")
            limpar_itens(_PREFIXO)
            avancar_seq(_SEQ)
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))
        except Exception as exc:  # noqa: BLE001
            st.error(f"Erro inesperado ao finalizar a venda: {exc}")


# =====================================================================
# HISTÓRICO DE VENDAS
# =====================================================================
def _render_historico(user: AuthUser) -> None:
    c1, _ = st.columns([1, 3])
    status = c1.selectbox("Status", ["Todos", *svc.STATUS], key="ven_hist_status")
    vendas = svc.listar_vendas(None if status == "Todos" else status)

    df = to_dataframe(vendas, ("valor_total",))
    if not df.empty:
        df["cliente"] = df["cliente"].map(_nome_cliente)
        df["status"] = df["status"].map(rotulo_status)
        df["status_financeiro"] = df["status_financeiro"].map(rotulo_status)
        df = df[["id", "data_venda", "cliente", "qtd_itens", "forma_pagamento", "valor_total",
                 "status", "status_financeiro", "usuario_email"]]
    show_table(
        df,
        column_config={
            "id": st.column_config.NumberColumn("Nº", format="%d"),
            "data_venda": st.column_config.DatetimeColumn("Data", format=DATETIME_FMT),
            "cliente": "Cliente",
            "qtd_itens": "Itens",
            "forma_pagamento": "Pagamento",
            "valor_total": st.column_config.NumberColumn("Total", format="R$ %.2f"),
            "status": "Status",
            "status_financeiro": "Financeiro",
            "usuario_email": "Usuário",
        },
    )
    if not vendas:
        return

    mapa = {v["id"]: v for v in vendas}
    venda_id = st.selectbox(
        "Detalhar venda",
        options=list(mapa),
        index=None,
        placeholder="Selecione uma venda para ver os itens...",
        format_func=lambda i: f"#{i} · {_nome_cliente(mapa[i]['cliente'])} · "
        f"{data_br(mapa[i]['data_venda'])} · {mapa[i]['status']} · {brl(mapa[i]['valor_total'])}",
        key="ven_hist_sel",
    )
    if venda_id is None:
        return

    v = mapa[venda_id]
    with st.container(border=True):
        st.markdown(f"#### Venda #{venda_id} — {_nome_cliente(v['cliente'])}")
        st.caption(
            f"Status: **{rotulo_status(v['status'])}** · Data: **{data_br(v['data_venda'], True)}** · "
            f"Pagamento: **{v['forma_pagamento']}** · Financeiro: **{rotulo_status(v['status_financeiro'])}** · "
            f"Total: **{brl(v['valor_total'])}** · Usuário: {v['usuario_email']}"
        )
        if v["observacao"]:
            st.caption(f"Observação: {v['observacao']}")
        mostrar_itens_gravados(svc.listar_itens(venda_id), "preco_unitario", "Preço unit.")

        if v["status"] != "CONCLUIDA":
            return
        st.caption("O cancelamento devolve as peças ao estoque e cancela o lançamento financeiro.")
        if st.button("❌ Cancelar venda", key=f"ven_cancelar_{venda_id}"):
            try:
                svc.cancelar_venda(venda_id, user["email"])
                flash("success", f"Venda **#{venda_id}** cancelada: peças devolvidas ao estoque e "
                                 "lançamento financeiro cancelado.")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
            except Exception as exc:  # noqa: BLE001
                st.error(f"Erro inesperado ao cancelar a venda: {exc}")


# =====================================================================
# ENTRADA DA TELA
# =====================================================================
def render_vendas(user: AuthUser) -> None:
    """Renderiza o módulo de Vendas."""
    st.title("💰 Vendas")
    show_flash()

    secao = st.radio(
        "Seção",
        _SECOES,
        horizontal=True,
        key="vendas_secao_ativa",
        label_visibility="collapsed",
    )
    try:
        if secao == "Histórico de Vendas":
            _render_historico(user)
        else:
            _render_nova_venda(user)
    except Exception as exc:  # noqa: BLE001 - falha de conexão, etc.
        st.error(f"Não foi possível carregar as vendas: {exc}")
