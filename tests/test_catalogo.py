import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.catalogo.estoque import EstoqueInsuficiente, registrar_movimentacao
from apps.catalogo.models import Categoria, MovimentacaoEstoque, Produto, ProdutoVariacao

Tipo = MovimentacaoEstoque.Tipo


class TestRestricoesDoBanco:
    def test_preco_precisa_ser_positivo(self, criar_produto):
        with pytest.raises(IntegrityError), transaction.atomic():
            criar_produto(preco_centavos=0)

    def test_promocao_precisa_ser_menor_que_o_preco(self, criar_produto):
        with pytest.raises(IntegrityError), transaction.atomic():
            criar_produto(preco_centavos=10_000, preco_promocional_centavos=10_000)

    def test_sob_encomenda_exige_prazo_de_producao(self, criar_produto):
        with pytest.raises(IntegrityError), transaction.atomic():
            criar_produto(disponibilidade=Produto.Disponibilidade.SOB_ENCOMENDA)
        produto = criar_produto(
            disponibilidade=Produto.Disponibilidade.SOB_ENCOMENDA, prazo_producao_dias=10
        )
        assert produto.pk


class TestPrecos:
    def test_preco_atual_usa_promocao(self, criar_produto):
        produto = criar_produto(preco_centavos=10_000, preco_promocional_centavos=8_000)
        assert produto.preco_atual_centavos == 8_000
        assert produto.em_promocao

    def test_variacao_soma_ajuste_ao_preco(self, produto):
        variacao = ProdutoVariacao.objects.create(
            produto=produto, sku="URSO-G", tamanho="G", preco_ajuste_centavos=1_500
        )
        assert variacao.preco_centavos == 12_990 + 1_500


class TestEstoque:
    def test_entrada_e_saida_atualizam_estoque_e_historico(self, variacao, admin_usuario):
        registrar_movimentacao(variacao, Tipo.ENTRADA_PRODUCAO, 3, autor=admin_usuario)
        registrar_movimentacao(variacao, Tipo.VENDA, -1)
        variacao.refresh_from_db()
        assert variacao.estoque == 2
        assert list(
            variacao.movimentacoes.order_by("criado_em").values_list(
                "quantidade", "estoque_resultante"
            )
        ) == [(3, 3), (-1, 2)]

    def test_saida_maior_que_o_estoque_e_recusada(self, variacao):
        registrar_movimentacao(variacao, Tipo.ENTRADA_PRODUCAO, 1)
        with pytest.raises(EstoqueInsuficiente):
            registrar_movimentacao(variacao, Tipo.VENDA, -2)
        variacao.refresh_from_db()
        assert variacao.estoque == 1
        assert variacao.movimentacoes.count() == 1

    def test_quantidade_zero_e_recusada(self, variacao):
        with pytest.raises(ValidationError):
            registrar_movimentacao(variacao, Tipo.AJUSTE, 0)

    def test_produto_esgota_e_volta_sozinho(self, produto, variacao):
        registrar_movimentacao(variacao, Tipo.ENTRADA_PRODUCAO, 1)
        registrar_movimentacao(variacao, Tipo.VENDA, -1)
        produto.refresh_from_db()
        assert produto.status == Produto.Status.ESGOTADO

        registrar_movimentacao(variacao, Tipo.ENTRADA_PRODUCAO, 2)
        produto.refresh_from_db()
        assert produto.status == Produto.Status.ATIVO

    def test_sob_encomenda_nunca_esgota(self, criar_produto):
        produto = criar_produto(
            disponibilidade=Produto.Disponibilidade.SOB_ENCOMENDA, prazo_producao_dias=7
        )
        variacao = ProdutoVariacao.objects.create(produto=produto, sku="SOB-1")
        registrar_movimentacao(variacao, Tipo.ENTRADA_PRODUCAO, 1)
        registrar_movimentacao(variacao, Tipo.VENDA, -1)
        produto.refresh_from_db()
        assert produto.status == Produto.Status.ATIVO

    def test_rascunho_nao_muda_de_status(self, criar_produto):
        produto = criar_produto(status=Produto.Status.RASCUNHO)
        variacao = ProdutoVariacao.objects.create(produto=produto, sku="RASC-1")
        registrar_movimentacao(variacao, Tipo.ENTRADA_PRODUCAO, 1)
        registrar_movimentacao(variacao, Tipo.VENDA, -1)
        produto.refresh_from_db()
        assert produto.status == Produto.Status.RASCUNHO


