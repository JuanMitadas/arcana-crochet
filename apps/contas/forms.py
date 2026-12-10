from django import forms
from unfold.forms import AdminPasswordChangeForm as SenhaAdminForm  # noqa: F401 (used by the admin)
from unfold.forms import UserChangeForm, UserCreationForm

from . import cpf
from .models import Usuario


class UsuarioCriacaoForm(UserCreationForm):
    class Meta:
        model = Usuario
        fields = ("email", "papel")


class UsuarioAlteracaoForm(UserChangeForm):
    class Meta:
        model = Usuario
        fields = "__all__"


class MeusDadosForm(forms.ModelForm):
    """What customers can correct themselves (LGPD art. 18, III)."""

    # Longer than the column: accepts the formatted "000.000.000-00".
    cpf = forms.CharField(
        label="CPF", max_length=14, required=False, help_text="Só é pedido para pagar com cartão."
    )

    class Meta:
        model = Usuario
        fields = ("nome_completo", "nome_exibicao", "cpf")
        help_texts = {
            "nome_exibicao": "Aparece nas suas avaliações. Vazio: primeiro nome e inicial.",
        }

    def clean_cpf(self):
        valor = cpf.limpar(self.cleaned_data.get("cpf") or "")
        if valor and not cpf.valido(valor):
            raise forms.ValidationError("Digite um CPF válido.")
        return valor or None


class ExcluirContaForm(forms.Form):
    confirmacao = forms.CharField(
        label="Para confirmar, digite EXCLUIR",
        max_length=10,
    )

    def clean_confirmacao(self):
        if self.cleaned_data["confirmacao"].strip().upper() != "EXCLUIR":
            raise forms.ValidationError("Digite EXCLUIR para confirmar.")
        return "EXCLUIR"
