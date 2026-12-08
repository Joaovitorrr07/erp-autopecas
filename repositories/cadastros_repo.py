"""Acesso a dados de cadastros: fornecedores, clientes e produtos.

Todas as consultas são parametrizadas (`%s`). As funções de escrita aceitam
uma conexão opcional (`conn`) para participar de uma transação externa.
"""

from __future__ import annotations

from typing import Any

from psycopg2.extensions import connection as PGConnection
from psycopg2.extras import RealDictCursor

from config.database import execute_query, fetch_all

Row = dict[str, Any]


def _write(
    query: str,
    params: tuple[Any, ...],
    conn: PGConnection | None = None,
    fetch_one: bool = False,
) -> Row | int:
    """Executa uma escrita na conexão informada ou em uma nova transação."""
    if conn is None:
        return execute_query(query, params, fetch_one=fetch_one)
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(query, params)
        if fetch_one:
            row = cur.fetchone()
            return dict(row) if row else {}
        return cur.rowcount


def _fetch_one(query: str, params: tuple[Any, ...]) -> Row | None:
    """Retorna a primeira linha de um SELECT ou `None`."""
    rows = fetch_all(query, params)
    return rows[0] if rows else None


# ---------------------------------------------------------------------
# FORNECEDORES
# ---------------------------------------------------------------------
def listar_fornecedores(somente_ativos: bool = True, busca: str | None = None) -> list[Row]:
    """Lista fornecedores com filtro de ativos e busca por nome/CNPJ."""
    termo = f"%{busca.strip()}%" if busca and busca.strip() else None
    return fetch_all(
        """
        SELECT id, nome, cnpj, telefone, email, ativo, created_at
          FROM fornecedores
         WHERE (%s = FALSE OR ativo = TRUE)
           AND (%s::text IS NULL OR nome ILIKE %s OR cnpj ILIKE %s)
         ORDER BY nome
        """,
        (somente_ativos, termo, termo, termo),
    )


def buscar_fornecedor(fornecedor_id: int) -> Row | None:
    """Busca um fornecedor pelo id."""
    return _fetch_one("SELECT * FROM fornecedores WHERE id = %s", (fornecedor_id,))


def inserir_fornecedor(
    nome: str,
    cnpj: str | None,
    telefone: str | None,
    email: str | None,
    conn: PGConnection | None = None,
) -> int:
    """Insere um fornecedor e retorna o id gerado."""
    row = _write(
        """
        INSERT INTO fornecedores (nome, cnpj, telefone, email)
        VALUES (%s, %s, %s, %s)
        RETURNING id
        """,
        (nome, cnpj, telefone, email),
        conn,
        fetch_one=True,
    )
    return int(row["id"])  # type: ignore[index]


def atualizar_fornecedor(
    fornecedor_id: int,
    nome: str,
    cnpj: str | None,
    telefone: str | None,
    email: str | None,
    conn: PGConnection | None = None,
) -> int:
    """Atualiza os dados de um fornecedor; retorna linhas afetadas."""
    return _write(  # type: ignore[return-value]
        """
        UPDATE fornecedores
           SET nome = %s, cnpj = %s, telefone = %s, email = %s
         WHERE id = %s
        """,
        (nome, cnpj, telefone, email, fornecedor_id),
        conn,
    )


def definir_ativo_fornecedor(fornecedor_id: int, ativo: bool) -> int:
    """Ativa/inativa um fornecedor (soft delete)."""
    return _write(  # type: ignore[return-value]
        "UPDATE fornecedores SET ativo = %s WHERE id = %s", (ativo, fornecedor_id)
    )


# ---------------------------------------------------------------------
# CLIENTES
# ---------------------------------------------------------------------
def listar_clientes(somente_ativos: bool = True, busca: str | None = None) -> list[Row]:
    """Lista clientes com filtro de ativos e busca por nome/CPF-CNPJ."""
    termo = f"%{busca.strip()}%" if busca and busca.strip() else None
    return fetch_all(
        """
        SELECT id, nome, cpf_cnpj, telefone, email, ativo, created_at
          FROM clientes
         WHERE (%s = FALSE OR ativo = TRUE)
           AND (%s::text IS NULL OR nome ILIKE %s OR cpf_cnpj ILIKE %s)
         ORDER BY nome
        """,
        (somente_ativos, termo, termo, termo),
    )


def buscar_cliente(cliente_id: int) -> Row | None:
    """Busca um cliente pelo id."""
    return _fetch_one("SELECT * FROM clientes WHERE id = %s", (cliente_id,))


