from . import asaas
from .carrinho import CHAVE


def sacola(request):
    """Number of items in the bag for the header icon (without querying the database)."""
    sessao = getattr(request, "session", None)
    dados = (sessao.get(CHAVE) if sessao is not None else None) or {}
    return {"sacola_quantidade": sum((dados.get("itens") or {}).values())}


def pagamentos(request):
    """Whether card payment is on (Asaas configured), for the pages that mention it."""
    return {"cartao_ativo": asaas.configurado()}
