"""Regras de negócio do financeiro (contas a pagar, a receber e fluxo de caixa)."""

from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from typing import Any, Literal

from psycopg2.extensions import connection as PGConnection

from config.database import get_connection
from repositories import financeiro_repo
from services.itens_helper import dinheiro

TipoLancamento = Literal["PAGAR", "RECEBER"]
OrigemLancamento = Literal["COMPRA", "VENDA", "ORDEM_SERVICO", "MANUAL"]
StatusLancamento = Literal["PENDENTE", "PAGO", "CANCELADO"]

TIPOS: tuple[str, ...] = ("PAGAR", "RECEBER")
ORIGENS: tuple[str, ...] = ("COMPRA", "VENDA", "ORDEM_SERVICO", "MANUAL")
STATUS: tuple[str, ...] = ("PENDENTE", "PAGO", "CANCELADO")

FORMAS_PAGAMENTO: tuple[str, ...] = (
    "Dinheiro",
    "PIX",
    "Cartão Débito",
    "Cartão Crédito",
    "Boleto/Prazo",
)
FORMAS_A_VISTA: tuple[str, ...] = ("Dinheiro", "PIX", "Cartão Débito")

CATEGORIAS_PAGAR: tuple[str, ...] = (
    "Compra de Mercadorias",
    "Aluguel e Condomínio",
    "Energia, Água e Internet",
    "Folha de Pagamento / Pró-labore",
    "Impostos e Taxas",
    "Manutenção e Ferramentas",
    "Outras Despesas",
)

CATEGORIAS_RECEBER: tuple[str, ...] = (
    "Venda de Peças",
    "Ordem de Serviço",
    "Aporte / Capital",
    "Reembolso / Estorno",
    "Outras Receitas",
)


def eh_a_vista(forma_pagamento: str | None) -> bool:
    """Indica se a forma de pagamento é liquidada no ato (lançamento já PAGO)."""
    return forma_pagamento in FORMAS_A_VISTA


def validar_pagamento(
    forma_pagamento: str | None,
    data_vencimento: date | None,
) -> tuple[str, date, StatusLancamento]:
    """Valida forma de pagamento/vencimento e retorna `(forma, vencimento, status)`.

    À vista: status 'PAGO' e vencimento = hoje (se não informado).
    A prazo: status 'PENDENTE' e vencimento obrigatório.
    """
    if forma_pagamento not in FORMAS_PAGAMENTO:
        raise ValueError("Selecione uma forma de pagamento válida.")
    if eh_a_vista(forma_pagamento):
        return forma_pagamento, data_vencimento or date.today(), "PAGO"
    if data_vencimento is None:
        raise ValueError("Informe a data de vencimento para pagamento a prazo.")
    return forma_pagamento, data_vencimento, "PENDENTE"


def registrar_lancamento_automatico(
    conn: PGConnection,
    tipo: TipoLancamento,
    categoria: str,
    descricao: str,
    valor: float | int | str,
    data_vencimento: date,
    forma_pagamento: str | None,
    origem: OrigemLancamento,
    origem_id: int | None,
    usuario_email: str,
    status: StatusLancamento = "PENDENTE",
    data_pagamento: datetime | None = None,
) -> int:
    """Insere um lançamento em `lancamentos_financeiros` na transação de `conn`.

    Não faz commit: quem chama controla a transação. Se `status='PAGO'` e
    `data_pagamento` não for informada, grava `CURRENT_TIMESTAMP`.
    Retorna o id do lançamento criado.
    """
    if tipo not in TIPOS:
        raise ValueError(f"Tipo de lançamento inválido: {tipo}. Use PAGAR ou RECEBER.")
    if origem not in ORIGENS:
        raise ValueError(f"Origem de lançamento inválida: {origem}.")
    if status not in STATUS:
        raise ValueError(f"Status de lançamento inválido: {status}.")

    categoria = (categoria or "").strip()
    descricao = (descricao or "").strip()
    if not categoria:
        raise ValueError("A categoria do lançamento é obrigatória.")
    if not descricao:
        raise ValueError("A descrição do lançamento é obrigatória.")
    if data_vencimento is None:
        raise ValueError("A data de vencimento do lançamento é obrigatória.")
    if not usuario_email:
        raise ValueError("Usuário responsável é obrigatório.")

    valor_dec = dinheiro(valor, "Valor do lançamento")
    if valor_dec <= 0:
        raise ValueError("O valor do lançamento financeiro deve ser maior que zero.")

    return financeiro_repo.inserir_lancamento(
        conn,
        tipo=tipo,
        categoria=categoria,
        descricao=descricao,
        valor=valor_dec,
        status=status,
        data_vencimento=data_vencimento,
        data_pagamento=data_pagamento if status == "PAGO" else None,
        forma_pagamento=forma_pagamento,
        origem=origem,
        origem_id=origem_id,
        usuario_email=usuario_email,
    )


