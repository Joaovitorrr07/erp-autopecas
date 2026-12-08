"""Utilitários compartilhados pelas telas (mensagens, formatação e tabelas)."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any, Literal

import pandas as pd
import streamlit as st
from pandas.io.formats.style import Styler

_FLASH_KEY = "_flash_messages"
FlashKind = Literal["success", "error", "warning", "info"]


def flash(kind: FlashKind, message: str) -> None:
    """Agenda uma mensagem para exibir após o próximo `st.rerun()`."""
    st.session_state.setdefault(_FLASH_KEY, []).append((kind, message))


def show_flash() -> None:
    """Exibe (e consome) as mensagens agendadas com `flash()`."""
    for kind, message in st.session_state.pop(_FLASH_KEY, []):
        getattr(st, kind)(message)


def brl(valor: float | int | None) -> str:
    """Formata um número como moeda brasileira (R$ 1.234,56)."""
    texto = f"{float(valor or 0):,.2f}"
    return "R$ " + texto.replace(",", "X").replace(".", ",").replace("X", ".")


def format_doc(doc: str | None) -> str:
    """Formata CPF (11 dígitos) ou CNPJ (14 dígitos); retorna vazio se nulo."""
    if doc is None or pd.isna(doc):
        return ""
    digitos = re.sub(r"\D", "", str(doc))
    if len(digitos) == 11:
        return f"{digitos[:3]}.{digitos[3:6]}.{digitos[6:9]}-{digitos[9:]}"
    if len(digitos) == 14:
        return f"{digitos[:2]}.{digitos[2:5]}.{digitos[5:8]}/{digitos[8:12]}-{digitos[12:]}"
    return str(doc).strip()

def to_dataframe(
    rows: list[dict[str, Any]],
    numeric_cols: Iterable[str] = (),
) -> pd.DataFrame:
    """Converte linhas do banco em DataFrame, convertendo `Decimal` para `float`."""
    df = pd.DataFrame(rows)
    for col in numeric_cols:
        if col in df.columns:
            df[col] = df[col].astype(float)
    return df


def show_table(
    df: pd.DataFrame | Styler,
    column_config: dict[str, Any] | None = None,
    **kwargs: Any,
) -> None:
    """Exibe uma tabela (DataFrame ou Styler) ocupando a largura disponível, sem índice."""
    base = df.data if isinstance(df, Styler) else df
    if base.empty:
        st.info("Nenhum registro encontrado.")
        return
    st.dataframe(
        df,
        width="stretch",
        hide_index=True,
        column_config=column_config,
        **kwargs,
    )
