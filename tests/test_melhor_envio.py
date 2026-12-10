import pytest
import requests
from django.core.cache import cache

from apps.pedidos import frete

COTACAO = [
    {
        "id": 1,
        "name": "PAC",
        "price": "21.30",
        "custom_price": "21.30",
        "delivery_time": 6,
        "custom_delivery_time": 6,
        "company": {"id": 1, "name": "Correios"},
    },
    {
        "id": 2,
        "name": "SEDEX",
        "price": "38.90",
        "delivery_time": 2,
        "company": {"id": 1, "name": "Correios"},
    },
    {"id": 17, "name": "Mini Envios", "error": "Dimensões do objeto ultrapassam o limite."},
    {
        "id": 3,
        "name": ".Package",
        "price": "19.75",
        "delivery_time": 7,
        "company": {"id": 2, "name": "Jadlog"},
    },
]

PACOTE = {
    "id": "URSO-AZUL",
    "altura_cm": 10,
    "largura_cm": 15,
    "comprimento_cm": 20,
    "peso_g": 300,
    "valor_centavos": 12990,
    "quantidade": 2,
}


class Resposta:
    def __init__(self, dados, status=200):
        self._dados = dados
        self.status_code = status

    def json(self):
        return self._dados

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


@pytest.fixture
def melhor_envio(settings):
    settings.MELHOR_ENVIO = {**settings.MELHOR_ENVIO, "TOKEN": "token-de-teste"}
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def api(monkeypatch):
    chamadas = []

    def post(url, json=None, headers=None, timeout=None):
        chamadas.append({"url": url, "dados": json, "headers": headers})
        return Resposta(COTACAO)

    monkeypatch.setattr(requests, "post", post)
    return chamadas


@pytest.mark.django_db
class TestCotacao:
    def test_opcoes_reais_mais_barata_primeiro(self, melhor_envio, api):
        opcoes = frete.cotar("01310-100", 600, 25980, prazo_extra_dias=3, pacotes=[PACOTE])
        assert [(o.codigo, o.nome, o.preco_centavos) for o in opcoes] == [
            ("3", "Jadlog .Package", 1975),
            ("1", "PAC", 2130),
            ("2", "SEDEX", 3890),
        ]
        # carrier days + 3 of production + 1 to post
        assert opcoes[1].prazo_dias == 6 + 3 + 1
        (chamada,) = api
        assert chamada["url"].endswith("/api/v2/me/shipment/calculate")
        assert chamada["headers"]["Authorization"] == "Bearer token-de-teste"
        produto = chamada["dados"]["products"][0]
        assert produto["weight"] == 0.3 and produto["insurance_value"] == 129.9
        assert chamada["dados"]["to"] == {"postal_code": "01310100"}

    def test_cotacao_fica_em_cache(self, melhor_envio, api):
        frete.cotar("01310100", 600, 25980, pacotes=[PACOTE])
        frete.cotar("01310100", 600, 25980, pacotes=[PACOTE])
        assert len(api) == 1

    def test_frete_gratis_na_mais_barata(self, melhor_envio, api, settings):
        settings.LOJA = {**settings.LOJA, "FRETE_GRATIS_A_PARTIR_CENTAVOS": 20000}
        opcoes = frete.cotar("01310100", 600, 25980, pacotes=[PACOTE])
        assert [o.gratis for o in opcoes] == [True, False, False]
        assert opcoes[0].preco_centavos == 0

    def test_fora_do_ar_usa_a_tabela(self, melhor_envio, monkeypatch):
        def quebrar(*a, **k):
            raise requests.Timeout("lento")

        monkeypatch.setattr(requests, "post", quebrar)
        opcoes = frete.cotar("01310100", 600, 1000, pacotes=[PACOTE])
        assert [o.codigo for o in opcoes] == ["pac", "sedex"]

    def test_sem_token_nao_chama(self, api):
        opcoes = frete.cotar("01310100", 600, 1000, pacotes=[PACOTE])
        assert [o.codigo for o in opcoes] == ["pac", "sedex"] and api == []

    def test_sacola_cota_uma_vez_por_pagina(self, melhor_envio, api, client, pronta):
        client.post("/sacola/adicionar/", {"variacao": pronta.pk, "quantidade": 1})
        cache.clear()
        resposta = client.post("/sacola/frete/", {"cep": "01310100"}, follow=True)
        html = resposta.content.decode()
        assert "Jadlog .Package" in html and "SEDEX" in html
        assert len(api) == 1
        # choosing a Melhor Envio service by its id
        client.post("/sacola/frete/", {"frete": "2"})
        html = client.get("/sacola/").content.decode()
        assert 'value="2" checked' in html
