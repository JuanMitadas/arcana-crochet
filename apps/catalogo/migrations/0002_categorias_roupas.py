"""Store categories: clothing added, and "Amigurumis › Bichinhos" folded into Amigurumis.

Data only. Safe to run on any database: it creates what is missing and leaves the
rest as it is.
"""

from django.db import migrations

NOVAS = [
    ("blusas", "Blusas", "Blusas de crochê feitas à mão."),
    ("camisas", "Camisas", "Camisas de crochê feitas à mão."),
    ("shorts", "Shorts", "Shorts de crochê feitos à mão."),
    ("chapeus", "Chapéus", "Chapéus de crochê feitos à mão."),
    ("calcas", "Calças", "Calças de crochê feitas à mão."),
]


def ajustar(apps, schema_editor):
    Categoria = apps.get_model("catalogo", "Categoria")
    Produto = apps.get_model("catalogo", "Produto")

    bichinhos = Categoria.objects.filter(slug="bichinhos").first()
    if bichinhos is not None and not bichinhos.filhas.exists():
        if bichinhos.pai_id:
            Produto.objects.filter(categoria=bichinhos).update(categoria_id=bichinhos.pai_id)
        if not Produto.objects.filter(categoria=bichinhos).exists():
            bichinhos.delete()

    ultima = (
        Categoria.objects.filter(pai__isnull=True)
        .order_by("-ordem")
        .values_list("ordem", flat=True)
        .first()
    )
    ordem = (ultima or 0) + 1
    for slug, nome, descricao in NOVAS:
        _, criada = Categoria.objects.get_or_create(
            slug=slug, defaults={"nome": nome, "descricao": descricao, "ordem": ordem}
        )
        ordem += criada


class Migration(migrations.Migration):
    dependencies = [("catalogo", "0001_initial")]

    operations = [migrations.RunPython(ajustar, migrations.RunPython.noop)]
