from django.urls import path

from . import views

app_name = "contas"

urlpatterns = [
    path("minha-conta/dados/", views.meus_dados, name="meus_dados"),
    path("minha-conta/dados/baixar/", views.baixar_dados, name="baixar_dados"),
    path("minha-conta/dados/excluir/", views.excluir_conta, name="excluir_conta"),
]