class TestVitrine:
    def test_home_mostra_so_produtos_visiveis(self, client, criar_produto):
        criar_produto(nome="Urso ativo", slug="urso-ativo")
        criar_produto(nome="Urso rascunho", slug="urso-rascunho", status=Produto.Status.RASCUNHO)
        conteudo = client.get("/").content.decode()
        assert "Urso ativo" in conteudo
        assert "Urso rascunho" not in conteudo

    def test_listagem_com_htmx_devolve_so_os_resultados(self, client, produto):
        resposta = client.get("/loja/", headers={"HX-Request": "true", "HX-Target": "resultados"})
        conteudo = resposta.content.decode()
        assert produto.nome in conteudo
        assert "<html" not in conteudo

    def test_detalhe_do_produto(self, client, produto, variacao, cartao_ativo):
        resposta = client.get(produto.get_absolute_url())
        assert resposta.status_code == 200
        conteudo = resposta.content.decode()
        assert "R$ 129,90" in conteudo
        assert "R$ 123,41" in conteudo  # Pix price (5% off)

    def test_sem_cartao_mostra_so_o_pix(self, client, produto, variacao):
        conteudo = client.get(produto.get_absolute_url()).content.decode()
        assert "R$ 123,41" in conteudo and "no cartão" not in conteudo

    def test_rascunho_nao_tem_pagina_publica(self, client, criar_produto):
        produto = criar_produto(status=Produto.Status.RASCUNHO)
        assert client.get(produto.get_absolute_url()).status_code == 404


class TestPainel:
    def test_paginas_do_painel_abrem(self, client, admin_usuario, produto, variacao):
        client.force_login(admin_usuario)
        for url in [
            "/admin/",
            "/admin/catalogo/produto/",
            f"/admin/catalogo/produto/{produto.pk}/change/",
            "/admin/catalogo/movimentacaoestoque/add/",
            "/admin/contas/usuario/add/",
            "/admin/pedidos/pedido/",
            "/admin/pedidos/cupom/add/",
            "/admin/avaliacoes/avaliacao/",
        ]:
            assert client.get(url).status_code == 200, url

    def test_movimentacao_pelo_painel_altera_estoque(self, client, admin_usuario, variacao):
        client.force_login(admin_usuario)
        resposta = client.post(
            "/admin/catalogo/movimentacaoestoque/add/",
            {"variacao": variacao.pk, "tipo": Tipo.ENTRADA_PRODUCAO, "quantidade": 4},
        )
        assert resposta.status_code == 302
        variacao.refresh_from_db()
        assert variacao.estoque == 4
        assert variacao.movimentacoes.get().autor == admin_usuario

    def test_painel_recusa_saida_sem_estoque(self, client, admin_usuario, variacao):
        client.force_login(admin_usuario)
        resposta = client.post(
            "/admin/catalogo/movimentacaoestoque/add/",
            {"variacao": variacao.pk, "tipo": Tipo.VENDA, "quantidade": -1},
        )
        assert resposta.status_code == 200
        assert "Estoque insuficiente" in resposta.content.decode()
        assert variacao.movimentacoes.count() == 0


@pytest.mark.django_db
def test_migracao_das_categorias_de_roupa():
    """catalogo 0002: clothing categories exist and Bichinhos was folded into its parent."""
    from importlib import import_module

    from django.apps import apps as registro

    slugs = set(Categoria.objects.values_list("slug", flat=True))
    assert {"blusas", "camisas", "shorts", "chapeus", "calcas"} <= slugs

    amigurumis = Categoria.objects.create(nome="Amigurumis", slug="amigurumis")
    bichinhos = Categoria.objects.create(nome="Bichinhos", slug="bichinhos", pai=amigurumis)
    urso = Produto.objects.create(
        categoria=bichinhos, nome="Urso", slug="urso", preco_centavos=100,
        peso_g=1, altura_cm=1, largura_cm=1, comprimento_cm=1,
    )  # fmt: skip
    import_module("apps.catalogo.migrations.0002_categorias_roupas").ajustar(registro, None)
    urso.refresh_from_db()
    assert urso.categoria == amigurumis
    assert not Categoria.objects.filter(slug="bichinhos").exists()
    assert Categoria.objects.filter(slug="blusas").count() == 1  # running again adds nothing


@pytest.mark.django_db
def test_migracao_tira_os_amigurumis(client):
    """catalogo 0003: Amigurumis leaves the site; pieces are archived, not deleted."""
    from importlib import import_module

    from django.apps import apps as registro

    ajustar = import_module("apps.catalogo.migrations.0003_sem_amigurumis").ajustar
    amigurumis = Categoria.objects.create(nome="Amigurumis", slug="amigurumis")
    vazia = Categoria.objects.create(nome="Seres mágicos", slug="seres-magicos", pai=amigurumis)
    urso = Produto.objects.create(
        categoria=amigurumis, nome="Urso", slug="urso", preco_centavos=100, destaque=True,
        peso_g=1, altura_cm=1, largura_cm=1, comprimento_cm=1, status=Produto.Status.ATIVO,
    )  # fmt: skip
    ajustar(registro, None)
    urso.refresh_from_db()
    amigurumis.refresh_from_db()
    assert urso.status == Produto.Status.ARQUIVADO and not urso.destaque
    assert not amigurumis.ativa
    assert not Categoria.objects.filter(pk=vazia.pk).exists()
    assert client.get("/c/amigurumis/").status_code == 404
    assert "Amigurumis" not in client.get("/").content.decode()
    ajustar(registro, None)  # running again changes nothing
    assert Categoria.objects.filter(pk=amigurumis.pk, ativa=False).exists()