def inserir_cliente(
    nome: str,
    cpf_cnpj: str | None,
    telefone: str | None,
    email: str | None,
    conn: PGConnection | None = None,
) -> int:
    """Insere um cliente e retorna o id gerado."""
    row = _write(
        """
        INSERT INTO clientes (nome, cpf_cnpj, telefone, email)
        VALUES (%s, %s, %s, %s)
        RETURNING id
        """,
        (nome, cpf_cnpj, telefone, email),
        conn,
        fetch_one=True,
    )
    return int(row["id"])  # type: ignore[index]


def atualizar_cliente(
    cliente_id: int,
    nome: str,
    cpf_cnpj: str | None,
    telefone: str | None,
    email: str | None,
    conn: PGConnection | None = None,
) -> int:
    """Atualiza os dados de um cliente; retorna linhas afetadas."""
    return _write(  # type: ignore[return-value]
        """
        UPDATE clientes
           SET nome = %s, cpf_cnpj = %s, telefone = %s, email = %s
         WHERE id = %s
        """,
        (nome, cpf_cnpj, telefone, email, cliente_id),
        conn,
    )


def definir_ativo_cliente(cliente_id: int, ativo: bool) -> int:
    """Ativa/inativa um cliente (soft delete)."""
    return _write(  # type: ignore[return-value]
        "UPDATE clientes SET ativo = %s WHERE id = %s", (ativo, cliente_id)
    )


# ---------------------------------------------------------------------
# PRODUTOS
# ---------------------------------------------------------------------
def listar_produtos(
    somente_ativos: bool = True,
    categoria: str | None = None,
    busca: str | None = None,
) -> list[Row]:
    """Lista produtos com filtros de ativos, categoria e busca por SKU/nome/marca."""
    termo = f"%{busca.strip()}%" if busca and busca.strip() else None
    return fetch_all(
        """
        SELECT id, sku, nome, categoria, marca, preco_custo, preco_venda,
               estoque_atual, estoque_minimo, localizacao, ativo, created_at
          FROM produtos
         WHERE (%s = FALSE OR ativo = TRUE)
           AND (%s::text IS NULL OR categoria = %s)
           AND (%s::text IS NULL OR sku ILIKE %s OR nome ILIKE %s OR marca ILIKE %s)
         ORDER BY nome
        """,
        (somente_ativos, categoria, categoria, termo, termo, termo, termo),
    )


def listar_categorias() -> list[str]:
    """Lista as categorias distintas já cadastradas."""
    rows = fetch_all("SELECT DISTINCT categoria FROM produtos ORDER BY categoria")
    return [r["categoria"] for r in rows]


def buscar_produto(produto_id: int) -> Row | None:
    """Busca um produto pelo id."""
    return _fetch_one("SELECT * FROM produtos WHERE id = %s", (produto_id,))


def inserir_produto(
    sku: str,
    nome: str,
    categoria: str,
    marca: str | None,
    preco_custo: float,
    preco_venda: float,
    estoque_atual: int,
    estoque_minimo: int,
    localizacao: str | None,
    conn: PGConnection | None = None,
) -> int:
    """Insere um produto e retorna o id gerado."""
    row = _write(
        """
        INSERT INTO produtos (sku, nome, categoria, marca, preco_custo, preco_venda,
                              estoque_atual, estoque_minimo, localizacao)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
        """,
        (sku, nome, categoria, marca, preco_custo, preco_venda,
         estoque_atual, estoque_minimo, localizacao),
        conn,
        fetch_one=True,
    )
    return int(row["id"])  # type: ignore[index]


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
    conn: PGConnection | None = None,
) -> int:
    """Atualiza dados cadastrais do produto (o saldo só muda via movimentações)."""
    return _write(  # type: ignore[return-value]
        """
        UPDATE produtos
           SET sku = %s, nome = %s, categoria = %s, marca = %s,
               preco_custo = %s, preco_venda = %s, estoque_minimo = %s, localizacao = %s
         WHERE id = %s
        """,
        (sku, nome, categoria, marca, preco_custo, preco_venda,
         estoque_minimo, localizacao, produto_id),
        conn,
    )


def definir_ativo_produto(produto_id: int, ativo: bool) -> int:
    """Ativa/inativa um produto (soft delete)."""
    return _write(  # type: ignore[return-value]
        "UPDATE produtos SET ativo = %s WHERE id = %s", (ativo, produto_id)
    )
