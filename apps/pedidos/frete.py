"""Shipping quotes.

With MELHOR_ENVIO_TOKEN set, quotes come from Melhor Envio (apps/pedidos/melhor_envio.py).
Without it, or when Melhor Envio doesn't answer, shipping is estimated from a table by
the destination CEP's region, starting from Cotia/SP, so the customer can still buy.
Either way the pages get a list of ``OpcaoFrete``, cheapest first.
"""

import logging
from dataclasses import dataclass
from math import ceil

from django.conf import settings

from . import melhor_envio

logger = logging.getLogger(__name__)

EMBALAGEM_G = 120

# (region, PAC base, PAC per extra kg, PAC days, SEDEX base, SEDEX per extra kg, SEDEX days)
# Amounts in cents, lead times in business days. The CEP's first digit sets the region.
TABELA = {
    "0": ("São Paulo capital e região", 1890, 350, 4, 2690, 600, 1),
    "1": ("Interior de São Paulo", 2190, 400, 5, 3190, 700, 2),
    "2": ("Rio de Janeiro e Espírito Santo", 2590, 500, 6, 3990, 900, 2),
    "3": ("Minas Gerais", 2490, 500, 6, 3790, 900, 2),
    "4": ("Bahia e Sergipe", 3290, 700, 9, 5490, 1300, 4),
    "5": ("Pernambuco, Alagoas, Paraíba e Rio Grande do Norte", 3590, 800, 10, 5990, 1500, 4),
    "6": ("Ceará, Piauí, Maranhão e região Norte", 3890, 900, 12, 6590, 1700, 5),
    "7": ("Centro-Oeste, Tocantins, Rondônia e Acre", 3190, 700, 8, 5290, 1300, 3),
    "8": ("Paraná e Santa Catarina", 2590, 500, 6, 3990, 900, 2),
    "9": ("Rio Grande do Sul", 2790, 600, 7, 4290, 1000, 3),
}


@dataclass(frozen=True)
class OpcaoFrete:
    codigo: str
    nome: str
    preco_centavos: int
    prazo_dias: int
    gratis: bool = False

    @property
    def descricao_prazo(self) -> str:
        if self.prazo_dias == 1:
            return "1 dia útil"
        return f"{self.prazo_dias} dias úteis"


def limpar_cep(cep: str) -> str:
    return "".join(c for c in (cep or "") if c.isdigit())


def cep_valido(cep: str) -> bool:
    return len(limpar_cep(cep)) == 8


def regiao(cep: str) -> str:
    return TABELA[limpar_cep(cep)[0]][0]


def pacote_do_produto(produto, quantidade: int = 1) -> dict:
    """One product line in the format melhor_envio.cotar expects (product page quote)."""
    return {
        "id": produto.slug,
        "altura_cm": produto.altura_cm,
        "largura_cm": produto.largura_cm,
        "comprimento_cm": produto.comprimento_cm,
        "peso_g": produto.peso_g,
        "valor_centavos": produto.preco_atual_centavos,
        "quantidade": quantidade,
    }


def frete_gratis(opcoes: list[OpcaoFrete]) -> list[OpcaoFrete]:
    """The cheapest option becomes free (free-shipping threshold or coupon)."""
    if not opcoes:
        return opcoes
    barata = min(opcoes, key=lambda o: o.preco_centavos)
    return [
        OpcaoFrete(o.codigo, o.nome, 0, o.prazo_dias, gratis=True) if o is barata else o
        for o in opcoes
    ]


def _tabela(cep: str, peso_total_g: int, prazo_extra_dias: int) -> list[OpcaoFrete]:
    _, pac, pac_kg, pac_prazo, sedex, sedex_kg, sedex_prazo = TABELA[cep[0]]
    kg_extras = max(0, ceil((peso_total_g + EMBALAGEM_G) / 1000) - 1)
    return [
        OpcaoFrete("pac", "PAC", pac + kg_extras * pac_kg, pac_prazo + prazo_extra_dias),
        OpcaoFrete("sedex", "SEDEX", sedex + kg_extras * sedex_kg, sedex_prazo + prazo_extra_dias),
    ]


def cotar(
    cep: str,
    peso_total_g: int,
    subtotal_centavos: int,
    prazo_extra_dias: int = 0,
    pacotes: list[dict] | None = None,
) -> list[OpcaoFrete]:
    """Delivery options for the CEP, cheapest first. ``prazo_extra_dias`` adds the
    production time of made-to-order pieces; ``pacotes`` (see melhor_envio.cotar) lets
    Melhor Envio quote the real packages. Raises ValueError for an invalid CEP."""
    cep = limpar_cep(cep)
    if len(cep) != 8:
        raise ValueError("Digite um CEP com 8 números.")

    opcoes = None
    if pacotes and melhor_envio.configurado():
        try:
            dias_extras = prazo_extra_dias + settings.MELHOR_ENVIO["DIAS_PARA_POSTAR"]
            opcoes = [
                OpcaoFrete(
                    o["codigo"], o["nome"], o["preco_centavos"], o["prazo_dias"] + dias_extras
                )
                for o in melhor_envio.cotar(cep, pacotes)
            ]
        except melhor_envio.ErroMelhorEnvio as erro:
            logger.warning("Melhor Envio quote failed, using the table: %s", erro)
    if opcoes is None:
        opcoes = _tabela(cep, peso_total_g, prazo_extra_dias)

    limite_gratis = settings.LOJA["FRETE_GRATIS_A_PARTIR_CENTAVOS"]
    if limite_gratis and subtotal_centavos >= limite_gratis:
        opcoes = frete_gratis(opcoes)
    return opcoes
