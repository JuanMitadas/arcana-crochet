"""Card payments through Asaas.

The customer types the card on Asaas's own payment page (``invoiceUrl``): card numbers
never reach the store. The flow:

1. The order is created awaiting payment (servicos.criar_pedido).
2. ``cobrar_cartao`` creates the charge on Asaas (one charge, or an installment plan)
   with the order code as ``externalReference`` and sends the customer to its page.
3. Asaas calls the webhook (views.webhook_asaas) when the card is approved, and the
   order is marked as paid.

API docs: https://docs.asaas.com (base URL and ``access_token`` header under
"Authentication"; events under "Payment events").
"""

import logging
from datetime import timedelta

import requests
from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)

TEMPO_LIMITE = 15  # seconds


class ErroAsaas(Exception):
    """Asaas refused the request or couldn't be reached. The message is for the customer."""


def configurado() -> bool:
    return bool(settings.ASAAS["API_KEY"])


def _chamar(metodo: str, caminho: str, dados: dict | None = None) -> dict:
    url = settings.ASAAS["BASE_URL"].rstrip("/") + caminho
    try:
        resposta = requests.request(
            metodo,
            url,
            json=dados,
            headers={
                "access_token": settings.ASAAS["API_KEY"],
                "User-Agent": "Arcana Crochet",
                "Content-Type": "application/json",
            },
            timeout=TEMPO_LIMITE,
        )
    except requests.RequestException as erro:
        logger.warning("Asaas unreachable (%s %s): %s", metodo, caminho, erro)
        raise ErroAsaas(
            "Não conseguimos falar com o sistema de pagamento. Tente de novo."
        ) from erro
    if resposta.status_code >= 400:
        try:
            erros = resposta.json().get("errors") or []
        except ValueError:
            erros = []
        detalhe = "; ".join(e.get("description", "") for e in erros) or resposta.text[:300]
        logger.warning(
            "Asaas refused %s %s (%s): %s", metodo, caminho, resposta.status_code, detalhe
        )
        raise ErroAsaas(detalhe or "O sistema de pagamento recusou a cobrança.")
    return resposta.json() if resposta.content else {}


def _cliente(usuario) -> str:
    """The customer's id on Asaas, created on their first card purchase."""
    if usuario.asaas_cliente_id:
        return usuario.asaas_cliente_id
    criado = _chamar(
        "POST",
        "/customers",
        {
            "name": usuario.nome_completo or usuario.email,
            "email": usuario.email,
            "cpfCnpj": usuario.cpf,
            "externalReference": str(usuario.pk),
            # The store sends its own emails (apps/pedidos/emails.py).
            "notificationDisabled": True,
        },
    )
    usuario.asaas_cliente_id = criado["id"]
    usuario.save(update_fields=["asaas_cliente_id"])
    return criado["id"]


def cobrar_cartao(pedido, url_retorno: str = "") -> str:
    """Create the card charge for the order (once) and return Asaas's payment page."""
    if pedido.url_pagamento:
        return pedido.url_pagamento
    if not pedido.cliente.cpf:
        raise ErroAsaas("Informe seu CPF para pagar com cartão.")
    dados = {
        "customer": _cliente(pedido.cliente),
        "billingType": "CREDIT_CARD",
        "dueDate": (timezone.localdate() + timedelta(days=1)).isoformat(),
        "description": f"Pedido {pedido.codigo} na Arcana Crochet",
        "externalReference": pedido.codigo,
    }
    valor = pedido.total_centavos / 100
    if pedido.parcelas > 1:
        dados.update(installmentCount=pedido.parcelas, totalValue=valor)
    else:
        dados["value"] = valor
    if url_retorno and settings.ASAAS["VOLTAR_PARA_LOJA"]:
        dados["callback"] = {"successUrl": url_retorno, "autoRedirect": True}

    cobranca = _chamar("POST", "/payments", dados)
    pedido.asaas_cobranca_id = cobranca["id"]
    pedido.asaas_parcelamento_id = cobranca.get("installment") or None
    pedido.url_pagamento = cobranca["invoiceUrl"]
    pedido.save(
        update_fields=[
            "asaas_cobranca_id",
            "asaas_parcelamento_id",
            "url_pagamento",
            "atualizado_em",
        ]
    )
    return pedido.url_pagamento


def _recurso(pedido) -> str:
    if pedido.asaas_parcelamento_id:
        return f"/installments/{pedido.asaas_parcelamento_id}"
    return f"/payments/{pedido.asaas_cobranca_id}"


def desfazer(pedido, estava_pago: bool) -> bool:
    """After a cancellation: delete the open charge, or refund the card if it was paid.

    Returns False when Asaas couldn't do it, so the team can finish it in the Asaas
    dashboard. Orders without a charge on Asaas need nothing.
    """
    if not pedido.asaas_cobranca_id or not configurado():
        return True
    try:
        if estava_pago:
            _chamar("POST", f"{_recurso(pedido)}/refund", {})
        else:
            _chamar("DELETE", _recurso(pedido))
    except ErroAsaas:
        logger.error(
            "Could not %s the Asaas charge of cancelled order %s",
            "refund" if estava_pago else "delete",
            pedido.codigo,
        )
        return False
    return True
