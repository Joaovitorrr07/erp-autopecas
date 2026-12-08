"""Tela do módulo Financeiro (Contas a Pagar, Contas a Receber e Fluxo de Caixa)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

import pandas as pd
import streamlit as st

from config.auth import AuthUser
from services import financeiro_service
from views.ui_helpers import brl, flash, show_flash, show_table, to_dataframe

ORIGEM_ROTULOS: dict[str, str] = {
    "COMPRA": "Compra",
    "VENDA": "Venda",
    "ORDEM_SERVICO": "Ordem de Serviço",
    "MANUAL": "Lançamento Manual",
}


def _fmt_data(valor: date | datetime | None, com_hora: bool = False) -> str:
    if valor is None:
        return "-"
    if isinstance(valor, datetime):
        return valor.strftime("%d/%m/%Y %H:%M" if com_hora else "%d/%m/%Y")
    return valor.strftime("%d/%m/%Y")


def _situacao_visual(row: dict[str, Any]) -> str:
    status = row["status"]
    venc: date = row["data_vencimento"]
    if status == "PENDENTE" and venc < date.today():
        return "🔴 VENCIDO"
    if status == "PENDENTE":
        return "🟡 PENDENTE"
    if status == "PAGO":
        return "🟢 PAGO"
    return "⚪ CANCELADO"


def _render_kpis(dash: dict[str, Any]) -> None:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric(
        "Saldo Realizado (Caixa)",
        brl(dash["saldo_realizado"]),
        help="Total já recebido (Pago) menos total já pago (Pago).",
    )
    c2.metric(
        "A Receber (Pendente)",
        brl(dash["a_receber_pendente"]),
        delta=f"Vencido: {brl(dash['a_receber_vencido'])}" if dash["a_receber_vencido"] > 0 else None,
        delta_color="inverse",
    )
    c3.metric(
        "A Pagar (Pendente)",
        brl(dash["a_pagar_pendente"]),
        delta=f"Vencido: {brl(dash['a_pagar_vencido'])}" if dash["a_pagar_vencido"] > 0 else None,
        delta_color="inverse",
    )
    c4.metric(
        "Saldo Projetado",
        brl(dash["saldo_projetado"]),
        help="Saldo Realizado + Contas a Receber Pendentes - Contas a Pagar Pendentes.",
    )


def _render_resumo_fluxo(dash: dict[str, Any]) -> None:
    col_graf, col_cat = st.columns([1.1, 1.4])

    with col_graf:
        st.subheader("Entradas vs. Saídas")
        df_chart = pd.DataFrame(
            {
                "Realizado (Pago)": [float(dash["recebido_pago"]), float(dash["pago_total"])],
                "Previsto (Pendente)": [
                    float(dash["a_receber_pendente"]),
                    float(dash["a_pagar_pendente"]),
                ],
            },
            index=["Receitas (Entradas)", "Despesas (Saídas)"],
        )
        st.bar_chart(df_chart, height=300)

    with col_cat:
        st.subheader("Consolidado por Categoria")
        categorias = dash["categorias"]
        if not categorias:
            st.info("Ainda não há lançamentos financeiros ativos.")
        else:
            rows_cat = [
                {
                    "Tipo": "Receber" if r["tipo"] == "RECEBER" else "Pagar",
                    "Categoria": r["categoria"],
                    "Pendente": float(r["pendente"]),
                    "Pago": float(r["pago"]),
                    "Total": float(r["total"]),
                }
                for r in categorias
            ]
            df_cat = pd.DataFrame(rows_cat)
            show_table(
                df_cat,
                column_config={
                    "Pendente": st.column_config.NumberColumn("Pendente", format="R$ %.2f"),
                    "Pago": st.column_config.NumberColumn("Pago", format="R$ %.2f"),
                    "Total": st.column_config.NumberColumn("Total", format="R$ %.2f"),
                },
            )

    st.divider()
    st.subheader("Próximos Vencimentos e Contas em Atraso")
    pendentes = financeiro_service.listar_lancamentos(status="PENDENTE")[:10]
    if not pendentes:
        st.success("Nenhuma conta pendente no momento.")
    else:
        rows_pend = [
            {
                "ID": r["id"],
                "Tipo": "Receber" if r["tipo"] == "RECEBER" else "Pagar",
                "Situação": _situacao_visual(r),
                "Vencimento": _fmt_data(r["data_vencimento"]),
                "Categoria": r["categoria"],
                "Descrição": r["descricao"],
                "Origem": ORIGEM_ROTULOS.get(r["origem"], r["origem"]),
                "Valor": float(r["valor"]),
            }
            for r in pendentes
        ]
        show_table(
            pd.DataFrame(rows_pend),
            column_config={
                "Valor": st.column_config.NumberColumn("Valor", format="R$ %.2f"),
            },
        )


def _render_contas(tipo: str) -> None:
    eh_receber = tipo == "RECEBER"
    titulo = "Contas a Receber" if eh_receber else "Contas a Pagar"
    prefixo = "receber" if eh_receber else "pagar"

    st.subheader(titulo)

    f1, f2, f3 = st.columns([1.2, 1.2, 2])
    filtro_status = f1.selectbox(
        "Status",
        ["Todos", "Pendente", "Em Atraso (Vencido)", "Pago", "Cancelado"],
        key=f"fin_status_{prefixo}",
    )
    filtro_origem = f2.selectbox(
        "Origem",
        ["Todas", "VENDA", "ORDEM_SERVICO", "COMPRA", "MANUAL"],
        format_func=lambda x: "Todas" if x == "Todas" else ORIGEM_ROTULOS.get(x, x),
        key=f"fin_origem_{prefixo}",
    )
    busca = f3.text_input(
        "Buscar por descrição ou categoria",
        key=f"fin_busca_{prefixo}",
    )

    status_param: str | None = None
    somente_vencidos = False
    if filtro_status == "Pendente":
        status_param = "PENDENTE"
    elif filtro_status == "Em Atraso (Vencido)":
        somente_vencidos = True
    elif filtro_status == "Pago":
        status_param = "PAGO"
    elif filtro_status == "Cancelado":
        status_param = "CANCELADO"

    lancamentos = financeiro_service.listar_lancamentos(
        tipo=tipo,
        status=status_param,
        somente_vencidos=somente_vencidos,
        origem=None if filtro_origem == "Todas" else filtro_origem,
        busca=busca,
    )

    if lancamentos:
        tabela = [
            {
                "ID": r["id"],
                "Vencimento": _fmt_data(r["data_vencimento"]),
                "Situação": _situacao_visual(r),
                "Categoria": r["categoria"],
                "Descrição": r["descricao"],
                "Origem": (
                    f"{ORIGEM_ROTULOS.get(r['origem'], r['origem'])} #{r['origem_id']}"
                    if r["origem_id"]
                    else ORIGEM_ROTULOS.get(r["origem"], r["origem"])
                ),
                "Forma Pgto": r["forma_pagamento"] or "-",
                "Valor": float(r["valor"]),
                "Data Pgto": _fmt_data(r["data_pagamento"], com_hora=True),
            }
            for r in lancamentos
        ]
        df = to_dataframe(tabela, numeric_cols=["Valor"])
        show_table(
            df,
            column_config={
                "Valor": st.column_config.NumberColumn("Valor", format="R$ %.2f"),
            },
        )
    else:
        st.info("Nenhum lançamento encontrado com os filtros selecionados.")

    pendentes = [r for r in lancamentos if r["status"] == "PENDENTE"]
    if not pendentes:
        return

    st.divider()
    st.markdown("#### Baixar ou Cancelar Lançamento Pendente")

    selecionado = st.selectbox(
        "Selecione o lançamento",
        options=pendentes,
        index=None,
        placeholder="Escolha um lançamento pendente para liquidar...",
        format_func=lambda r: (
            f"#{r['id']} | Venc: {_fmt_data(r['data_vencimento'])} | "
            f"{r['descricao']} ({brl(r['valor'])})"
        ),
        key=f"fin_sel_{prefixo}",
    )

    if selecionado is not None:
        formas = list(financeiro_service.FORMAS_PAGAMENTO)
        forma_atual = selecionado.get("forma_pagamento")
        idx_forma = formas.index(forma_atual) if forma_atual in formas else 1  # padrão PIX

        c1, c2 = st.columns(2)
        forma_baixa = c1.selectbox(
            "Forma de Pagamento na Baixa",
            options=formas,
            index=idx_forma,
            key=f"fin_forma_baixa_{prefixo}_{selecionado['id']}",
        )
        data_baixa = c2.date_input(
            "Data do Pagamento / Recebimento",
            value=date.today(),
            format="DD/MM/YYYY",
            key=f"fin_data_baixa_{prefixo}_{selecionado['id']}",
        )

        b1, b2 = st.columns([1, 1])
        label_btn = "✅ Confirmar Recebimento" if eh_receber else "✅ Confirmar Pagamento"
        if b1.button(
            label_btn,
            type="primary",
            width="stretch",
            key=f"fin_btn_baixar_{prefixo}_{selecionado['id']}",
        ):
            try:
                financeiro_service.confirmar_pagamento(
                    lancamento_id=selecionado["id"],
                    data_pagamento=data_baixa,
                    forma_pagamento=forma_baixa,
                )
                flash("success", f"Lançamento #{selecionado['id']} liquidado com sucesso!")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))

        if selecionado["origem"] == "MANUAL":
            if b2.button(
                "🗑️ Cancelar Lançamento Manual",
                width="stretch",
                key=f"fin_btn_cancelar_{prefixo}_{selecionado['id']}",
            ):
                try:
                    financeiro_service.cancelar_lancamento_manual(selecionado["id"])
                    flash("success", f"Lançamento #{selecionado['id']} cancelado.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
        else:
            b2.caption(
                "Lançamentos vinculados a Compra, Venda ou OS devem ser cancelados no módulo de origem."
            )


def _render_novo_lancamento(user: AuthUser) -> None:
    st.subheader("Novo Lançamento Financeiro Manual")
    st.caption(
        "Use esta tela para despesas operacionais (aluguel, energia, salários, impostos) "
        "ou receitas avulsas não vinculadas a vendas/OS."
    )

    tipo = st.radio(
        "Tipo de Lançamento",
        options=["PAGAR", "RECEBER"],
        format_func=lambda t: "💸 Conta a Pagar (Despesa)" if t == "PAGAR" else "💰 Conta a Receber (Receita)",
        horizontal=True,
        key="fin_novo_tipo",
    )

    categorias = (
        financeiro_service.CATEGORIAS_PAGAR
        if tipo == "PAGAR"
        else financeiro_service.CATEGORIAS_RECEBER
    )

    seq_key = "fin_novo_lanc_seq"
    seq_val = st.session_state.get(seq_key, 0)

    with st.form(key=f"form_fin_manual_{tipo}_{seq_val}"):
        c1, c2 = st.columns([1.2, 1.8])
        categoria = c1.selectbox("Categoria", options=list(categorias))
        descricao = c2.text_input(
            "Descrição *",
            placeholder="Ex.: Conta de energia elétrica - mês 12",
        )

        c3, c4, c5 = st.columns(3)
        valor = c3.number_input("Valor (R$) *", min_value=0.0, step=10.0, format="%.2f")
        forma_pagamento = c4.selectbox(
            "Forma de Pagamento",
            options=list(financeiro_service.FORMAS_PAGAMENTO),
            index=1,
        )
        data_vencimento = c5.date_input(
            "Data de Vencimento *",
            value=date.today(),
            format="DD/MM/YYYY",
        )

        ja_pago = st.checkbox("Já liquidado (marcar como PAGO imediatamente)")

        submitted = st.form_submit_button("Salvar Lançamento", type="primary")
        if submitted:
            try:
                novo_id = financeiro_service.registrar_lancamento_manual(
                    tipo=tipo,  # type: ignore[arg-type]
                    categoria=categoria,
                    descricao=descricao,
                    valor=valor,
                    data_vencimento=data_vencimento,
                    forma_pagamento=forma_pagamento,
                    ja_pago=ja_pago,
                    usuario_email=user["email"],
                )
                st.session_state[seq_key] = seq_val + 1
                flash("success", f"Lançamento #{novo_id} registrado com sucesso!")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))


def render_financeiro(user: AuthUser) -> None:
    """Ponto de entrada da tela Financeiro."""
    st.title("📊 Financeiro")
    show_flash()

    dash = financeiro_service.obter_dashboard_financeiro()
    _render_kpis(dash)
    st.divider()

    secao = st.radio(
        "Seção Financeira",
        ["Resumo & Fluxo", "Contas a Receber", "Contas a Pagar", "Novo Lançamento"],
        horizontal=True,
        key="financeiro_secao_ativa",
        label_visibility="collapsed",
    )

    if secao == "Resumo & Fluxo":
        _render_resumo_fluxo(dash)
    elif secao == "Contas a Receber":
        _render_contas("RECEBER")
    elif secao == "Contas a Pagar":
        _render_contas("PAGAR")
    else:
        _render_novo_lancamento(user)