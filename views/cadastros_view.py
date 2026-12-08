"""Tela de Cadastros: produtos/peças, clientes e fornecedores."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import streamlit as st

from config.auth import AuthUser
from services import cadastros_service as svc
from views.ui_helpers import flash, format_doc, show_flash, show_table, to_dataframe

_MONEY_COLS = ("preco_custo", "preco_venda")
_SECOES = ["Produtos / Peças", "Clientes", "Fornecedores"]
_PLACEHOLDER_EDIT = "Selecione um registro para editar..."


def _status_text(ativo: bool) -> str:
    """Texto de status para tabelas."""
    return "Ativo" if ativo else "Inativo"


# ---------------------------------------------------------------------
# Helpers de estado da tela (sem regra de negócio)
# ---------------------------------------------------------------------
def _seq(nome: str) -> int:
    """Contador usado na `key` do formulário de novo cadastro (troca = campos limpos)."""
    return int(st.session_state.get(f"seq_{nome}", 0))


def _avancar_seq(nome: str) -> None:
    """Incrementa o contador do formulário, forçando campos vazios no próximo rerun."""
    st.session_state[f"seq_{nome}"] = _seq(nome) + 1


def _txt(valor: Any) -> str | None:
    """Normaliza texto para comparação: `strip()` e `None` para vazio."""
    valor = str(valor or "").strip()
    return valor or None


def _digitos(valor: Any) -> str | None:
    """Mantém só dígitos (CPF/CNPJ) para comparação."""
    return re.sub(r"\D", "", str(valor or "")) or None


def _email(valor: Any) -> str | None:
    """Normaliza e-mail para comparação (minúsculo)."""
    valor = _txt(valor)
    return valor.lower() if valor else None


def _dinheiro(valor: Any) -> float:
    """Normaliza valores monetários (Decimal/float) para comparação."""
    return round(float(valor or 0), 2)


def _toggle_status_button(
    registro: dict[str, Any],
    alterar: Callable[[int, bool], None],
    key: str,
    rotulo: str,
) -> None:
    """Botão para ativar/inativar um registro com feedback."""
    ativo = bool(registro["ativo"])
    label = f"🚫 Inativar {rotulo}" if ativo else f"✅ Reativar {rotulo}"
    if st.button(label, key=key, type="secondary"):
        try:
            alterar(int(registro["id"]), not ativo)
            flash("success", f"{rotulo.capitalize()} {'inativado' if ativo else 'reativado'} com sucesso.")
            st.rerun()
        except Exception as exc:  # noqa: BLE001
            st.error(f"Erro ao alterar status: {exc}")


# =====================================================================
# PRODUTOS
# =====================================================================
def _render_produtos(user: AuthUser) -> None:
    """Aba de produtos/peças."""
    categorias = svc.listar_categorias()

    c1, c2, c3 = st.columns([3, 2, 1], vertical_alignment="bottom")
    busca = c1.text_input("Buscar por SKU, nome ou marca", key="prod_busca")
    categoria = c2.selectbox("Categoria", ["Todas", *categorias], key="prod_cat")
    incluir_inativos = c3.checkbox("Mostrar inativos", key="prod_inativos")

    produtos = svc.listar_produtos(
        incluir_inativos=incluir_inativos,
        categoria=None if categoria == "Todas" else categoria,
        busca=busca,
    )
    df = to_dataframe(produtos, _MONEY_COLS)
    if not df.empty:
        df["status"] = df["ativo"].map(_status_text)
        df = df[["sku", "nome", "categoria", "marca", "preco_custo", "preco_venda",
                 "estoque_atual", "estoque_minimo", "localizacao", "status"]]
    show_table(
        df,
        column_config={
            "sku": "SKU",
            "nome": "Nome",
            "categoria": "Categoria",
            "marca": "Marca",
            "preco_custo": st.column_config.NumberColumn("Custo", format="R$ %.2f"),
            "preco_venda": st.column_config.NumberColumn("Venda", format="R$ %.2f"),
            "estoque_atual": "Estoque",
            "estoque_minimo": "Mínimo",
            "localizacao": "Localização",
            "status": "Status",
        },
    )

    # ---- Novo cadastro ----
    seq = _seq("novo_produto")
    with st.expander("➕ Novo Produto / Peça",
                     expanded=st.session_state.get("prod_novo_aberto", False)):
        with st.form(key=f"form_novo_produto_{seq}"):
            a, b, c = st.columns(3)
            sku = a.text_input("SKU *", key=f"prod_novo_sku_{seq}")
            nome = b.text_input("Nome *", key=f"prod_novo_nome_{seq}")
            cat = c.text_input("Categoria *", placeholder="Ex.: Freios, Suspensão, Filtros",
                               key=f"prod_novo_cat_{seq}")
            a, b, c = st.columns(3)
            marca = a.text_input("Marca", key=f"prod_novo_marca_{seq}")
            preco_custo = b.number_input("Preço de custo (R$)", min_value=0.0, step=0.01, format="%.2f",
                                         key=f"prod_novo_custo_{seq}")
            preco_venda = c.number_input("Preço de venda (R$)", min_value=0.0, step=0.01, format="%.2f",
                                         key=f"prod_novo_venda_{seq}")
            a, b, c = st.columns(3)
            estoque_ini = a.number_input("Estoque inicial", min_value=0, step=1,
                                         key=f"prod_novo_est_ini_{seq}")
            estoque_min = b.number_input("Estoque mínimo", min_value=0, value=5, step=1,
                                         key=f"prod_novo_est_min_{seq}")
            local = c.text_input("Localização (prateleira)", key=f"prod_novo_local_{seq}")
            if st.form_submit_button("Salvar produto", type="primary"):
                st.session_state["prod_novo_aberto"] = True
                try:
                    svc.criar_produto(
                        sku, nome, cat, marca, preco_custo, preco_venda,
                        int(estoque_ini), int(estoque_min), local, user["email"],
                    )
                    flash("success", f"Produto **{sku.strip().upper()}** cadastrado com sucesso.")
                    _avancar_seq("novo_produto")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
                except Exception as exc:  # noqa: BLE001
                    st.error(f"Erro inesperado ao salvar: {exc}")

    # ---- Editar / Ativar-Inativar ----
    with st.expander("✏️ Editar / Ativar-Inativar Produto",
                     expanded=st.session_state.get("prod_edit_sel") is not None):
        todos = {p["id"]: p for p in svc.listar_produtos(incluir_inativos=True)}
        if not todos:
            st.info("Nenhum produto cadastrado.")
            return
        prod_id = st.selectbox(
            "Selecione o produto",
            options=list(todos),
            index=None,
            placeholder=_PLACEHOLDER_EDIT,
            format_func=lambda i: f"{todos[i]['sku']} - {todos[i]['nome']}"
            + ("" if todos[i]["ativo"] else " (inativo)"),
            key="prod_edit_sel",
        )
        if prod_id is None:
            return
        p = todos[prod_id]
        st.caption(
            f"Status: **{_status_text(p['ativo'])}** · Estoque atual: **{p['estoque_atual']}** "
            "(alterável apenas pelo módulo Estoque)"
        )
        with st.form(f"form_edit_produto_{prod_id}"):
            a, b, c = st.columns(3)
            sku = a.text_input("SKU *", value=p["sku"])
            nome = b.text_input("Nome *", value=p["nome"])
            cat = c.text_input("Categoria *", value=p["categoria"])
            a, b, c = st.columns(3)
            marca = a.text_input("Marca", value=p["marca"] or "")
            preco_custo = b.number_input("Preço de custo (R$)", min_value=0.0, step=0.01,
                                         format="%.2f", value=float(p["preco_custo"]))
            preco_venda = c.number_input("Preço de venda (R$)", min_value=0.0, step=0.01,
                                         format="%.2f", value=float(p["preco_venda"]))
            a, b = st.columns(2)
            estoque_min = a.number_input("Estoque mínimo", min_value=0, step=1,
                                         value=int(p["estoque_minimo"]))
            local = b.text_input("Localização (prateleira)", value=p["localizacao"] or "")
            if st.form_submit_button("Salvar alterações", type="primary"):
                novos = (
                    (_txt(sku) or "").upper(), _txt(nome), _txt(cat), _txt(marca),
                    _dinheiro(preco_custo), _dinheiro(preco_venda), int(estoque_min), _txt(local),
                )
                atuais = (
                    (_txt(p["sku"]) or "").upper(), _txt(p["nome"]), _txt(p["categoria"]),
                    _txt(p["marca"]), _dinheiro(p["preco_custo"]), _dinheiro(p["preco_venda"]),
                    int(p["estoque_minimo"]), _txt(p["localizacao"]),
                )
                if novos == atuais:
                    st.info("Nenhuma alteração foi detectada.")
                else:
                    try:
                        svc.atualizar_produto(prod_id, sku, nome, cat, marca, preco_custo,
                                              preco_venda, int(estoque_min), local)
                        flash("success", "Produto atualizado com sucesso.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))
                    except Exception as exc:  # noqa: BLE001
                        st.error(f"Erro inesperado ao salvar: {exc}")
        _toggle_status_button(p, svc.alterar_status_produto, f"prod_toggle_{prod_id}", "produto")


# =====================================================================
# CLIENTES / FORNECEDORES (estrutura idêntica)
# =====================================================================
@dataclass(frozen=True)
class _PessoaConfig:
    """Parâmetros que diferenciam as abas de clientes e fornecedores."""

    prefixo: str
    rotulo: str
    doc_campo: str
    doc_rotulo: str
    listar: Callable[..., list[dict[str, Any]]]
    salvar: Callable[..., int]
    alterar_status: Callable[[int, bool], None]


def _render_pessoa(cfg: _PessoaConfig) -> None:
    """Aba genérica de cadastro de pessoas (clientes ou fornecedores)."""
    p = cfg.prefixo
    c1, c2 = st.columns([4, 1], vertical_alignment="bottom")
    busca = c1.text_input(f"Buscar por nome ou {cfg.doc_rotulo}", key=f"{p}_busca")
    incluir_inativos = c2.checkbox("Mostrar inativos", key=f"{p}_inativos")

    rows = cfg.listar(incluir_inativos=incluir_inativos, busca=busca)
    df = to_dataframe(rows)
    if not df.empty:
        df[cfg.doc_campo] = df[cfg.doc_campo].map(format_doc)
        df["status"] = df["ativo"].map(_status_text)
        df = df[["nome", cfg.doc_campo, "telefone", "email", "status"]]
    show_table(
        df,
        column_config={
            "nome": "Nome",
            cfg.doc_campo: cfg.doc_rotulo,
            "telefone": "Telefone",
            "email": "E-mail",
            "status": "Status",
        },
    )

    # ---- Novo cadastro ----
    seq_nome = f"novo_{cfg.rotulo}"
    seq = _seq(seq_nome)
    with st.expander(f"➕ Novo {cfg.rotulo.capitalize()}",
                     expanded=st.session_state.get(f"{p}_novo_aberto", False)):
        with st.form(key=f"form_novo_{cfg.rotulo}_{seq}"):
            a, b = st.columns(2)
            nome = a.text_input("Nome *", key=f"{p}_novo_nome_{seq}")
            doc = b.text_input(cfg.doc_rotulo, placeholder="Somente números ou com máscara",
                               key=f"{p}_novo_doc_{seq}")
            a, b = st.columns(2)
            telefone = a.text_input("Telefone", key=f"{p}_novo_tel_{seq}")
            email = b.text_input("E-mail", key=f"{p}_novo_email_{seq}")
            if st.form_submit_button(f"Salvar {cfg.rotulo}", type="primary"):
                st.session_state[f"{p}_novo_aberto"] = True
                try:
                    cfg.salvar(nome, doc, telefone, email)
                    flash("success", f"{cfg.rotulo.capitalize()} **{nome.strip()}** cadastrado com sucesso.")
                    _avancar_seq(seq_nome)
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
                except Exception as exc:  # noqa: BLE001
                    st.error(f"Erro inesperado ao salvar: {exc}")

    # ---- Editar / Ativar-Inativar ----
    with st.expander(f"✏️ Editar / Ativar-Inativar {cfg.rotulo.capitalize()}",
                     expanded=st.session_state.get(f"{p}_edit_sel") is not None):
        todos = {r["id"]: r for r in cfg.listar(incluir_inativos=True)}
        if not todos:
            st.info(f"Nenhum {cfg.rotulo} cadastrado.")
            return
        reg_id = st.selectbox(
            f"Selecione o {cfg.rotulo}",
            options=list(todos),
            index=None,
            placeholder=_PLACEHOLDER_EDIT,
            format_func=lambda i: todos[i]["nome"]
            + (f" ({format_doc(todos[i][cfg.doc_campo])})" if todos[i][cfg.doc_campo] else "")
            + ("" if todos[i]["ativo"] else " - inativo"),
            key=f"{p}_edit_sel",
        )
        if reg_id is None:
            return
        r = todos[reg_id]
        st.caption(f"Status: **{_status_text(r['ativo'])}**")
        with st.form(f"form_edit_{p}_{reg_id}"):
            a, b = st.columns(2)
            nome = a.text_input("Nome *", value=r["nome"])
            doc = b.text_input(cfg.doc_rotulo, value=format_doc(r[cfg.doc_campo]))
            a, b = st.columns(2)
            telefone = a.text_input("Telefone", value=r["telefone"] or "")
            email = b.text_input("E-mail", value=r["email"] or "")
            if st.form_submit_button("Salvar alterações", type="primary"):
                novos = (_txt(nome), _digitos(doc), _txt(telefone), _email(email))
                atuais = (_txt(r["nome"]), _digitos(r[cfg.doc_campo]),
                          _txt(r["telefone"]), _email(r["email"]))
                if novos == atuais:
                    st.info("Nenhuma alteração foi detectada.")
                else:
                    try:
                        cfg.salvar(nome, doc, telefone, email, reg_id)
                        flash("success", f"{cfg.rotulo.capitalize()} atualizado com sucesso.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))
                    except Exception as exc:  # noqa: BLE001
                        st.error(f"Erro inesperado ao salvar: {exc}")
        _toggle_status_button(r, cfg.alterar_status, f"{p}_toggle_{reg_id}", cfg.rotulo)


_CLIENTES = _PessoaConfig(
    prefixo="cli",
    rotulo="cliente",
    doc_campo="cpf_cnpj",
    doc_rotulo="CPF/CNPJ",
    listar=svc.listar_clientes,
    salvar=lambda nome, doc, tel, email, rid=None: svc.salvar_cliente(nome, doc, tel, email, rid),
    alterar_status=svc.alterar_status_cliente,
)

_FORNECEDORES = _PessoaConfig(
    prefixo="forn",
    rotulo="fornecedor",
    doc_campo="cnpj",
    doc_rotulo="CNPJ",
    listar=svc.listar_fornecedores,
    salvar=lambda nome, doc, tel, email, rid=None: svc.salvar_fornecedor(nome, doc, tel, email, rid),
    alterar_status=svc.alterar_status_fornecedor,
)


# =====================================================================
# ENTRADA DA TELA
# =====================================================================
def render_cadastros(user: AuthUser) -> None:
    """Renderiza o módulo de Cadastros."""
    st.title("📇 Cadastros")
    show_flash()

    # Navegação persistente (st.tabs volta para a 1ª aba quando a árvore muda no rerun).
    secao = st.radio(
        "Seção",
        _SECOES,
        horizontal=True,
        key="cadastros_secao_ativa",
        label_visibility="collapsed",
    )
    try:
        if secao == "Clientes":
            _render_pessoa(_CLIENTES)
        elif secao == "Fornecedores":
            _render_pessoa(_FORNECEDORES)
        else:
            _render_produtos(user)
    except Exception as exc:  # noqa: BLE001 - falha de conexão, etc.
        st.error(f"Não foi possível carregar os cadastros: {exc}")