def cancelar_lancamentos_da_origem(
    conn: PGConnection, origem: OrigemLancamento, origem_id: int
) -> int:
    """Cancela (status 'CANCELADO') os lançamentos de uma origem na transação de `conn`."""
    if origem not in ORIGENS:
        raise ValueError(f"Origem de lançamento inválida: {origem}.")
    return financeiro_repo.cancelar_por_origem(conn, origem, origem_id)


def registrar_lancamento_manual(
    tipo: TipoLancamento,
    categoria: str,
    descricao: str,
    valor: float | int | str,
    data_vencimento: date,
    forma_pagamento: str,
    ja_pago: bool,
    usuario_email: str,
) -> int:
    """Cria um lançamento financeiro manual (despesa ou receita avulsa)."""
    if forma_pagamento not in FORMAS_PAGAMENTO:
        raise ValueError("Selecione uma forma de pagamento válida.")

    status: StatusLancamento = "PAGO" if ja_pago else "PENDENTE"
    data_pgto = datetime.now() if ja_pago else None

    with get_connection() as conn:
        return registrar_lancamento_automatico(
            conn=conn,
            tipo=tipo,
            categoria=categoria,
            descricao=descricao,
            valor=valor,
            data_vencimento=data_vencimento,
            forma_pagamento=forma_pagamento,
            origem="MANUAL",
            origem_id=None,
            usuario_email=usuario_email,
            status=status,
            data_pagamento=data_pgto,
        )


def confirmar_pagamento(
    lancamento_id: int,
    data_pagamento: date,
    forma_pagamento: str,
) -> None:
    """Liquida (baixa) um lançamento financeiro pendente."""
    if forma_pagamento not in FORMAS_PAGAMENTO:
        raise ValueError("Selecione uma forma de pagamento válida.")
    if data_pagamento is None:
        raise ValueError("Informe a data do pagamento.")

    dt_pagamento = datetime.combine(data_pagamento, time(12, 0))

    with get_connection() as conn:
        lanc = financeiro_repo.bloquear_lancamento(conn, lancamento_id)
        if lanc is None:
            raise ValueError("Lançamento financeiro não encontrado.")
        if lanc["status"] != "PENDENTE":
            raise ValueError(
                f"Apenas lançamentos PENDENTES podem ser baixados (status atual: {lanc['status']})."
            )
        financeiro_repo.baixar_lancamento(conn, lancamento_id, dt_pagamento, forma_pagamento)


def cancelar_lancamento_manual(lancamento_id: int) -> None:
    """Cancela um lançamento manual pendente.

    Lançamentos automáticos devem ser cancelados na Compra, Venda ou OS de origem
    para manter a integridade com o estoque.
    """
    with get_connection() as conn:
        lanc = financeiro_repo.bloquear_lancamento(conn, lancamento_id)
        if lanc is None:
            raise ValueError("Lançamento financeiro não encontrado.")
        if lanc["origem"] != "MANUAL":
            raise ValueError(
                "Lançamentos gerados automaticamente devem ser cancelados no módulo de origem "
                "(Compras, Vendas ou Ordens de Serviço)."
            )
        if lanc["status"] != "PENDENTE":
            raise ValueError("Apenas lançamentos PENDENTES podem ser cancelados.")
        financeiro_repo.cancelar_lancamento(conn, lancamento_id)


def listar_lancamentos(
    tipo: str | None = None,
    status: str | None = None,
    somente_vencidos: bool = False,
    origem: str | None = None,
    busca: str | None = None,
) -> list[dict[str, Any]]:
    """Lista lançamentos financeiros aplicando filtros."""
    return financeiro_repo.listar_lancamentos(
        tipo=tipo,
        status=status,
        somente_vencidos=somente_vencidos,
        origem=origem,
        busca=busca,
    )


def obter_dashboard_financeiro() -> dict[str, Any]:
    """Retorna indicadores consolidados e agrupamento por categoria."""
    resumo = financeiro_repo.obter_resumo_financeiro()
    recebido = Decimal(resumo["recebido_pago"])
    a_receber = Decimal(resumo["a_receber_pendente"])
    receber_vencido = Decimal(resumo["a_receber_vencido"])
    pago = Decimal(resumo["pago_total"])
    a_pagar = Decimal(resumo["a_pagar_pendente"])
    pagar_vencido = Decimal(resumo["a_pagar_vencido"])

    saldo_realizado = recebido - pago
    saldo_projetado = saldo_realizado + a_receber - a_pagar

    return {
        "recebido_pago": recebido,
        "a_receber_pendente": a_receber,
        "a_receber_vencido": receber_vencido,
        "pago_total": pago,
        "a_pagar_pendente": a_pagar,
        "a_pagar_vencido": pagar_vencido,
        "saldo_realizado": saldo_realizado,
        "saldo_projetado": saldo_projetado,
        "categorias": financeiro_repo.resumo_por_categoria(),
    }