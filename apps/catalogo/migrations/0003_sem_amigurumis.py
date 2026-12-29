"""The store doesn't make amigurumis: the category and its subcategories leave the site.

A category without pieces is deleted. One that still has pieces (orders keep pointing
at them) is hidden instead, and its pieces are archived, so nothing is lost and they
can be moved to another category in /gestao/ if needed.
"""

from django.db import migrations


def ajustar(apps, schema_editor):
    Categoria = apps.get_model("catalogo", "Categoria")
    Produto = apps.get_model("catalogo", "Produto")

    pai = Categoria.objects.filter(slug="amigurumis").first()
    if pai is None:
        return
    # Subcategories first, then the category itself.
    for categoria in [*Categoria.objects.filter(pai=pai), pai]:
        pecas = Produto.objects.filter(categoria=categoria)
        pecas.update(status="arquivado", destaque=False)
        if pecas.exists() or Categoria.objects.filter(pai=categoria).exists():
            Categoria.objects.filter(pk=categoria.pk).update(ativa=False)
        else:
            categoria.delete()


class Migration(migrations.Migration):
    dependencies = [("catalogo", "0002_categorias_roupas")]

    operations = [migrations.RunPython(ajustar, migrations.RunPython.noop)]
