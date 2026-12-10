import json
import logging

import pytest
from allauth.account.models import EmailAddress

from apps.avaliacoes.models import Avaliacao
from apps.contas import privacidade
from apps.contas.models import Endereco, Usuario
from apps.pedidos import servicos
from apps.pedidos.models import Pedido


def _comprar(cliente, endereco, carrinho, variacao):
    carrinho.adicionar(variacao, 1)
    carrinho.cep = endereco.cep
    carrinho.salvar()
    return servicos.criar_pedido(cliente, carrinho, endereco, "pix")


@pytest.mark.django_db
class TestMeusDados:
    def test_corrigir_dados(self, client, cliente):
        client.force_login(cliente)
        resposta = client.post(
            "/minha-conta/dados/",
            {"nome_completo": "Marina A. Souza", "nome_exibicao": "Mari", "cpf": "529.982.247-25"},
        )
        assert resposta.status_code == 302
        cliente.refresh_from_db()
        assert cliente.nome_completo == "Marina A. Souza" and cliente.cpf == "52998224725"

    def test_cpf_invalido(self, client, cliente):
        client.force_login(cliente)
        resposta = client.post("/minha-conta/dados/", {"nome_completo": "Marina", "cpf": "123"})
        assert "Digite um CPF válido" in resposta.content.decode()

    def test_baixar_copia(self, client, cliente, endereco, carrinho, pronta):
        pedido = _comprar(cliente, endereco, carrinho, pronta)
        client.force_login(cliente)
        resposta = client.get("/minha-conta/dados/baixar/")
        assert resposta["Content-Disposition"].startswith("attachment;")
        dados = json.loads(resposta.content)
        assert dados["conta"]["email"] == "cliente@teste.com"
        assert dados["enderecos"][0]["cep"] == "01310100"
        assert dados["pedidos"][0]["codigo"] == pedido.codigo
        assert dados["pedidos"][0]["itens"][0]["quantidade"] == 1

    def test_precisa_entrar(self, client):
        assert client.get("/minha-conta/dados/baixar/").status_code == 302


@pytest.mark.django_db
class TestExcluirConta:
    def test_sem_pedidos_apaga_tudo(self, client, cliente, endereco):
        client.force_login(cliente)
        resposta = client.post("/minha-conta/dados/excluir/", {"confirmacao": "excluir"})
        assert resposta.url == "/"
        assert not Usuario.objects.filter(pk=cliente.pk).exists()
        assert not Endereco.objects.exists() and not EmailAddress.objects.exists()

    def test_exige_confirmacao(self, client, cliente):
        client.force_login(cliente)
        client.post("/minha-conta/dados/excluir/", {"confirmacao": "sim"})
        assert Usuario.objects.filter(pk=cliente.pk, is_active=True).exists()

    def test_pedido_em_andamento_bloqueia(self, client, cliente, endereco, carrinho, pronta):
        _comprar(cliente, endereco, carrinho, pronta)
        client.force_login(cliente)
        client.post("/minha-conta/dados/excluir/", {"confirmacao": "EXCLUIR"})
        assert Usuario.objects.get(pk=cliente.pk).is_active

    def test_com_pedidos_entregues_anonimiza(
        self, client, cliente, endereco, carrinho, pronta, produto
    ):
        pedido = _comprar(cliente, endereco, carrinho, pronta)
        pedido = servicos.marcar_pago(pedido)
        for _ in range(2):
            pedido = servicos.avancar(pedido, codigo_rastreio="AA123BR")
        pedido = servicos.avancar(pedido)
        assert pedido.status == Pedido.Status.ENTREGUE
        Avaliacao.objects.create(produto=produto, autor=cliente, nota=5, comentario="Amei")
        cliente.cpf = "52998224725"
        cliente.save()

        client.force_login(cliente)
        client.post("/minha-conta/dados/excluir/", {"confirmacao": "EXCLUIR"})
        conta = Usuario.objects.get(pk=cliente.pk)
        assert conta.email.endswith("@excluido.invalid")
        assert not conta.is_active and not conta.has_usable_password()
        assert conta.nome_completo == "" and conta.cpf is None
        assert not conta.enderecos.exists() and not conta.avaliacoes.exists()
        assert not EmailAddress.objects.filter(user=conta).exists()
        # the order stays, for the legal retention period
        assert Pedido.objects.get(pk=pedido.pk).endereco_entrega["cep"] == "01310100"
        # and the old email can sign up again
        assert not Usuario.objects.filter(email="cliente@teste.com").exists()

    def test_pode_excluir(self, cliente):
        assert privacidade.pode_excluir(cliente)


@pytest.mark.django_db
class TestRegistroDeAcesso:
    def test_registra_ip_sem_query_string(self, client, cliente, settings, caplog):
        settings.ALLAUTH_TRUSTED_CLIENT_IP_HEADER = "X-Arcana-Ip"
        client.force_login(cliente)
        with caplog.at_level(logging.INFO, logger="arcana.acesso"):
            client.get("/loja/?q=urso&token=segredo", headers={"X-Arcana-Ip": "203.0.113.7"})
        (linha,) = [r.getMessage() for r in caplog.records if r.name == "arcana.acesso"]
        assert "ip=203.0.113.7" in linha and f"usuario={cliente.pk}" in linha
        assert "caminho=/loja/ " in linha and "status=200" in linha
        assert "segredo" not in linha

    def test_ignora_o_aquecimento(self, client, caplog):
        with caplog.at_level(logging.INFO, logger="arcana.acesso"):
            client.get("/healthz/")
        assert not [r for r in caplog.records if r.name == "arcana.acesso"]
