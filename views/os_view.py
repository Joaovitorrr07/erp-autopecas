"""Tela de Ordens de Serviço (Operacional): abertura, conclusão e cancelamento de OS."""

from __future__ import annotations

import streamlit as st

from config.auth import AuthUser
from services import cadastros_service, os_service as svc
from services.financeiro_service import eh_a_vista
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

_SECOES = ["Nova Ordem de Serviço", "Gerenciar Ordens de Serviço"]
_PREFIXO = "os"
_SEQ = "nova_os"
_ACOES = ["Apenas abrir a OS (status ABERTA)", "Abrir e concluir agora"]


def _situacao_financeira(forma: str, vencimento) -> str:  # noqa: ANN001
    return "recebida (**PAGO**)" if eh_a_vista(forma) \
        else f"a receber (**PENDENTE**, vence em {data_br(vencimento)})"


# =====================================================================
# NOVA OS
# =====================================================================
def _render_nova_os(user: AuthUser) -> None:
    clientes = {c["id"]: c for c in cadastros_service.listar_clientes()}
    produtos = {p["id"]: p for p in cadastros_service.listar_produtos()}
    if not clientes:
        st.info("Cadastre ao menos um cliente ativo no módulo **Cadastros** para abrir ordens de serviço.")
        return

    s = seq(_SEQ)
    st.subheader("1. Cliente e veículo")
    cliente_id = st.selectbox(
        "Cliente *",
        options=list(clientes),
        index=None,
        placeholder="Selecione o cliente...",
        format_func=lambda i: clientes[i]["nome"]
        + (f" ({format_doc(clientes[i]['cpf_cnpj'])})" if clientes[i]["cpf_cnpj"] else ""),
        key=f"os_cliente_{s}",
    )
    c1, c2 = st.columns([1, 2])
    placa = c1.text_input("Placa *", max_chars=15, placeholder="ABC1D23", key=f"os_placa_{s}")
    modelo = c2.text_input("Modelo do veículo *", max_chars=100,
                           placeholder="Ex.: VW Gol 1.6 2015", key=f"os_modelo_{s}")

    st.subheader("2. Serviço")
    descricao = st.text_area("Descrição do serviço *",
                             placeholder="Ex.: troca de pastilhas de freio dianteiras e revisão...",
                             key=f"os_descricao_{s}")
    mao_obra = st.number_input("Valor da mão de obra (R$) *", min_value=0.0, step=10.0,
                               format="%.2f", key=f"os_mao_obra_{s}")

    st.subheader("3. Peças utilizadas (opcional)")
    itens = render_carrinho(
        _PREFIXO,
        produtos,
        campo_valor="preco_unitario",
        rotulo_valor="Preço unit. (R$)",
        valor_sugerido=lambda p: float(p["preco_venda"]),
        modo_estoque="avisar",
    )

    st.subheader("4. Resumo")
    valor_pecas = total_itens(itens, "preco_unitario")
    c1, c2, c3 = st.columns(3)
    c1.metric("Mão de obra", brl(mao_obra), border=True)
    c2.metric("Peças", brl(valor_pecas), border=True)
    c3.metric("Total da OS", brl(float(mao_obra) + valor_pecas), border=True)

    acao = st.radio("Ao salvar", _ACOES, horizontal=True, key=f"os_acao_{s}")
    concluir = acao == _ACOES[1]
    forma, vencimento = None, None
    if concluir:
        st.caption("Ao concluir: baixa das peças no estoque e geração da conta a receber.")
        forma, vencimento = render_pagamento(f"os_pag_{s}")
    else:
        st.caption("A OS ficará **ABERTA**; o estoque só será baixado na conclusão.")

    rotulo_botao = "✅ Abrir e concluir OS" if concluir else "💾 Abrir OS"
    if st.button(rotulo_botao, type="primary"):
        if cliente_id is None:
            st.error("Selecione o cliente.")
            return
        if concluir and forma is None:
            st.error("Selecione a forma de pagamento para concluir a OS.")
            return
        try:
            os_id = svc.abrir_os(
                cliente_id, placa, modelo, descricao, mao_obra, itens, user["email"],
                concluir=concluir, forma_pagamento=forma, data_vencimento=vencimento,
            )
            if concluir:
                flash("success", f"OS **#{os_id}** aberta e **concluída**: peças baixadas do estoque "
                                 f"e conta {_situacao_financeira(forma, vencimento)}.")  # type: ignore[arg-type]
            else:
                flash("success", f"OS **#{os_id}** aberta com sucesso.")
            limpar_itens(_PREFIXO)
            avancar_seq(_SEQ)
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))
        except Exception as exc:  # noqa: BLE001
            st.error(f"Erro inesperado ao salvar a OS: {exc}")


