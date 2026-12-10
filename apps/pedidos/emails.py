"""Order emails to the customer and to the store.

Each email has three templates in templates/emails/pedidos/: ``<tipo>_assunto.txt``
(one line), ``<tipo>.txt`` and ``<tipo>.html``. They are sent after the transaction
commits, so an order that rolled back never sends anything, and a failure to send is
logged without undoing the order.
"""

import logging
from contextlib import contextmanager
from contextvars import ContextVar

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.template.loader import render_to_string

from . import pix
from .models import Pedido

logger = logging.getLogger(__name__)

# Emails the customer gets, by type: they follow the order's life.
PARA_CLIENTE = {"recebido", "pago", "enviado", "cancelado"}
# Emails the store gets.
PARA_LOJA = {"loja_novo_pedido", "loja_pago"}


_silenciado: ContextVar[bool] = ContextVar("emails_silenciados", default=False)


@contextmanager
def silenciados():
    """No order emails inside this block (demo data, imports)."""
    marca = _silenciado.set(True)
    try:
        yield
    finally:
        _silenciado.reset(marca)


def url_site(request=None) -> str:
    """Base address for links in the email, without the trailing slash."""
    if request is not None:
        return request.build_absolute_uri("/").rstrip("/")
    return settings.SITE_URL.rstrip("/")


def enviar(tipo: str, pedido: Pedido, request=None, **extra) -> None:
    """Schedule the email for when the current transaction commits."""
    if _silenciado.get():
        return
    site = url_site(request)
    transaction.on_commit(lambda: _enviar_agora(tipo, pedido.pk, site, extra))


def _enviar_agora(tipo: str, pedido_pk, site: str, extra: dict) -> None:
    try:
        pedido = Pedido.objects.select_related("cliente").get(pk=pedido_pk)
        if tipo in PARA_CLIENTE:
            destino = [pedido.cliente.email]
        elif tipo in PARA_LOJA:
            destino = [settings.LOJA["EMAIL_PEDIDOS"]]
        else:
            raise ValueError(f"Unknown order email: {tipo}")
        contexto = {
            "pedido": pedido,
            "itens": list(pedido.itens.all()),
            "site": site,
            "link_pedido": f"{site}{pedido.get_absolute_url()}",
            "loja": settings.LOJA,
            **extra,
        }
        if tipo == "recebido" and pedido.metodo_pagamento == Pedido.Metodo.PIX:
            contexto["pix"] = pix.cobranca(pedido)
        assunto = render_to_string(f"emails/pedidos/{tipo}_assunto.txt", contexto)
        mensagem = EmailMultiAlternatives(
            subject=settings.ACCOUNT_EMAIL_SUBJECT_PREFIX + " ".join(assunto.split()),
            body=render_to_string(f"emails/pedidos/{tipo}.txt", contexto),
            to=destino,
            reply_to=[settings.LOJA["EMAIL_ATENDIMENTO"]],
        )
        mensagem.attach_alternative(
            render_to_string(f"emails/pedidos/{tipo}.html", contexto), "text/html"
        )
        mensagem.send()
    except Exception:
        # The order is already saved: a mail server hiccup must not turn into an error
        # page or undo a payment confirmation.
        logger.exception("Could not send the '%s' email for order %s", tipo, pedido_pk)
