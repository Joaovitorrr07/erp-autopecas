"""Tela de Compras: novo pedido de compra e gestão de pedidos (recebimento/cancelamento)."""

from __future__ import annotations

import streamlit as st

from config.auth import AuthUser
from services import cadastros_service, compras_service as svc
from views.componentes import (
    DATE_FMT,
    DATETIME_FMT,
    avancar_seq,
    data_br,
    limpar_itens,
    mostrar_itens_gravados,
    render_carrinho,
    rotulo_status,
    seq,
    total_itens,
    vencimento_padrao,
)
from views.ui_helpers import brl, flash, format_doc, show_flash, show_table, to_dataframe

_SECOES = ["Nova Compra", "Pedidos de Compra"]
_PREFIXO = "cmp"
_SEQ = "nova_compra"


# =====================================================================
# NOVA COMPRA
# =====================================================================
def _render_nova_compra(user: AuthUser) -> None:
    fornecedores = {f["id"]: f for f in cadastros_service.listar_fornecedores()}
    produtos = {p["id"]: p for p in cadastros_service.listar_produtos()}
    if not fornecedores:
        st.info("Cadastre ao menos um fornecedor ativo no módulo **Cadastros** para registrar compras.")
        return

    s = seq(_SEQ)
    st.subheader("1. Fornecedor")
    fornecedor_id = st.selectbox(
        "Fornecedor *",
        options=list(fornecedores),
        index=None,
        placeholder="Selecione o fornecedor...",
        format_func=lambda i: fornecedores[i]["nome"]
        + (f" ({format_doc(fornecedores[i]['cnpj'])})" if fornecedores[i]["cnpj"] else ""),
        key=f"cmp_fornecedor_{s}",
    )

    st.subheader("2. Peças")
    itens = render_carrinho(
        _PREFIXO,
        produtos,
        campo_valor="custo_unitario",
        rotulo_valor="Custo unit. (R$)",
        valor_sugerido=lambda p: float(p["preco_custo"]),
        modo_estoque="ignorar",
    )

    st.subheader("3. Fatura")
    c1, c2 = st.columns(2)
    vencimento = c1.date_input("Vencimento da fatura *", value=vencimento_padrao(),
                               format=DATE_FMT, key=f"cmp_vencimento_{s}")
    c2.metric("Valor total da compra", brl(total_itens(itens, "custo_unitario")), border=True)
    observacao = st.text_area("Observação", placeholder="Ex.: nº da nota fiscal, condições...",
                              key=f"cmp_obs_{s}")
    recebida = st.checkbox("Já recebida (dar entrada imediata no estoque)", key=f"cmp_recebida_{s}")
    if recebida:
        st.caption("Ao salvar: entrada no estoque, atualização do custo das peças e conta a pagar gerada.")
    else:
        st.caption("O pedido ficará **ABERTO**; estoque e financeiro serão atualizados ao confirmar o recebimento.")

    if st.button("💾 Salvar compra", type="primary"):
        if fornecedor_id is None:
            st.error("Selecione o fornecedor.")
            return
        if not itens:
            st.error("Adicione pelo menos 1 peça à compra.")
            return
        try:
            compra_id = svc.registrar_compra(
                fornecedor_id, itens, vencimento,
                "RECEBIDA" if recebida else "ABERTA", user["email"], observacao,
            )
            if recebida:
                flash("success", f"Compra **#{compra_id}** registrada e **recebida**: estoque "
                                 "atualizado e conta a pagar gerada.")
            else:
                flash("success", f"Pedido de compra **#{compra_id}** registrado com status **ABERTA**.")
            limpar_itens(_PREFIXO)
            avancar_seq(_SEQ)
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))
        except Exception as exc:  # noqa: BLE001
            st.error(f"Erro inesperado ao salvar a compra: {exc}")


