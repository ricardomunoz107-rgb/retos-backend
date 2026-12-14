from django.db import migrations


def crear_grupos_y_permisos(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")

    participantes = Group.objects.get_or_create(name="Participantes")[0]
    participantes.permissions.clear()

    gestores = Group.objects.get_or_create(name="Gestores")[0]
    gestores.permissions.clear()

    for model_name in ("categoria", "reto", "retoresuelto", "envio"):
        for action in ("view", "add", "change", "delete"):
            codename = f"{action}_{model_name}"
            permission = Permission.objects.filter(
                content_type__app_label="retos",
                codename=codename,
            ).first()
            if permission:
                gestores.permissions.add(permission)


def eliminar_grupos(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Group.objects.filter(name__in=["Participantes", "Gestores"]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("retos", "0007_seed_extended_demo_activity"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [
        migrations.RunPython(crear_grupos_y_permisos, eliminar_grupos),
    ]
