from django.db import migrations


def asignar_permisos_gestores(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    ContentType = apps.get_model("contenttypes", "ContentType")
    database = schema_editor.connection.alias

    participantes = Group.objects.using(database).get_or_create(name="Participantes")[0]
    participantes.permissions.clear()
    gestores = Group.objects.using(database).get_or_create(name="Gestores")[0]
    gestores.permissions.clear()

    for model_name in ("categoria", "reto", "retoresuelto", "envio"):
        model = apps.get_model("retos", model_name)
        content_type = ContentType.objects.using(database).get_or_create(
            app_label="retos",
            model=model_name,
        )[0]
        for action in ("view", "add", "change", "delete"):
            codename = f"{action}_{model_name}"
            permission = Permission.objects.using(database).get_or_create(
                content_type=content_type,
                codename=codename,
                defaults={"name": f"Can {action} {model._meta.verbose_name}"},
            )[0]
            gestores.permissions.add(permission)


def revertir_permisos_gestores(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    database = schema_editor.connection.alias
    gestores = Group.objects.using(database).filter(name="Gestores").first()
    if gestores:
        gestores.permissions.clear()


class Migration(migrations.Migration):
    dependencies = [
        ("retos", "0008_seed_security_groups"),
    ]

    operations = [
        migrations.RunPython(asignar_permisos_gestores, revertir_permisos_gestores),
    ]
