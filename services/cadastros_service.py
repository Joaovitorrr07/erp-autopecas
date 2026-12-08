"""Regras de negócio e validações dos cadastros (fornecedores, clientes e produtos)."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any, TypeVar

from psycopg2 import errors as pg_errors

from config.database import get_connection
from repositories import cadastros_repo as repo
from services.estoque_service import registrar_movimentacao

T = TypeVar("T")

_UNIQUE_MESSAGES: dict[str, str] = {
    "produtos_sku_key": "Já existe um produto cadastrado com este SKU.",
    "fornecedores_cnpj_key": "Já existe um fornecedor cadastrado com este CNPJ.",
    "clientes_cpf_cnpj_key": "Já existe um cliente cadastrado com este CPF/CNPJ.",
}
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ---------------------------------------------------------------------
# Helpers de normalização / validação
# ---------------------------------------------------------------------
def _texto(valor: str | None) -> str | None:
    """Remove espaços extras; retorna `None` para strings vazias."""
    valor = (valor or "").strip()
    return valor or None


def _nome_obrigatorio(nome: str | None, rotulo: str = "Nome") -> str:
    """Valida campo de nome obrigatório."""
    nome = _texto(nome)
    if not nome:
        raise ValueError(f"{rotulo} é obrigatório.")
    return nome


def _somente_digitos(valor: str | None) -> str | None:
    """Mantém apenas dígitos (CPF/CNPJ/telefone); `None` se vazio."""
    digitos = re.sub(r"\D", "", valor or "")
    return digitos or None


def _validar_cnpj(cnpj: str | None) -> str | None:
    """Normaliza o CNPJ (14 dígitos) ou retorna `None`."""
    cnpj = _somente_digitos(cnpj)
    if cnpj and len(cnpj) != 14:
        raise ValueError("CNPJ deve conter 14 dígitos.")
    return cnpj


def _validar_cpf_cnpj(doc: str | None) -> str | None:
    """Normaliza CPF (11 dígitos) ou CNPJ (14 dígitos) ou retorna `None`."""
    doc = _somente_digitos(doc)
    if doc and len(doc) not in (11, 14):
        raise ValueError("CPF deve conter 11 dígitos ou CNPJ 14 dígitos.")
    return doc


def _validar_email(email: str | None) -> str | None:
    """Valida formato básico do e-mail (opcional)."""
    email = _texto(email)
    if email and not _EMAIL_RE.match(email):
        raise ValueError("E-mail em formato inválido.")
    return email.lower() if email else None


def _nao_negativo(valor: float | int | None, rotulo: str) -> Any:
    """Garante que o valor numérico seja >= 0."""
    if valor is None or valor < 0:
        raise ValueError(f"{rotulo} não pode ser negativo.")
    return valor


def _executar(func: Callable[[], T]) -> T:
    """Executa a operação traduzindo erros do PostgreSQL para mensagens amigáveis."""
    try:
        return func()
    except pg_errors.UniqueViolation as exc:
        constraint = getattr(exc.diag, "constraint_name", "") or ""
        raise ValueError(_UNIQUE_MESSAGES.get(constraint, "Registro duplicado.")) from exc
    except pg_errors.CheckViolation as exc:
        raise ValueError("Valor inválido: viola uma regra do banco de dados.") from exc


# ---------------------------------------------------------------------
# FORNECEDORES
# ---------------------------------------------------------------------
def listar_fornecedores(incluir_inativos: bool = False, busca: str | None = None) -> list[dict[str, Any]]:
    """Lista fornecedores."""
    return repo.listar_fornecedores(not incluir_inativos, busca)


def salvar_fornecedor(
    nome: str,
    cnpj: str | None,
    telefone: str | None,
    email: str | None,
    fornecedor_id: int | None = None,
) -> int:
    """Cria (sem id) ou atualiza (com id) um fornecedor. Retorna o id."""
    dados = (
        _nome_obrigatorio(nome),
        _validar_cnpj(cnpj),
        _texto(telefone),
        _validar_email(email),
    )
    if fornecedor_id is None:
        return _executar(lambda: repo.inserir_fornecedor(*dados))
    _executar(lambda: repo.atualizar_fornecedor(fornecedor_id, *dados))
    return fornecedor_id


def alterar_status_fornecedor(fornecedor_id: int, ativo: bool) -> None:
    """Ativa ou inativa um fornecedor."""
    repo.definir_ativo_fornecedor(fornecedor_id, ativo)


# ---------------------------------------------------------------------
# CLIENTES
# ---------------------------------------------------------------------
def listar_clientes(incluir_inativos: bool = False, busca: str | None = None) -> list[dict[str, Any]]:
    """Lista clientes."""
    return repo.listar_clientes(not incluir_inativos, busca)


def salvar_cliente(
    nome: str,
    cpf_cnpj: str | None,
    telefone: str | None,
    email: str | None,
    cliente_id: int | None = None,
) -> int:
    """Cria (sem id) ou atualiza (com id) um cliente. Retorna o id."""
    dados = (
        _nome_obrigatorio(nome),
        _validar_cpf_cnpj(cpf_cnpj),
        _texto(telefone),
        _validar_email(email),
    )
    if cliente_id is None:
        return _executar(lambda: repo.inserir_cliente(*dados))
    _executar(lambda: repo.atualizar_cliente(cliente_id, *dados))
    return cliente_id


def alterar_status_cliente(cliente_id: int, ativo: bool) -> None:
    """Ativa ou inativa um cliente."""
    repo.definir_ativo_cliente(cliente_id, ativo)


# ---------------------------------------------------------------------
# PRODUTOS
# ---------------------------------------------------------------------
def listar_produtos(
    incluir_inativos: bool = False,
    categoria: str | None = None,
    busca: str | None = None,
) -> list[dict[str, Any]]:
    """Lista produtos."""
    return repo.listar_produtos(not incluir_inativos, categoria, busca)


def listar_categorias() -> list[str]:
    """Lista categorias de produtos já utilizadas."""
    return repo.listar_categorias()


def _validar_produto(
    sku: str,
    nome: str,
    categoria: str,
    preco_custo: float,
    preco_venda: float,
    estoque_minimo: int,
) -> tuple[str, str, str]:
    """Valida campos comuns de produto; retorna (sku, nome, categoria) normalizados."""
    sku_norm = (_texto(sku) or "").upper()
    if not sku_norm:
        raise ValueError("SKU é obrigatório.")
    nome_norm = _nome_obrigatorio(nome)
    categoria_norm = _nome_obrigatorio(categoria, "Categoria")
    _nao_negativo(preco_custo, "Preço de custo")
    _nao_negativo(preco_venda, "Preço de venda")
    _nao_negativo(estoque_minimo, "Estoque mínimo")
    return sku_norm, nome_norm, categoria_norm


def criar_produto(
    sku: str,
    nome: str,
    categoria: str,
    marca: str | None,
    preco_custo: float,
    preco_venda: float,
    estoque_atual: int,
    estoque_minimo: int,
    localizacao: str | None,
    user_email: str,
) -> int:
    """Cria um produto; se houver saldo inicial, registra a ENTRADA no kardex na mesma transação."""
    sku_n, nome_n, cat_n = _validar_produto(
        sku, nome, categoria, preco_custo, preco_venda, estoque_minimo
    )
    _nao_negativo(estoque_atual, "Estoque inicial")

    def _operacao() -> int:
        with get_connection() as conn:
            produto_id = repo.inserir_produto(
                sku_n, nome_n, cat_n, _texto(marca), preco_custo, preco_venda,
                0, estoque_minimo, _texto(localizacao), conn=conn,
            )
            if estoque_atual > 0:
                # saldo_anterior = 0 e saldo_posterior = estoque_atual
                registrar_movimentacao(
                    conn,
                    produto_id=produto_id,
                    tipo="ENTRADA",
                    quantidade=int(estoque_atual),
                    origem="AJUSTE_MANUAL",
                    origem_id=None,
                    observacao="Saldo inicial no cadastro",
                    usuario_email=user_email,
                )
            return produto_id

    return _executar(_operacao)


def atualizar_produto(
    produto_id: int,
    sku: str,
    nome: str,
    categoria: str,
    marca: str | None,
    preco_custo: float,
    preco_venda: float,
    estoque_minimo: int,
    localizacao: str | None,
) -> None:
    """Atualiza dados cadastrais do produto (saldo só muda pelo módulo de Estoque)."""
    sku_n, nome_n, cat_n = _validar_produto(
        sku, nome, categoria, preco_custo, preco_venda, estoque_minimo
    )
    _executar(
        lambda: repo.atualizar_produto(
            produto_id, sku_n, nome_n, cat_n, _texto(marca),
            preco_custo, preco_venda, estoque_minimo, _texto(localizacao),
        )
    )


def alterar_status_produto(produto_id: int, ativo: bool) -> None:
    """Ativa ou inativa um produto."""
    repo.definir_ativo_produto(produto_id, ativo)
