"""Autenticação via Google OAuth usando a API nativa do Streamlit (`st.login`)."""

from __future__ import annotations

from typing import Any, TypedDict

import streamlit as st

from config.database import execute_query

APP_TITLE = "AutoGestor ERP - Gestão de AutoPeças"
_SESSION_KEY_REGISTERED = "usuario_registrado_email"

_REQUIRED_AUTH_KEYS: tuple[str, ...] = ("redirect_uri", "cookie_secret")
_REQUIRED_GOOGLE_KEYS: tuple[str, ...] = (
    "client_id",
    "client_secret",
    "server_metadata_url",
)


class AuthUser(TypedDict):
    """Dados do usuário autenticado."""

    email: str
    name: str


def _user_obj() -> Any:
    """Retorna `st.user` (ou `st.experimental_user` em versões 1.42–1.44)."""
    return getattr(st, "user", None) or getattr(st, "experimental_user")


def _missing_auth_config() -> list[str]:
    """Lista as chaves de autenticação ausentes em `st.secrets` (vazia = OK)."""
    try:
        auth = st.secrets.get("auth")
    except Exception:  # noqa: BLE001 - arquivo secrets.toml inexistente/inválido
        return ["arquivo .streamlit/secrets.toml"]

    if not auth:
        return ["[auth]"]

    missing = [f"auth.{k}" for k in _REQUIRED_AUTH_KEYS if not auth.get(k)]
    google = auth.get("google") or {}
    missing += [f"auth.google.{k}" for k in _REQUIRED_GOOGLE_KEYS if not google.get(k)]
    return missing


def _render_config_error(missing: list[str]) -> None:
    """Exibe instruções de configuração quando os secrets não estão prontos."""
    st.title(f"🔧 {APP_TITLE}")
    st.error("⚠️ A autenticação ainda não foi configurada.")
    st.markdown(
        "**Itens ausentes:** " + ", ".join(f"`{m}`" for m in missing) + "\n\n"
        "**Como configurar:**\n"
        "1. Copie `.streamlit/secrets.toml.example` para `.streamlit/secrets.toml`.\n"
        "2. Preencha `[database].url` com a connection string do Supabase.\n"
        "3. Crie credenciais OAuth 2.0 (tipo *Aplicativo Web*) no "
        "[Google Cloud Console](https://console.cloud.google.com/apis/credentials) "
        "e adicione `http://localhost:8501/oauth2callback` como URI de redirecionamento autorizado.\n"
        "4. Preencha `client_id`, `client_secret` e gere um `cookie_secret` aleatório, por exemplo:\n"
        "   `python -c \"import secrets; print(secrets.token_hex(32))\"`\n"
        "5. Reinicie o Streamlit (`streamlit run app.py`)."
    )
    st.info("O arquivo `.streamlit/secrets.toml` está no `.gitignore` e nunca deve ser versionado.")


def _render_login_screen() -> None:
    """Renderiza a tela de login com o botão do Google."""
    _, center, _ = st.columns([1, 2, 1])
    with center:
        st.title(f"🔧 {APP_TITLE}")
        st.markdown(
            "Sistema integrado para lojas e oficinas de autopeças: "
            "cadastros, estoque, compras, vendas, ordens de serviço e financeiro."
        )
        st.divider()
        if st.button("Entrar com Google", type="primary", use_container_width=True):
            st.login("google")


def _register_user(email: str, name: str) -> None:
    """Insere ou atualiza o usuário na tabela `usuarios` (uma vez por sessão)."""
    if st.session_state.get(_SESSION_KEY_REGISTERED) == email:
        return
    try:
        execute_query(
            """
            INSERT INTO usuarios (email, nome, ultimo_acesso)
            VALUES (%s, %s, CURRENT_TIMESTAMP)
            ON CONFLICT (email) DO UPDATE
               SET nome = EXCLUDED.nome,
                   ultimo_acesso = CURRENT_TIMESTAMP
            """,
            (email, name),
        )
        st.session_state[_SESSION_KEY_REGISTERED] = email
    except Exception as exc:  # noqa: BLE001 - não bloqueia o acesso se o banco falhar
        st.sidebar.warning(f"Não foi possível registrar o acesso no banco: {exc}")


def require_auth() -> AuthUser:
    """Exige login com Google; interrompe a execução se o usuário não estiver autenticado."""
    missing = _missing_auth_config()
    if missing:
        _render_config_error(missing)
        st.stop()

    user = _user_obj()
    if not user.is_logged_in:
        _render_login_screen()
        st.stop()

    email = str(user.get("email") or "")
    name = str(user.get("name") or email.split("@")[0])
    if not email:
        st.error("Não foi possível obter o e-mail da conta Google.")
        if st.button("Sair"):
            st.logout()
        st.stop()

    _register_user(email, name)
    return {"email": email, "name": name}
