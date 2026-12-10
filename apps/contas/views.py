import json

from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import privacidade
from .cpf import formatar
from .forms import ExcluirContaForm, MeusDadosForm


@login_required
def meus_dados(request):
    usuario = request.user
    form = MeusDadosForm(request.POST or None, instance=usuario)
    if usuario.cpf and not form.is_bound:
        form.initial["cpf"] = formatar(usuario.cpf)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Dados atualizados.")
        return redirect("contas:meus_dados")
    return render(
        request,
        "contas/meus_dados.html",
        {
            "form": form,
            "excluir_form": ExcluirContaForm(),
            "pode_excluir": privacidade.pode_excluir(usuario),
            "secao": "dados",
        },
    )


@login_required
def baixar_dados(request):
    """A copy of everything the store keeps about the customer (LGPD art. 18, II and V)."""
    dados = json.dumps(privacidade.exportar(request.user), ensure_ascii=False, indent=2)
    resposta = HttpResponse(dados, content_type="application/json; charset=utf-8")
    nome = f"arcana-meus-dados-{timezone.localdate().isoformat()}.json"
    resposta["Content-Disposition"] = f'attachment; filename="{nome}"'
    return resposta


@login_required
@require_POST
def excluir_conta(request):
    """Account deletion (LGPD art. 18, VI), with what the law requires kept."""
    form = ExcluirContaForm(request.POST)
    if not privacidade.pode_excluir(request.user):
        messages.error(
            request,
            "Você tem pedidos em andamento. Assim que forem entregues ou cancelados, "
            "você pode excluir a conta.",
        )
        return redirect("contas:meus_dados")
    if not form.is_valid():
        messages.error(request, "Digite EXCLUIR para confirmar a exclusão da conta.")
        return redirect("contas:meus_dados")
    usuario = request.user
    logout(request)
    privacidade.excluir(usuario)
    messages.success(request, "Sua conta foi excluída.")
    return redirect("catalogo:home")
