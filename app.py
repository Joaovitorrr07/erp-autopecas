"""AutoGestor ERP - ponto de entrada da aplicação Streamlit."""

from __future__ import annotations

import streamlit as st

st.set_page_config(page_title="AutoGestor ERP", page_icon="🔧", layout="wide")

from config.auth import AuthUser, require_auth  # noqa: E402
from config.database import test_connection  # noqa: E402
from views.cadastros_view import render_cadastros  # noqa: E402
from views.compras_view import render_compras  # noqa: E402
from views.estoque_view import render_estoque  # noqa: E402
from views.os_view import render_os  # noqa: E402
from views.vendas_view import render_vendas  # noqa: E402

MENU_OPTIONS: list[str] = [
    "Início",
    "Cadastros",
    "Estoque",
    "Compras",
    "Vendas",
    "Ordens de Serviço",
    "Financeiro",
]

MODULES: list[tuple[str, str, str]] = [
    ("📇", "Cadastros", "Clientes, fornecedores e produtos."),
    ("📦", "Estoque", "Saldo, estoque mínimo e movimentações (kardex)."),
    ("🛒", "Compras", "Pedidos a fornecedores e recebimento de mercadorias."),
    ("💰", "Vendas", "Vendas de balcão com baixa automática de estoque."),
    ("🔧", "Ordens de Serviço", "Serviços da oficina com peças e mão de obra."),
    ("📊", "Financeiro", "Contas a pagar e a receber."),
]


def render_sidebar(user: AuthUser) -> str:
    """Exibe dados do usuário, botão de sair e menu; retorna a opção escolhida."""
    with st.sidebar:
        st.markdown("## 🔧 AutoGestor ERP")
        st.markdown(f"**{user['name']}**  \n{user['email']}")
        if st.button("Sair", width="stretch"):
            st.logout()
        st.divider()
        return st.radio("Navegação", MENU_OPTIONS, label_visibility="collapsed")


def render_home() -> None:
    """Tela inicial: status do banco e resumo dos módulos."""
    st.title("🏠 Início")

    ok, message = test_connection()
    if ok:
        st.success("✅ Conectado ao PostgreSQL")
        st.caption(message)
    else:
        st.error("❌ Falha na conexão com o PostgreSQL")
        st.caption(message)

    st.subheader("Módulos do sistema")
    cols = st.columns(3)
    for idx, (icon, title, description) in enumerate(MODULES):
        with cols[idx % 3]:
            with st.container(border=True):
                st.markdown(f"### {icon} {title}")
                st.write(description)


def render_placeholder(module: str) -> None:
    """Placeholder para módulos ainda não implementados."""
    st.title(module)
    st.info(f"🚧 O módulo **{module}** será implementado na próxima etapa.")


def main() -> None:
    """Fluxo principal: autenticação, menu e roteamento de telas."""
    user = require_auth()
    choice = render_sidebar(user)

    if choice == "Início":
        render_home()
    elif choice == "Cadastros":
        render_cadastros(user)
    elif choice == "Estoque":
        render_estoque(user)
    elif choice == "Compras":
        render_compras(user)
    elif choice == "Vendas":
        render_vendas(user)
    elif choice == "Ordens de Serviço":
        render_os(user)
    else:
        render_placeholder(choice)


main()