# =====================================================================
# PEDIDOS DE COMPRA
# =====================================================================
def _render_pedidos(user: AuthUser) -> None:
    c1, _ = st.columns([1, 3])
    status = c1.selectbox("Status", ["Todos", *svc.STATUS], key="cmp_ped_status")
    compras = svc.listar_compras(None if status == "Todos" else status)

    df = to_dataframe(compras, ("valor_total",))
    if not df.empty:
        df["status"] = df["status"].map(rotulo_status)
        df["status_financeiro"] = df["status_financeiro"].map(rotulo_status)
        df = df[["id", "data_compra", "fornecedor", "qtd_itens", "valor_total",
                 "status", "status_financeiro", "usuario_email"]]
    show_table(
        df,
        column_config={
            "id": st.column_config.NumberColumn("Nº", format="%d"),
            "data_compra": st.column_config.DatetimeColumn("Data", format=DATETIME_FMT),
            "fornecedor": "Fornecedor",
            "qtd_itens": "Itens",
            "valor_total": st.column_config.NumberColumn("Total", format="R$ %.2f"),
            "status": "Status",
            "status_financeiro": "Financeiro",
            "usuario_email": "Usuário",
        },
    )
    if not compras:
        return

    mapa = {c["id"]: c for c in compras}
    compra_id = st.selectbox(
        "Detalhar pedido",
        options=list(mapa),
        index=None,
        placeholder="Selecione um pedido para ver os itens...",
        format_func=lambda i: f"#{i} · {mapa[i]['fornecedor']} · {data_br(mapa[i]['data_compra'])} "
        f"· {mapa[i]['status']} · {brl(mapa[i]['valor_total'])}",
        key="cmp_ped_sel",
    )
    if compra_id is None:
        return

    c = mapa[compra_id]
    with st.container(border=True):
        st.markdown(f"#### Pedido #{compra_id} — {c['fornecedor']}")
        st.caption(
            f"Status: **{rotulo_status(c['status'])}** · Data: **{data_br(c['data_compra'], True)}** · "
            f"Total: **{brl(c['valor_total'])}** · Usuário: {c['usuario_email']}"
        )
        if c["observacao"]:
            st.caption(f"Observação: {c['observacao']}")
        mostrar_itens_gravados(svc.listar_itens(compra_id), "custo_unitario", "Custo unit.")

        if c["status"] != "ABERTA":
            return
        a, b, d = st.columns([2, 1.6, 1.4], vertical_alignment="bottom")
        vencimento = a.date_input("Vencimento da fatura *", value=vencimento_padrao(),
                                  format=DATE_FMT, key=f"cmp_ped_venc_{compra_id}")
        receber = b.button("✅ Confirmar Recebimento", type="primary", width="stretch",
                           key=f"cmp_receber_{compra_id}")
        cancelar = d.button("❌ Cancelar pedido", width="stretch", key=f"cmp_cancelar_{compra_id}")
        try:
            if receber:
                svc.confirmar_recebimento(compra_id, vencimento, user["email"])
                flash("success", f"Recebimento da compra **#{compra_id}** confirmado: estoque "
                                 "atualizado e conta a pagar gerada.")
                st.rerun()
            if cancelar:
                svc.cancelar_compra(compra_id)
                flash("success", f"Pedido de compra **#{compra_id}** cancelado.")
                st.rerun()
        except ValueError as exc:
            st.error(str(exc))
        except Exception as exc:  # noqa: BLE001
            st.error(f"Erro inesperado ao atualizar a compra: {exc}")


# =====================================================================
# ENTRADA DA TELA
# =====================================================================
def render_compras(user: AuthUser) -> None:
    """Renderiza o módulo de Compras."""
    st.title("🛒 Compras")
    show_flash()

    secao = st.radio(
        "Seção",
        _SECOES,
        horizontal=True,
        key="compras_secao_ativa",
        label_visibility="collapsed",
    )
    try:
        if secao == "Pedidos de Compra":
            _render_pedidos(user)
        else:
            _render_nova_compra(user)
    except Exception as exc:  # noqa: BLE001 - falha de conexão, etc.
        st.error(f"Não foi possível carregar as compras: {exc}")
