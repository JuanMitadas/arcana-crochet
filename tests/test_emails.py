import pytest
from django.core.exceptions import ValidationError

from apps.pedidos import emails, servicos
from apps.pedidos.carrinho import Carrinho
from tests.conftest import Requisicao

LOJA_PIX = {"PIX_CHAVE": "loja@exemplo.com", "PIX_RECEBEDOR": "Kamilly", "PIX_CIDADE": "Cotia"}


@pytest.fixture
def pix_configurado(settings):
    settings.LOJA = {**settings.LOJA, **LOJA_PIX, "EMAIL_PEDIDOS": "pedidos@arcana.test"}


def _fechar(cliente, endereco, carrinho, metodo="pix"):
    carrinho.cep = endereco.cep
    carrinho.salvar()
    return servicos.criar_pedido(cliente, carrinho, endereco, metodo)


@pytest.mark.django_db
class TestEmailsDoPedido:
    def test_pedido_novo_avisa_cliente_e_loja(
        self, cliente, endereco, carrinho, pronta, pix_configurado, mailoutbox,
        django_capture_on_commit_callbacks,
    ):  # fmt: skip
        carrinho.adicionar(pronta, 1)
        with django_capture_on_commit_callbacks(execute=True):
            pedido = _fechar(cliente, endereco, carrinho)
        para_cliente, para_loja = mailoutbox
        assert para_cliente.to == ["cliente@teste.com"]
        assert pedido.codigo in para_cliente.subject
        assert para_cliente.subject.startswith("[Arcana Crochet] ")
        # Pix code to copy and paste, in both versions of the email
        assert "br.gov.bcb.pix" in para_cliente.body
        assert "br.gov.bcb.pix" in para_cliente.alternatives[0].content
        assert pedido.get_absolute_url() in para_cliente.body
        assert para_loja.to == ["pedidos@arcana.test"]
        assert f"/gestao/pedidos/{pedido.codigo}/" in para_loja.body

    def test_texto_puro_sem_escape_html(
        self, cliente, endereco, carrinho, pronta, mailoutbox, django_capture_on_commit_callbacks
    ):
        cliente.nome_completo = "Ana & Bia"
        cliente.save()
        carrinho.adicionar(pronta, 1)
        with django_capture_on_commit_callbacks(execute=True):
            _fechar(cliente, endereco, carrinho)
        assert "Ana & Bia" in mailoutbox[0].body
        assert "Ana &amp; Bia" in mailoutbox[0].alternatives[0].content

    def test_pagamento_envio_e_cancelamento(
        self, cliente, endereco, carrinho, pronta, mailoutbox, django_capture_on_commit_callbacks
    ):
        carrinho.adicionar(pronta, 1)
        pedido = _fechar(cliente, endereco, carrinho)
        with django_capture_on_commit_callbacks(execute=True):
            pedido = servicos.marcar_pago(pedido)
        assert [m.subject.split("] ")[1] for m in mailoutbox] == [
            f"Pagamento aprovado: pedido {pedido.codigo}",
            f"Pagamento aprovado: {pedido.codigo}",
        ]
        mailoutbox.clear()
        with django_capture_on_commit_callbacks(execute=True):
            pedido = servicos.avancar(pedido)
            assert not mailoutbox  # being prepared: no email
            pedido = servicos.avancar(pedido, codigo_rastreio="aa123456789br")
        (enviado,) = mailoutbox
        assert "AA123456789BR" in enviado.body

        segundo = Carrinho(Requisicao())
        segundo.adicionar(pronta, 1)
        outro = _fechar(cliente, endereco, segundo)
        mailoutbox.clear()
        with django_capture_on_commit_callbacks(execute=True):
            servicos.cancelar(outro, motivo="Pagamento não recebido no prazo")
        assert "pagamento não recebido no prazo" in mailoutbox[0].body
        assert "Nenhum valor foi cobrado" in mailoutbox[0].body

    def test_pedido_desfeito_nao_envia(
        self, cliente, endereco, carrinho, mailoutbox, django_capture_on_commit_callbacks
    ):
        with django_capture_on_commit_callbacks(execute=True), pytest.raises(ValidationError):
            _fechar(cliente, endereco, carrinho)  # empty bag
        assert mailoutbox == []

    def test_falha_no_envio_nao_quebra(
        self, cliente, endereco, carrinho, pronta, mailoutbox, monkeypatch, caplog,
        django_capture_on_commit_callbacks,
    ):  # fmt: skip
        def quebrar(*args, **kwargs):
            raise ConnectionRefusedError("SMTP fora do ar")

        monkeypatch.setattr("django.core.mail.EmailMultiAlternatives.send", quebrar)
        carrinho.adicionar(pronta, 1)
        with django_capture_on_commit_callbacks(execute=True):
            pedido = _fechar(cliente, endereco, carrinho)
        assert pedido.pk and "Could not send" in caplog.text

    def test_silenciados(
        self, cliente, endereco, carrinho, pronta, mailoutbox, django_capture_on_commit_callbacks
    ):
        carrinho.adicionar(pronta, 1)
        with django_capture_on_commit_callbacks(execute=True), emails.silenciados():
            _fechar(cliente, endereco, carrinho)
        assert mailoutbox == []


@pytest.mark.django_db
class TestPaginasLegais:
    def test_paginas_e_rodape(self, client):
        for url, titulo in [
            ("/privacidade/", "Política de privacidade"),
            ("/termos/", "Termos de uso"),
        ]:
            html = client.get(url).content.decode()
            assert titulo in html
        rodape = client.get("/sobre/").content.decode()
        assert 'href="/termos/"' in rodape and 'href="/privacidade/"' in rodape

    def test_cadastro_menciona_os_termos(self, client):
        assert 'href="/termos/"' in client.get("/conta/signup/").content.decode()

    def test_checkout_registra_versao_dos_termos(self, client, cliente, endereco, pronta, settings):
        client.force_login(cliente)
        client.post("/sacola/adicionar/", {"variacao": pronta.pk, "quantidade": 1})
        client.post("/checkout/entrega/", {"endereco": str(endereco.pk), "frete": "pac"})
        client.post("/checkout/pagamento/", {"metodo": "pix"})
        client.post("/checkout/revisao/", {"aceite": "1"})
        cliente.refresh_from_db()
        assert cliente.termos_versao == settings.LOJA["TERMOS_VERSAO"]
        assert cliente.termos_aceitos_em is not None
