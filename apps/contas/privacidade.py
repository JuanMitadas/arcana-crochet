"""Data subject rights (LGPD art. 18): a copy of the data and account deletion.

Customers use these from "Meus dados" in their account (apps/contas/views.py), and the
team can run the same functions for a request that arrives by email.
"""

from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from allauth.socialaccount.models import SocialAccount
from django.db import transaction
from django.utils import timezone

from apps.pedidos.models import Pedido

from .models import Usuario

# Orders still moving: deleting the account now would leave the customer without a way
# to follow them, and the store without the address to deliver.
STATUS_EM_ANDAMENTO = [
    Pedido.Status.AGUARDANDO_PAGAMENTO,
    Pedido.Status.PAGO,
    Pedido.Status.EM_SEPARACAO,
    Pedido.Status.ENVIADO,
]


def _data(valor):
    return valor.isoformat() if valor else None


def exportar(usuario: Usuario) -> dict:
    """Everything the store keeps about the customer, in a readable, portable form."""
    return {
        "gerado_em": timezone.now().isoformat(),
        "conta": {
            "email": usuario.email,
            "nome_completo": usuario.nome_completo,
            "nome_exibicao": usuario.nome_exibicao,
            "cpf": usuario.cpf,
            "cadastrado_em": _data(usuario.date_joined),
            "ultimo_acesso": _data(usuario.last_login),
            "termos_aceitos": usuario.termos_versao,
            "termos_aceitos_em": _data(usuario.termos_aceitos_em),
            "entra_com_google": SocialAccount.objects.filter(user=usuario).exists(),
        },
        "enderecos": [
            {
                "apelido": e.apelido,
                "destinatario": e.destinatario,
                "telefone": e.telefone,
                "cep": e.cep,
                "logradouro": e.logradouro,
                "numero": e.numero,
                "complemento": e.complemento,
                "bairro": e.bairro,
                "cidade": e.cidade,
                "uf": e.uf,
                "principal": e.padrao,
            }
            for e in usuario.enderecos.all()
        ],
        "pedidos": [
            {
                "codigo": p.codigo,
                "feito_em": _data(p.criado_em),
                "status": p.get_status_display(),
                "forma_de_pagamento": p.get_metodo_pagamento_display(),
                "parcelas": p.parcelas,
                "total_centavos": p.total_centavos,
                "frete": p.frete_servico,
                "endereco_de_entrega": p.endereco_entrega,
                "codigo_rastreio": p.codigo_rastreio,
                "recado": p.observacao,
                "itens": [
                    {
                        "peca": i.nome,
                        "variacao": i.detalhes,
                        "quantidade": i.quantidade,
                        "preco_unitario_centavos": i.preco_unitario_centavos,
                    }
                    for i in p.itens.all()
                ],
            }
            for p in usuario.pedidos.prefetch_related("itens")
        ],
        "avaliacoes": [
            {
                "peca": a.produto.nome,
                "nota": a.nota,
                "titulo": a.titulo,
                "comentario": a.comentario,
                "status": a.get_status_display(),
                "feita_em": _data(a.criado_em),
            }
            for a in usuario.avaliacoes.select_related("produto")
        ],
    }


def pode_excluir(usuario: Usuario) -> bool:
    return not usuario.pedidos.filter(status__in=STATUS_EM_ANDAMENTO).exists()


@transaction.atomic
def excluir(usuario: Usuario) -> None:
    """Delete the account, keeping only what the law requires.

    Without orders, the account is deleted for good. With orders, the orders stay
    (consumer and tax obligations: they keep the delivery address and items, as in the
    privacy policy) and everything else is erased: the account is left without email,
    name, CPF, addresses, reviews, sign-in methods or a usable password.
    """
    if not usuario.pedidos.exists():
        usuario.delete()
        return
    usuario.avaliacoes.all().delete()
    usuario.enderecos.all().delete()
    EmailAddress.objects.filter(user=usuario).delete()
    SocialAccount.objects.filter(user=usuario).delete()  # also drops its tokens
    Authenticator.objects.filter(user=usuario).delete()
    usuario.email = f"excluido-{usuario.pk}@excluido.invalid"
    usuario.nome_completo = ""
    usuario.nome_exibicao = ""
    usuario.cpf = None
    usuario.asaas_cliente_id = None
    usuario.observacao_interna = ""
    usuario.is_active = False
    usuario.set_unusable_password()
    usuario.save()
