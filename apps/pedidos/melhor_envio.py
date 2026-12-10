"""Shipping quotes from Melhor Envio.

Used by frete.cotar when MELHOR_ENVIO_TOKEN is set. Each piece in the bag goes with its
package size and weight (Produto.peso_g, altura_cm, largura_cm, comprimento_cm) and
Melhor Envio decides how to pack them. Quotes are cached for an hour, because the bag,
the checkout and the product page ask for the same quote several times.

Request format taken from Melhor Envio's own SDK (github.com/melhorenvio/shipment-sdk-php):
POST {base}/api/v2/me/shipment/calculate with a Bearer token; weight in kg, sizes in cm.
"""

import hashlib
import json
import logging
from decimal import Decimal

import requests
from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

TEMPO_LIMITE = 5  # seconds: the customer is waiting for the page
CACHE_SEGUNDOS = 60 * 60


class ErroMelhorEnvio(Exception):
    pass


def configurado() -> bool:
    return bool(settings.MELHOR_ENVIO["TOKEN"])


def _nome(servico: dict) -> str:
    empresa = (servico.get("company") or {}).get("name", "")
    nome = servico.get("name", "")
    return nome if empresa in ("", "Correios") else f"{empresa} {nome}"


def cotar(cep_destino: str, pacotes: list[dict]) -> list[dict]:
    """Available services for the CEP, cheapest first.

    ``pacotes``: one dict per bag line with ``id``, ``altura_cm``, ``largura_cm``,
    ``comprimento_cm``, ``peso_g``, ``valor_centavos`` (unit price, for insurance) and
    ``quantidade``. Returns dicts with ``codigo``, ``nome``, ``preco_centavos`` and
    ``prazo_dias``. Raises ErroMelhorEnvio when the quote can't be made.
    """
    dados = {
        "from": {"postal_code": settings.LOJA["CEP_ORIGEM"]},
        "to": {"postal_code": cep_destino},
        "products": [
            {
                "id": str(p["id"]),
                "height": p["altura_cm"],
                "width": p["largura_cm"],
                "length": p["comprimento_cm"],
                "weight": p["peso_g"] / 1000,
                "insurance_value": p["valor_centavos"] / 100,
                "quantity": p["quantidade"],
            }
            for p in pacotes
        ],
        "options": {"receipt": False, "own_hand": False},
        "services": settings.MELHOR_ENVIO["SERVICOS"],
    }
    chave = "melhor-envio:" + hashlib.sha256(json.dumps(dados, sort_keys=True).encode()).hexdigest()
    guardada = cache.get(chave)
    if guardada is not None:
        return guardada

    url = settings.MELHOR_ENVIO["BASE_URL"].rstrip("/") + "/api/v2/me/shipment/calculate"
    try:
        resposta = requests.post(
            url,
            json=dados,
            headers={
                "Authorization": f"Bearer {settings.MELHOR_ENVIO['TOKEN']}",
                "Accept": "application/json",
                "User-Agent": settings.MELHOR_ENVIO["USER_AGENT"],
            },
            timeout=TEMPO_LIMITE,
        )
        resposta.raise_for_status()
        servicos = resposta.json()
    except (requests.RequestException, ValueError) as erro:
        raise ErroMelhorEnvio(str(erro)) from erro
    if isinstance(servicos, dict):  # an error message instead of the list
        raise ErroMelhorEnvio(str(servicos)[:300])

    opcoes = []
    for servico in servicos:
        if servico.get("error") or not servico.get("price"):
            continue  # service not available for this route or package
        preco = servico.get("custom_price") or servico["price"]
        prazo = servico.get("custom_delivery_time") or servico.get("delivery_time") or 0
        opcoes.append(
            {
                "codigo": str(servico["id"]),
                "nome": _nome(servico),
                "preco_centavos": int(Decimal(str(preco)) * 100),
                "prazo_dias": int(prazo),
            }
        )
    if not opcoes:
        raise ErroMelhorEnvio(f"No service available for CEP {cep_destino}")
    opcoes.sort(key=lambda o: o["preco_centavos"])
    cache.set(chave, opcoes, CACHE_SEGUNDOS)
    return opcoes
