import json

import pytest
import requests

from apps.pedidos import asaas, servicos
from apps.pedidos.models import Pedido

TOKEN = "token-do-webhook-de-teste-0123456789"


class Resposta:
    def __init__(self, status, dados):
        self.status_code = status
        self._dados = dados
        self.content = json.dumps(dados).encode()
        self.text = self.content.decode()

    def json(self):
        return self._dados


@pytest.fixture
def chamadas(monkeypatch):
    """Fake Asaas: records each call and answers like the real API."""
    feitas = []

    def responder(metodo, url, json=None, headers=None, timeout=None):
        feitas.append({"metodo": metodo, "url": url, "dados": json, "headers": headers})
        if url.endswith("/customers"):
            return Resposta(200, {"id": "cus_000001"})
        if url.endswith("/payments") and metodo == "POST":
            parcelado = "installmentCount" in json
            return Resposta(
                200,
                {
                    "id": "pay_000001",
                    "invoiceUrl": "https://sandbox.asaas.com/i/abc",
                    **({"installment": "inst-1"} if parcelado else {}),
                },
            )
        return Resposta(200, {"deleted": True})

    monkeypatch.setattr(requests, "request", responder)
    return feitas


@pytest.fixture
def pedido_cartao(cliente, endereco, carrinho, pronta):
    cliente.cpf = "52998224725"
    cliente.save()
    carrinho.adicionar(pronta, 1)
    carrinho.cep = endereco.cep
    carrinho.salvar()
    return servicos.criar_pedido(cliente, carrinho, endereco, "cartao", parcelas=2)


@pytest.mark.django_db
class TestCobranca:
    def test_parcelado_cria_cliente_e_parcelamento(self, pedido_cartao, chamadas, cartao_ativo):
        url = asaas.cobrar_cartao(pedido_cartao, url_retorno="https://loja.test/pedido")
        assert url == "https://sandbox.asaas.com/i/abc"
        cliente, cobranca = chamadas
        assert cliente["url"].endswith("/v3/customers")
        assert cliente["dados"]["cpfCnpj"] == "52998224725"
        assert cliente["dados"]["notificationDisabled"] is True
        assert cliente["headers"]["access_token"] == "chave-de-teste"
        dados = cobranca["dados"]
        assert dados["billingType"] == "CREDIT_CARD"
        assert dados["externalReference"] == pedido_cartao.codigo
        assert dados["installmentCount"] == 2
        assert dados["totalValue"] == pedido_cartao.total_centavos / 100
        assert "value" not in dados and "callback" not in dados
        pedido_cartao.refresh_from_db()
        assert pedido_cartao.asaas_cobranca_id == "pay_000001"
        assert pedido_cartao.asaas_parcelamento_id == "inst-1"
        assert pedido_cartao.cliente.asaas_cliente_id == "cus_000001"

    def test_nao_cria_duas_vezes(self, pedido_cartao, chamadas, cartao_ativo):
        asaas.cobrar_cartao(pedido_cartao)
        asaas.cobrar_cartao(pedido_cartao)
        assert len(chamadas) == 2  # customer + charge, once

    def test_retorno_para_a_loja_quando_ligado(
        self, pedido_cartao, chamadas, cartao_ativo, settings
    ):
        settings.ASAAS = {**settings.ASAAS, "VOLTAR_PARA_LOJA": True}
        asaas.cobrar_cartao(pedido_cartao, url_retorno="https://loja.test/pedido")
        assert chamadas[-1]["dados"]["callback"] == {
            "successUrl": "https://loja.test/pedido",
            "autoRedirect": True,
        }

    def test_erro_do_asaas_vira_mensagem(self, pedido_cartao, monkeypatch, cartao_ativo):
        monkeypatch.setattr(
            requests,
            "request",
            lambda *a, **k: Resposta(400, {"errors": [{"description": "CPF inválido."}]}),
        )
        with pytest.raises(asaas.ErroAsaas, match="CPF inválido"):
            asaas.cobrar_cartao(pedido_cartao)

    def test_tela_de_pagar_mostra_o_erro(self, client, pedido_cartao, monkeypatch, cartao_ativo):
        def fora_do_ar(*a, **k):
            raise requests.ConnectionError("down")

        monkeypatch.setattr(requests, "request", fora_do_ar)
        client.force_login(pedido_cartao.cliente)
        resposta = client.get(f"/minha-conta/pedidos/{pedido_cartao.codigo}/pagar/", follow=True)
        assert "Não foi possível abrir o pagamento" in resposta.content.decode()

    def test_cancelar_apaga_a_cobranca(
        self, pedido_cartao, chamadas, cartao_ativo, django_capture_on_commit_callbacks
    ):
        asaas.cobrar_cartao(pedido_cartao)
        with django_capture_on_commit_callbacks(execute=True):
            servicos.cancelar(pedido_cartao)
        assert chamadas[-1]["metodo"] == "DELETE"
        assert chamadas[-1]["url"].endswith("/installments/inst-1")

    def test_cancelar_pago_estorna(
        self, pedido_cartao, chamadas, cartao_ativo, django_capture_on_commit_callbacks
    ):
        asaas.cobrar_cartao(pedido_cartao)
        pedido = servicos.marcar_pago(pedido_cartao)
        with django_capture_on_commit_callbacks(execute=True):
            servicos.cancelar(pedido)
        assert chamadas[-1]["metodo"] == "POST"
        assert chamadas[-1]["url"].endswith("/installments/inst-1/refund")


