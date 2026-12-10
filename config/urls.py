from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "Arcana Crochet"
admin.site.site_title = "Arcana Crochet"
admin.site.index_title = "Painel completo"

urlpatterns = [
    path(settings.ADMIN_URL, admin.site.urls),
    path("conta/", include("allauth.urls")),
    path("gestao/", include("apps.gestao.urls")),
    path("", include("apps.catalogo.urls")),
    path("", include("apps.pedidos.urls")),
    path("", include("apps.contas.urls")),
    path("", include("apps.core.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