# =====================================================================
# GERENCIAR OS
# =====================================================================
def _render_gerenciar(user: AuthUser) -> None:
    c1, _ = st.columns([1, 3])
    status = c1.selectbox("Status", ["Todos", *svc.STATUS], key="os_ger_status")
    ordens = svc.listar_os(None if status == "Todos" else status)

    df = to_dataframe(ordens, ("valor_mao_obra", "valor_pecas", "valor_total"))
    if not df.empty:
        df["status"] = df["status"].map(rotulo_status)
        df["status_financeiro"] = df["status_financeiro"].map(rotulo_status)
        df = df[["id", "data_abertura", "cliente", "veiculo_placa", "veiculo_modelo",
                 "valor_mao_obra", "valor_pecas", "valor_total", "status",
                 "status_financeiro", "data_conclusao"]]
    show_table(
        df,
        column_config={
            "id": st.column_config.NumberColumn("Nº", format="%d"),
            "data_abertura": st.column_config.DatetimeColumn("Abertura", format=DATETIME_FMT),
            "cliente": "Cliente",
            "veiculo_placa": "Placa",
            "veiculo_modelo": "Modelo",
            "valor_mao_obra": st.column_config.NumberColumn("Mão de obra", format="R$ %.2f"),
            "valor_pecas": st.column_config.NumberColumn("Peças", format="R$ %.2f"),
            "valor_total": st.column_config.NumberColumn("Total", format="R$ %.2f"),
            "status": "Status",
            "status_financeiro": "Financeiro",
            "data_conclusao": st.column_config.DatetimeColumn("Conclusão", format=DATETIME_FMT),
        },
    )
    if not ordens:
        return

    mapa = {o["id"]: o for o in ordens}
    os_id = st.selectbox(
        "Detalhar OS",
        options=list(mapa),
        index=None,
        placeholder="Selecione uma OS para ver os detalhes...",
        format_func=lambda i: f"#{i} · {mapa[i]['cliente']} · {mapa[i]['veiculo_placa']} · "
        f"{data_br(mapa[i]['data_abertura'])} · {mapa[i]['status']} · {brl(mapa[i]['valor_total'])}",
        key="os_ger_sel",
    )
    if os_id is None:
        return

    o = mapa[os_id]
    with st.container(border=True):
        st.markdown(f"#### OS #{os_id} — {o['cliente']} · {o['veiculo_placa']} ({o['veiculo_modelo']})")
        st.caption(
            f"Status: **{rotulo_status(o['status'])}** · Abertura: **{data_br(o['data_abertura'], True)}** · "
            f"Conclusão: **{data_br(o['data_conclusao'], True)}** · "
            f"Financeiro: **{rotulo_status(o['status_financeiro'])}** · Usuário: {o['usuario_email']}"
        )
        st.markdown(f"**Serviço:** {o['descricao_servico']}")
        a, b, c = st.columns(3)
        a.metric("Mão de obra", brl(o["valor_mao_obra"]), border=True)
        b.metric("Peças", brl(o["valor_pecas"]), border=True)
        c.metric("Total", brl(o["valor_total"]), border=True)
        st.markdown("**Peças utilizadas**")
        mostrar_itens_gravados(svc.listar_itens(os_id), "preco_unitario", "Preço unit.")

        if o["status"] != "ABERTA":
            return
        st.divider()
        st.markdown("**Concluir ou cancelar**")
        forma, vencimento = render_pagamento(f"os_ger_pag_{os_id}")
        a, b, _ = st.columns([1.5, 1.5, 3])
        concluir = a.button("✅ Concluir OS", type="primary", width="stretch",
                            key=f"os_concluir_{os_id}")
        cancelar = b.button("❌ Cancelar OS", width="stretch", key=f"os_cancelar_{os_id}")
        try:
            if concluir:
                if forma is None:
                    st.error("Selecione a forma de pagamento para concluir a OS.")
                    return
                svc.concluir_os(os_id, forma, vencimento, user["email"])
                flash("success", f"OS **#{os_id}** concluída: peças baixadas do estoque e conta "
                                 f"{_situacao_financeira(forma, vencimento)}.")
                st.rerun()
            if cancelar:
                svc.cancelar_os(os_id)
                flash("success", f"OS **#{os_id}** cancelada.")
                st.rerun()
        except ValueError as exc:
            st.error(str(exc))
        except Exception as exc:  # noqa: BLE001
            st.error(f"Erro inesperado ao atualizar a OS: {exc}")


# =====================================================================
# ENTRADA DA TELA
# =====================================================================
def render_os(user: AuthUser) -> None:
    """Renderiza o módulo de Ordens de Serviço."""
    st.title("🔧 Ordens de Serviço")
    show_flash()

    secao = st.radio(
        "Seção",
        _SECOES,
        horizontal=True,
        key="os_secao_ativa",
        label_visibility="collapsed",
    )
    try:
        if secao == "Gerenciar Ordens de Serviço":
            _render_gerenciar(user)
        else:
            _render_nova_os(user)
    except Exception as exc:  # noqa: BLE001 - falha de conexão, etc.
        st.error(f"Não foi possível carregar as ordens de serviço: {exc}")
