"""Tela de Estoque: posição, ajuste manual e kardex."""

from __future__ import annotations

import streamlit as st

from config.auth import AuthUser
from services import cadastros_service, estoque_service as svc
from views.ui_helpers import brl, flash, show_flash, show_table, to_dataframe

_DATETIME_FMT = "DD/MM/YYYY HH:mm"


def _render_metricas() -> None:
    """Quatro métricas de resumo do estoque."""
    resumo = svc.obter_resumo_estoque()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Produtos Ativos", resumo["total_produtos"], border=True)
    c2.metric(
        "Alertas de Estoque Mínimo",
        resumo["estoque_baixo"],
        border=True,
        help="Produtos com estoque atual menor ou igual ao estoque mínimo.",
    )
    c3.metric("Valor em Estoque (Custo)", brl(resumo["valor_custo"]), border=True)
    c4.metric("Valor em Estoque (Venda)", brl(resumo["valor_venda"]), border=True)


def _render_posicao() -> None:
    """Aba 1: posição atual de estoque."""
    c1, c2 = st.columns([4, 2], vertical_alignment="bottom")
    busca = c1.text_input("Buscar por SKU, nome ou marca", key="est_busca")
    somente_criticos = c2.checkbox("Somente abaixo do estoque mínimo", key="est_criticos")

    df = to_dataframe(svc.listar_saldos(busca, somente_criticos), ("preco_custo", "preco_venda"))
    if not df.empty:
        df["status"] = df["estoque_baixo"].map(lambda baixo: "Crítico" if baixo else "OK")
        df["valor_custo"] = df["estoque_atual"] * df["preco_custo"]
        df = df[["status", "sku", "nome", "categoria", "marca", "localizacao",
                 "estoque_atual", "estoque_minimo", "preco_custo", "valor_custo"]]
        df = df.style.map(
            lambda v: "color: #d32f2f; font-weight: 600" if v == "Crítico" else "color: #2e7d32",
            subset=["status"],
        )
    show_table(
        df,
        column_config={
            "status": "Status",
            "sku": "SKU",
            "nome": "Produto",
            "categoria": "Categoria",
            "marca": "Marca",
            "localizacao": "Localização",
            "estoque_atual": "Estoque Atual",
            "estoque_minimo": "Estoque Mínimo",
            "preco_custo": st.column_config.NumberColumn("Custo Unit.", format="R$ %.2f"),
            "valor_custo": st.column_config.NumberColumn("Total (Custo)", format="R$ %.2f"),
        },
    )


def _render_ajuste(user: AuthUser) -> None:
    """Aba 2: ajuste manual de estoque (entrada ou saída)."""
    produtos = {p["id"]: p for p in cadastros_service.listar_produtos()}
    if not produtos:
        st.info("Cadastre produtos ativos para realizar ajustes.")
        return

    with st.form("form_ajuste_estoque", clear_on_submit=True):
        produto_id = st.selectbox(
            "Produto *",
            options=list(produtos),
            format_func=lambda i: f"{produtos[i]['sku']} - {produtos[i]['nome']} "
            f"(saldo: {produtos[i]['estoque_atual']})",
        )
        c1, c2 = st.columns(2)
        operacao = c1.radio("Tipo *", ["ENTRADA", "SAIDA"], horizontal=True)
        quantidade = c2.number_input("Quantidade *", min_value=1, step=1)
        justificativa = st.text_area(
            "Justificativa *", placeholder="Ex.: inventário, avaria, devolução, perda..."
        )
        if st.form_submit_button("Registrar ajuste", type="primary"):
            try:
                svc.ajustar_estoque_manual(
                    produto_id, operacao, int(quantidade), justificativa, user["email"]
                )
                p = produtos[produto_id]
                flash("success", f"Ajuste de **{operacao}** ({int(quantidade)} un.) registrado para "
                                 f"**{p['sku']} - {p['nome']}**.")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
            except Exception as exc:  # noqa: BLE001
                st.error(f"Erro inesperado ao registrar ajuste: {exc}")


def _render_kardex() -> None:
    """Aba 3: histórico de movimentações (kardex)."""
    produtos = {p["id"]: p for p in cadastros_service.listar_produtos(incluir_inativos=True)}

    c1, c2, c3 = st.columns([3, 1, 1])
    produto_id = c1.selectbox(
        "Produto",
        options=[None, *produtos],
        format_func=lambda i: "Todos" if i is None else f"{produtos[i]['sku']} - {produtos[i]['nome']}",
        key="kardex_prod",
    )
    tipo = c2.selectbox("Tipo", ["Todos", *svc.TIPOS], key="kardex_tipo")
    origem = c3.selectbox("Origem", ["Todas", *svc.ORIGENS], key="kardex_origem")

    df = to_dataframe(
        svc.listar_movimentacoes(
            produto_id=produto_id,
            tipo=None if tipo == "Todos" else tipo,
            origem=None if origem == "Todas" else origem,
        )
    )
    if not df.empty:
        df["produto"] = df["sku"] + " - " + df["produto"]
        df = df[["data_movimentacao", "produto", "tipo", "quantidade", "saldo_anterior",
                 "saldo_posterior", "origem", "origem_id", "observacao", "usuario_email"]]
    show_table(
        df,
        column_config={
            "data_movimentacao": st.column_config.DatetimeColumn("Data/Hora", format=_DATETIME_FMT),
            "produto": "Produto",
            "tipo": "Tipo",
            "quantidade": "Qtd.",
            "saldo_anterior": "Saldo Anterior",
            "saldo_posterior": "Saldo Posterior",
            "origem": "Origem",
            "origem_id": "Nº Origem",
            "observacao": "Observação",
            "usuario_email": "Usuário",
        },
    )
    st.caption("Exibindo as 500 movimentações mais recentes conforme os filtros.")


def render_estoque(user: AuthUser) -> None:
    """Renderiza o módulo de Estoque."""
    st.title("📦 Estoque")
    show_flash()

    try:
        _render_metricas()
        tab_pos, tab_ajuste, tab_kardex = st.tabs(
            ["Posição de Estoque", "Ajuste Manual", "Histórico de Movimentações (Kardex)"]
        )
        with tab_pos:
            _render_posicao()
        with tab_ajuste:
            _render_ajuste(user)
        with tab_kardex:
            _render_kardex()
    except Exception as exc:  # noqa: BLE001 - falha de conexão, etc.
        st.error(f"Não foi possível carregar o estoque: {exc}")