@pytest.mark.django_db
class TestWebhook:
    def _avisar(self, client, pedido, evento="PAYMENT_CONFIRMED", token=TOKEN):
        corpo = {"id": "evt_1", "event": evento, "payment": {"externalReference": pedido.codigo}}
        return client.post(
            "/pagamentos/asaas/",
            data=json.dumps(corpo),
            content_type="application/json",
            headers={"asaas-access-token": token},
        )

    def test_cartao_aprovado_marca_pago_uma_vez(self, client, pedido_cartao, cartao_ativo):
        assert self._avisar(client, pedido_cartao).status_code == 200
        pedido_cartao.refresh_from_db()
        assert pedido_cartao.status == Pedido.Status.PAGO
        # Asaas may deliver again, and RECEIVED comes ~30 days later for cards
        assert self._avisar(client, pedido_cartao, "PAYMENT_RECEIVED").status_code == 200
        pedido_cartao.refresh_from_db()
        assert pedido_cartao.status == Pedido.Status.PAGO

    def test_token_errado_e_recusado(self, client, pedido_cartao, cartao_ativo):
        assert self._avisar(client, pedido_cartao, token="outro").status_code == 401
        pedido_cartao.refresh_from_db()
        assert pedido_cartao.status == Pedido.Status.AGUARDANDO_PAGAMENTO

    def test_sem_token_configurado_recusa_tudo(self, client, pedido_cartao):
        assert self._avisar(client, pedido_cartao).status_code == 401

    def test_pedido_desconhecido_responde_ok(self, client, cartao_ativo):
        resposta = client.post(
            "/pagamentos/asaas/",
            data=json.dumps({"event": "PAYMENT_CONFIRMED", "payment": {"externalReference": "X"}}),
            content_type="application/json",
            headers={"asaas-access-token": TOKEN},
        )
        assert resposta.status_code == 200


@pytest.mark.django_db
class TestEtapaPagamento:
    def _ate_pagamento(self, client, cliente, endereco, pronta):
        client.force_login(cliente)
        client.post("/sacola/adicionar/", {"variacao": pronta.pk, "quantidade": 1})
        client.post("/checkout/entrega/", {"endereco": str(endereco.pk)})

    def test_sem_asaas_so_pix(self, client, cliente, endereco, pronta):
        self._ate_pagamento(client, cliente, endereco, pronta)
        html = client.get("/checkout/pagamento/").content.decode()
        assert 'value="pix"' in html and 'value="cartao"' not in html
        resposta = client.post("/checkout/pagamento/", {"metodo": "cartao"})
        assert resposta.status_code == 200  # not accepted

    def test_cartao_exige_cpf_valido(self, client, cliente, endereco, pronta, cartao_ativo):
        self._ate_pagamento(client, cliente, endereco, pronta)
        resposta = client.post("/checkout/pagamento/", {"metodo": "cartao", "cpf": "123"})
        assert "Digite um CPF válido" in resposta.content.decode()
        cliente.refresh_from_db()
        assert not cliente.cpf
