from base64 import b64encode

from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.admin.sites import AdminSite
from django.core.exceptions import PermissionDenied

from .models import Categoria, Envio, Reto, RetoResuelto
from .validadores import ejecutar_codigo_restringido
from .admin import RetoResueltoAdmin


class HomeViewTests(TestCase):
    def test_home_displays_challenges_without_project_folders(self):
        response = self.client.get(reverse("home"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Desafíos Disponibles")
        self.assertNotContains(response, "Carpetas del proyecto")

    def test_home_shows_database_challenges_and_statistics(self):
        categoria = Categoria.objects.create(nombre="Algoritmos")
        Reto.objects.create(
            titulo="Suma de arreglos",
            descripcion="Suma los elementos de una lista.",
            dificultad="FACIL",
            puntos=15,
            categoria=categoria,
        )

        response = self.client.get(reverse("home"))

        self.assertContains(response, "Suma de arreglos")
        self.assertContains(response, "15 pts")
        self.assertContains(response, "Fácil")


class ApiTests(APITestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser(
            username="admin",
            email="admin@example.com",
            password="test-password",
        )
        self.client.force_authenticate(user=self.admin)

    def test_category_and_challenge_endpoints_support_crud(self):
        category_response = self.client.post(
            "/api/categorias/",
            {"nombre": "Algoritmos", "descripcion": "Retos de algoritmos."},
            format="json",
        )

        self.assertEqual(category_response.status_code, 201)
        category_id = category_response.data["id"]

        challenge_response = self.client.post(
            "/api/retos/",
            {
                "titulo": "Suma de arreglos",
                "descripcion": "Suma los elementos de una lista.",
                "dificultad": "FACIL",
                "puntos": 15,
                "activo": True,
                "categoria": category_id,
            },
            format="json",
        )

        self.assertEqual(challenge_response.status_code, 201)
        self.assertEqual(challenge_response.data["categoria_nombre"], "Algoritmos")
        self.assertNotIn("respuesta_correcta", challenge_response.data)
        self.assertEqual(self.client.get("/api/retos/").status_code, 200)

    def test_submission_endpoint_exposes_challenge_title(self):
        category = Categoria.objects.create(nombre="Algoritmos")
        challenge = Reto.objects.create(
            titulo="Suma de arreglos",
            descripcion="Suma los elementos de una lista.",
            categoria=category,
        )

        response = self.client.post(
            "/api/envios/",
            {
                "reto": challenge.id,
                "usuario": "estudiante",
                "codigo_fuente": "print(sum([1, 2]))",
                "lenguaje": "python",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["reto_titulo"], "Suma de arreglos")

    def test_solved_challenge_endpoint_exposes_challenge_title(self):
        category = Categoria.objects.create(nombre="Puntajes")
        challenge = Reto.objects.create(
            titulo="Reto puntuado",
            descripcion="Comprueba el endpoint de retos resueltos.",
            categoria=category,
        )

        response = self.client.post(
            "/api/retos-resueltos/",
            {
                "reto": challenge.id,
                "usuario": "estudiante",
                "puntos_obtenidos": 10,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["reto_titulo"], "Reto puntuado")
        self.assertEqual(self.client.get("/api/retos-resueltos/").status_code, 200)

    def test_php_dashboard_can_read_public_data_and_authenticated_submissions(self):
        self.client.force_authenticate(user=None)
        for endpoint in ["/api/categorias/", "/api/retos/", "/api/retos-resueltos/"]:
            with self.subTest(endpoint=endpoint):
                self.assertEqual(self.client.get(endpoint).status_code, 200)

        credentials = b64encode(b"admin:test-password").decode("ascii")
        self.client.credentials(HTTP_AUTHORIZATION=f"Basic {credentials}")
        self.assertEqual(self.client.get("/api/envios/").status_code, 200)

    def test_challenge_api_requires_admin_to_prevent_answer_and_score_tampering(self):
        self.client.force_authenticate(user=None)

        self.assertEqual(self.client.get("/api/retos/").status_code, 200)
        response = self.client.post(
            "/api/retos/",
            {"titulo": "Trampa", "descripcion": "No debería poder crearlo."},
            format="json",
        )

        self.assertEqual(response.status_code, 403)


class CRUDPageTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser(
            username="crud-admin",
            email="crud-admin@example.com",
            password="test-password",
        )
        self.category = Categoria.objects.create(
            nombre="CRUD fundamentos",
            descripcion="Categoría de pruebas CRUD.",
        )
        self.challenge = Reto.objects.create(
            titulo="Reto CRUD",
            descripcion="Reto para probar los formularios.",
            puntos=10,
            categoria=self.category,
            respuesta_correcta="10",
        )
        self.client.force_login(self.admin)

    def test_session_login_logout_groups_and_api_docs(self):
        self.client.logout()
        login_page = self.client.get(reverse("login"))
        self.assertEqual(login_page.status_code, 200)
        self.assertContains(login_page, "Qué bueno verte de nuevo")
        self.assertContains(login_page, 'class="auth-layout"')

        login_response = self.client.post(
            reverse("login"),
            {"username": "crud-admin", "password": "test-password"},
        )
        self.assertRedirects(login_response, reverse("home"))

        self.assertEqual(self.client.post(reverse("logout")).status_code, 302)
        regular_user = get_user_model().objects.create_user(
            username="docs-viewer",
            password="test-password",
        )
        self.client.force_login(regular_user)
        self.assertEqual(self.client.get(reverse("admin-swagger")).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin-redoc")).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin-swagger-json")).status_code, 403)
        self.assertEqual(self.client.get(reverse("gestion-swagger")).status_code, 403)
        self.assertEqual(self.client.get(reverse("gestion-redoc")).status_code, 403)
        self.assertEqual(self.client.get(reverse("gestion-openapi-json")).status_code, 403)
        self.assertEqual(self.client.get("/swagger/").status_code, 404)
        self.assertEqual(self.client.get("/redoc/").status_code, 404)
        self.client.force_login(self.admin)
        swagger_response = self.client.get(reverse("gestion-swagger"))
        self.assertEqual(swagger_response.status_code, 200)
        self.assertContains(swagger_response, "/gestion/openapi.json")
        self.assertEqual(self.client.get(reverse("gestion-redoc")).status_code, 200)
        schema_response = self.client.get(reverse("gestion-openapi-json"))
        self.assertEqual(schema_response.status_code, 200)
        self.assertContains(schema_response, "basePath: /api")
        for api_path in (
            "/categorias/",
            "/retos/",
            "/retos-resueltos/",
            "/envios/",
        ):
            with self.subTest(api_path=api_path):
                self.assertContains(schema_response, api_path)
        self.assertEqual(self.client.get(reverse("admin-swagger")).status_code, 200)
        admin_home = self.client.get(reverse("admin:index"))
        self.assertContains(admin_home, "Documentación API")
        self.assertContains(admin_home, reverse("gestion-swagger"))
        self.assertContains(admin_home, reverse("gestion-redoc"))
        self.assertContains(admin_home, reverse("gestion-openapi-json"))
        self.assertTrue(Group.objects.filter(name="Gestores").exists())
        self.assertTrue(Group.objects.filter(name="Participantes").exists())

        management_page = self.client.get(reverse("gestion-categoria-list"))
        self.assertEqual(management_page.status_code, 200)
        self.assertContains(management_page, reverse("gestion-swagger"))
        self.assertContains(management_page, reverse("gestion-redoc"))
        self.assertContains(management_page, reverse("gestion-openapi-json"))

        manager = get_user_model().objects.create_user(username="group-manager")
        manager.groups.add(Group.objects.get(name="Gestores"))
        self.client.force_login(manager)
        manager_page = self.client.get(reverse("gestion-categoria-list"))
        self.assertEqual(manager_page.status_code, 200)
        self.assertNotContains(manager_page, reverse("gestion-swagger"))
        self.assertNotContains(manager_page, reverse("gestion-redoc"))
        self.assertNotContains(manager_page, reverse("gestion-openapi-json"))

    def test_all_entities_require_login_and_model_permissions(self):
        self.client.logout()
        login_response = self.client.get(reverse("gestion-categoria-list"))
        self.assertRedirects(
            login_response,
            f"{reverse('login')}?next={reverse('gestion-categoria-list')}",
        )
        regular_user = get_user_model().objects.create_user(
            username="regular-user",
            password="test-password",
        )
        self.client.force_login(regular_user)
        self.assertEqual(self.client.get(reverse("gestion-categoria-list")).status_code, 403)
        self.client.force_login(self.admin)

        solved = RetoResuelto.objects.create(
            usuario="participante",
            reto=self.challenge,
            puntos_obtenidos=10,
        )
        submission = Envio.objects.create(
            reto=self.challenge,
            usuario="participante",
            codigo_fuente="print(10)",
        )
        records = [
            ("gestion-categoria", self.category),
            ("gestion-reto", self.challenge),
            ("gestion-reto-resuelto", solved),
            ("gestion-envio", submission),
        ]

        for prefix, record in records:
            with self.subTest(entity=prefix):
                urls = [
                    reverse(f"{prefix}-list"),
                    reverse(f"{prefix}-detail", args=[record.pk]),
                    reverse(f"{prefix}-create"),
                    reverse(f"{prefix}-update", args=[record.pk]),
                    reverse(f"{prefix}-delete", args=[record.pk]),
                ]
                for url in urls:
                    self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_management_dashboard_respects_login_and_shows_permitted_links(self):
        self.client.logout()
        login_response = self.client.get(reverse("gestion-inicio"))
        self.assertRedirects(
            login_response,
            f"{reverse('login')}?next={reverse('gestion-inicio')}",
        )

        self.client.force_login(self.admin)
        dashboard = self.client.get(reverse("gestion-inicio"))
        self.assertEqual(dashboard.status_code, 200)
        for route_name in (
            "gestion-categoria-list",
            "gestion-reto-list",
            "gestion-reto-resuelto-list",
            "gestion-envio-list",
            "gestion-swagger",
            "gestion-redoc",
            "gestion-openapi-json",
        ):
            with self.subTest(route_name=route_name):
                self.assertContains(dashboard, reverse(route_name))

        no_slash_response = self.client.get("/gestion")
        self.assertEqual(no_slash_response.status_code, 301)
        self.assertEqual(no_slash_response.headers["Location"], reverse("gestion-inicio"))

        manager = get_user_model().objects.create_user(username="dashboard-manager")
        manager.groups.add(Group.objects.get(name="Gestores"))
        self.client.force_login(manager)
        manager_dashboard = self.client.get(reverse("gestion-inicio"))
        self.assertEqual(manager_dashboard.status_code, 200)
        self.assertContains(manager_dashboard, reverse("gestion-categoria-list"))
        self.assertNotContains(manager_dashboard, reverse("gestion-swagger"))

    def test_model_forms_create_update_and_confirm_deletion_for_every_entity(self):
        category_data = {
            "nombre": "Categoría nueva",
            "descripcion": "Descripción inicial.",
        }
        reto_data = {
            "titulo": "Reto nuevo",
            "descripcion": "Descripción inicial.",
            "dificultad": "FACIL",
            "puntos": 15,
            "activo": "on",
            "categoria": self.category.pk,
            "respuesta_correcta": "15",
        }
        solved_data = {
            "usuario": "participante nuevo",
            "reto": self.challenge.pk,
            "puntos_obtenidos": 15,
        }
        envio_data = {
            "reto": self.challenge.pk,
            "usuario": "participante nuevo",
            "codigo_fuente": "print(15)",
            "lenguaje": "python",
            "estado": "PENDIENTE",
        }
        cases = [
            ("gestion-reto-resuelto", RetoResuelto, solved_data, "usuario", "participante actualizado"),
            ("gestion-envio", Envio, envio_data, "usuario", "participante actualizado"),
            ("gestion-reto", Reto, reto_data, "titulo", "Reto actualizado"),
            ("gestion-categoria", Categoria, category_data, "nombre", "Categoría actualizada"),
        ]

        for prefix, model, initial_data, changed_field, changed_value in cases:
            with self.subTest(entity=prefix):
                created = self.client.post(reverse(f"{prefix}-create"), initial_data)
                self.assertEqual(created.status_code, 302, created.content.decode())
                record = model.objects.order_by("-pk").first()
                detail_url = reverse(f"{prefix}-detail", args=[record.pk])
                self.assertRedirects(created, detail_url)

                changed_data = {**initial_data, changed_field: changed_value}
                updated = self.client.post(
                    reverse(f"{prefix}-update", args=[record.pk]),
                    changed_data,
                )
                self.assertRedirects(updated, detail_url)
                record.refresh_from_db()
                self.assertEqual(getattr(record, changed_field), changed_value)

                delete_url = reverse(f"{prefix}-delete", args=[record.pk])
                self.assertContains(self.client.get(delete_url), "CONFIRMAR ELIMINACIÓN")
                deleted = self.client.post(delete_url)
                self.assertRedirects(deleted, reverse(f"{prefix}-list"))
                self.assertFalse(model.objects.filter(pk=record.pk).exists())


class PracticePageTests(TestCase):
    def setUp(self):
        self.category = Categoria.objects.create(nombre="Fundamentos")
        self.challenge = Reto.objects.create(
            titulo="Suma de prueba",
            descripcion="¿Cuánto es 2 + 3?",
            puntos=10,
            categoria=self.category,
            respuesta_correcta="5",
        )
        self.participant_group, _ = Group.objects.get_or_create(name="Participantes")
        self.participant = get_user_model().objects.create_user(
            username="Ricardo",
            password="participant-password",
        )
        self.participant.groups.add(self.participant_group)
        self.client.force_login(self.participant)

    def test_only_authenticated_participants_can_open_practice_pages(self):
        self.client.logout()
        game_url = reverse("jugar")
        challenge_url = reverse("detalle_reto", args=[self.challenge.id])
        existing_submissions = Envio.objects.count()

        self.assertRedirects(
            self.client.get(game_url),
            f"{reverse('login')}?next={game_url}",
        )
        self.assertRedirects(
            self.client.get(challenge_url),
            f"{reverse('login')}?next={challenge_url}",
        )
        response = self.client.post(
            reverse("resolver_reto", args=[self.challenge.id]),
            {"usuario": "Ricardo", "codigo_fuente": "print(2 + 3)"},
        )
        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('resolver_reto', args=[self.challenge.id])}",
        )
        self.assertEqual(Envio.objects.count(), existing_submissions)

    def test_participant_can_solve_but_cannot_manage_challenges(self):
        self.assertFalse(self.participant.is_staff)
        self.assertFalse(self.participant.is_superuser)
        self.assertEqual(self.participant.get_all_permissions(), set())
        self.assertEqual(
            self.client.get(reverse("gestion-categoria-list")).status_code,
            403,
        )
        self.assertEqual(self.client.get(reverse("jugar")).status_code, 200)

    def test_non_participant_cannot_use_practice_pages(self):
        manager = get_user_model().objects.create_user(
            username="manager-without-participant-role",
            password="manager-password",
        )
        manager.groups.add(Group.objects.get(name="Gestores"))
        self.client.force_login(manager)

        self.assertEqual(self.client.get(reverse("jugar")).status_code, 403)
        self.assertEqual(
            self.client.get(reverse("detalle_reto", args=[self.challenge.id])).status_code,
            403,
        )

    def test_correct_answer_awards_points_once(self):
        url = reverse("resolver_reto", args=[self.challenge.id])
        codigo = "print(2 + 3)"
        response = self.client.post(url, {"usuario": "SomeoneElse", "codigo_fuente": codigo})

        self.assertRedirects(
            response,
            reverse("detalle_reto", args=[self.challenge.id]),
            fetch_redirect_response=False,
        )
        resolucion = RetoResuelto.objects.get(usuario="ricardo", reto=self.challenge)
        self.assertEqual(resolucion.puntos_obtenidos, 10)
        envio = Envio.objects.get(reto=self.challenge)
        self.assertEqual(envio.estado, "ACEPTADO")
        self.assertEqual(envio.usuario, "Ricardo")
        self.assertEqual(envio.codigo_fuente, codigo)

        self.client.post(url, {"usuario": "SomeoneElse", "codigo_fuente": codigo})

        self.assertEqual(RetoResuelto.objects.filter(usuario="ricardo", reto=self.challenge).count(), 1)
        self.assertEqual(Envio.objects.filter(reto=self.challenge).count(), 2)

    def test_wrong_answer_does_not_award_points(self):
        response = self.client.post(
            reverse("resolver_reto", args=[self.challenge.id]),
            {"usuario": "Ricardo", "codigo_fuente": "print(2 + 2)"},
        )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(
            RetoResuelto.objects.filter(usuario="ricardo", reto=self.challenge).exists()
        )
        self.assertEqual(Envio.objects.get(reto=self.challenge).estado, "RECHAZADO")

    def test_home_and_challenge_selection_link_to_separate_solver_page(self):
        home = self.client.get(reverse("home"))
        self.assertContains(home, reverse("detalle_reto", args=[self.challenge.id]))

        selection = self.client.get(reverse("jugar"))
        self.assertContains(selection, reverse("detalle_reto", args=[self.challenge.id]))
        self.assertContains(selection, "Resolver reto")

        solver = self.client.get(reverse("detalle_reto", args=[self.challenge.id]))
        self.assertContains(solver, "Tu solución en Python")
        self.assertContains(solver, "Ejecutar y comprobar")

    def test_play_page_shows_saved_scoreboard_and_difficulty_groups(self):
        RetoResuelto.objects.create(
            usuario="ricardo",
            reto=self.challenge,
            puntos_obtenidos=self.challenge.puntos,
        )

        response = self.client.get(reverse("jugar"), {"usuario": "SomeoneElse"})

        self.assertContains(response, "Suma de prueba")
        self.assertContains(response, "Jugando como Ricardo")
        self.assertContains(response, "10 pts")
        self.assertContains(response, "Reto completado")
        self.assertContains(response, "Fáciles")
        self.assertContains(response, "Medios")
        self.assertContains(response, "Difíciles")
        self.assertContains(response, "Registro de participantes")

    def test_participant_register_includes_unsolved_attempts_and_aggregates_name_case(self):
        other_challenge = Reto.objects.create(
            titulo="Otro reto",
            descripcion="Segundo ejercicio",
            puntos=15,
            categoria=self.category,
            respuesta_correcta="15",
        )
        Envio.objects.create(
            reto=self.challenge,
            usuario="Ana",
            codigo_fuente="print(0)",
            estado="RECHAZADO",
        )
        Envio.objects.create(
            reto=other_challenge,
            usuario="ANA",
            codigo_fuente="print(15)",
            estado="ACEPTADO",
        )
        RetoResuelto.objects.create(
            usuario="ana",
            reto=other_challenge,
            puntos_obtenidos=15,
        )
        Envio.objects.create(
            reto=self.challenge,
            usuario="Bruno",
            codigo_fuente="print(0)",
            estado="RECHAZADO",
        )

        response = self.client.get(reverse("jugar"))
        registros = response.context["registro_participantes"]
        ana = next(participante for participante in registros if participante["usuario"] == "ANA")
        bruno = next(participante for participante in registros if participante["usuario"] == "Bruno")

        self.assertGreaterEqual(len(registros), 2)
        self.assertEqual(ana["ejercicios"], 1)
        self.assertEqual(ana["puntos"], 15)
        self.assertIsNotNone(ana["ultima_actividad"])
        self.assertEqual(bruno["ejercicios"], 0)
        self.assertEqual(bruno["puntos"], 0)
        self.assertContains(response, "Registro de participantes")
        self.assertContains(response, "Última actividad (UTC)")

    def test_admin_participant_register_requires_admin_access(self):
        register_url = reverse("admin:registro_participantes")
        self.assertRedirects(
            self.client.get(register_url),
            f"{reverse('admin:login')}?next={register_url}",
        )

    def test_admin_participant_register_displays_aggregated_data(self):
        Envio.objects.create(
            reto=self.challenge,
            usuario="AdminViewUser",
            codigo_fuente="print(2 + 3)",
            estado="ACEPTADO",
        )
        RetoResuelto.objects.create(
            usuario="adminviewuser",
            reto=self.challenge,
            puntos_obtenidos=10,
        )
        admin_user = get_user_model().objects.create_superuser(
            username="site-admin",
            email="admin@example.com",
            password="test-password",
        )
        self.client.force_login(admin_user)

        changelist = self.client.get(reverse("admin:retos_retoresuelto_changelist"))
        self.assertContains(changelist, reverse("admin:registro_participantes"))

        response = self.client.get(reverse("admin:registro_participantes"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "AdminViewUser")
        self.assertContains(response, "10 pts")
        self.assertContains(response, "Ejercicios resueltos")

    def test_participant_register_admin_permission_is_required(self):
        model_admin = RetoResueltoAdmin(RetoResuelto, AdminSite())
        non_staff_user = get_user_model().objects.create_user(
            username="regular-user",
            password="test-password",
        )
        request = type("Request", (), {"user": non_staff_user})()

        with self.assertRaises(PermissionDenied):
            model_admin.registro_participantes_view(request)

    def test_restricted_validator_supports_basic_python_and_rejects_imports(self):
        url = reverse("resolver_reto", args=[self.challenge.id])
        respuesta = self.client.post(
            url,
            {
                "usuario": "Ricardo",
                "codigo_fuente": "n = 5\nif n == 5:\n    print(len('python') - 1)",
            },
        )

        self.assertEqual(respuesta.status_code, 302)
        self.assertTrue(RetoResuelto.objects.filter(reto=self.challenge).exists())

        RetoResuelto.objects.all().delete()
        respuesta = self.client.post(
            url,
            {"usuario": "Ricardo", "codigo_fuente": "import os\nprint(5)"},
        )

        self.assertEqual(respuesta.status_code, 302)
        self.assertFalse(RetoResuelto.objects.exists())
        self.assertEqual(Envio.objects.filter(reto=self.challenge).count(), 2)

    def test_restricted_validator_handles_a_bounded_for_loop(self):
        salida = ejecutar_codigo_restringido(
            "total = 0\nfor numero in range(1, 5):\n    total += numero\nprint(total)"
        )

        self.assertEqual(salida, "10")


class SeededChallengeTests(TestCase):
    def setUp(self):
        participant_group, _ = Group.objects.get_or_create(name="Participantes")
        participant = get_user_model().objects.create_user(
            username="alumna",
            password="participant-password",
        )
        participant.groups.add(participant_group)
        self.client.force_login(participant)

    def test_play_page_lists_twelve_challenges_across_difficulties(self):
        response = self.client.get(reverse("jugar"))

        self.assertEqual(response.context["total_retos"], 12)
        self.assertEqual(response.context["retos_por_dificultad"][0]["retos"].count(), 4)
        self.assertEqual(response.context["retos_por_dificultad"][1]["retos"].count(), 4)
        self.assertEqual(response.context["retos_por_dificultad"][2]["retos"].count(), 4)

    def test_all_twelve_challenges_have_a_valid_python_solution(self):
        solutions = {
            "Suma de dos números": "print(7 + 5)",
            "Condicional par o impar": (
                "numero = 8\n"
                "if numero % 2 == 0:\n"
                "    print(True)\n"
                "else:\n"
                "    print(False)"
            ),
            "Contar caracteres": 'palabra = "python"\nprint(len(palabra))',
            "Área de un rectángulo": "base = 4\naltura = 3\nprint(base * altura)",
            "Suma acumulada": (
                "total = 0\n"
                "for numero in range(1, 6):\n"
                "    total += numero\n"
                "print(total)"
            ),
            "Factorial de cinco": (
                "resultado = 1\n"
                "for numero in range(1, 6):\n"
                "    resultado *= numero\n"
                "print(resultado)"
            ),
            "FizzBuzz del uno al cinco": (
                "for numero in range(1, 6):\n"
                "    if numero % 3 == 0:\n"
                '        print("Fizz")\n'
                "    elif numero % 5 == 0:\n"
                '        print("Buzz")\n'
                "    else:\n"
                "        print(numero)"
            ),
            "Mayor de una lista": "print(max([4, 9, 2, 7]))",
            "Suma de números pares": (
                "total = 0\n"
                "for numero in range(1, 11):\n"
                "    if numero % 2 == 0:\n"
                "        total += numero\n"
                "print(total)"
            ),
            "Comprobar si un número es primo": (
                "numero = 7\n"
                "es_primo = True\n"
                "for divisor in range(2, numero):\n"
                "    if numero % divisor == 0:\n"
                "        es_primo = False\n"
                "print(es_primo)"
            ),
            "Secuencia de Fibonacci": (
                "anterior = 0\n"
                "actual = 1\n"
                "for paso in range(6):\n"
                "    siguiente = anterior + actual\n"
                "    anterior = actual\n"
                "    actual = siguiente\n"
                "print(anterior)"
            ),
            "Tabla del siete": (
                "for numero in range(1, 11):\n"
                "    print(7 * numero)"
            ),
        }

        self.assertEqual(Reto.objects.count(), 12)
        for reto in Reto.objects.all():
            with self.subTest(reto=reto.titulo):
                salida = ejecutar_codigo_restringido(solutions[reto.titulo])
                self.assertEqual(
                    " ".join(salida.casefold().split()),
                    " ".join(reto.respuesta_correcta.casefold().split()),
                )

    def test_seeded_challenges_are_accepted_and_persist_attempts_and_points(self):
        reto = Reto.objects.get(titulo="Tabla del siete")

        response = self.client.post(
            reverse("resolver_reto", args=[reto.id]),
            {
                "usuario": "SomeoneElse",
                "codigo_fuente": (
                    "for numero in range(1, 11):\n"
                    "    print(7 * numero)"
                ),
            },
        )

        self.assertEqual(response.status_code, 302)
        envio = Envio.objects.get(reto=reto, usuario="alumna")
        self.assertEqual(envio.estado, "ACEPTADO")
        self.assertIn("print(7 * numero)", envio.codigo_fuente)
        resolucion = RetoResuelto.objects.get(reto=reto, usuario="alumna")
        self.assertEqual(resolucion.puntos_obtenidos, reto.puntos)


class DemoCRUDDataTests(TestCase):
    def setUp(self):
        participant_group, _ = Group.objects.get_or_create(name="Participantes")
        participant = get_user_model().objects.create_user(
            username="demo-participant",
            password="participant-password",
        )
        participant.groups.add(participant_group)
        self.client.force_login(participant)

    def test_demo_categories_submissions_and_resolutions_are_seeded(self):
        self.assertTrue(Categoria.objects.filter(nombre="Estructuras de datos").exists())
        self.assertTrue(Categoria.objects.filter(nombre="Matemática y lógica").exists())
        self.assertEqual(
            Envio.objects.filter(
                usuario__in=[
                    "Ana Rivas",
                    "Bruno Torres",
                    "Camila Ortiz",
                    "Diego Fuentes",
                    "Elena Mora",
                ]
            ).count(),
            5,
        )
        self.assertEqual(
            RetoResuelto.objects.filter(
                usuario__in=["ana rivas", "bruno torres", "camila ortiz"]
            ).count(),
            3,
        )

    def test_extended_demo_activity_populates_the_public_participant_register(self):
        self.assertEqual(Envio.objects.count(), 13)
        self.assertEqual(RetoResuelto.objects.count(), 8)

        response = self.client.get(reverse("jugar"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["registro_participantes"]), 13)
        self.assertContains(response, "Felipe Reyes")
        self.assertContains(response, "María Paz")

    def test_management_lists_show_details_for_demo_records(self):
        admin = get_user_model().objects.create_superuser(
            username="demo-list-admin",
            email="demo-list-admin@example.com",
            password="test-password",
        )
        self.client.force_login(admin)

        pages = [
            (
                "gestion-categoria-list",
                ["Descripción", "Estructuras de datos"],
            ),
            (
                "gestion-reto-resuelto-list",
                ["Participante", "Puntos", "ana rivas"],
            ),
            (
                "gestion-envio-list",
                ["Lenguaje", "Estado", "Ana Rivas", "RECHAZADO", "PENDIENTE"],
            ),
        ]
        for route_name, visible_content in pages:
            with self.subTest(route=route_name):
                response = self.client.get(reverse(route_name))
                self.assertEqual(response.status_code, 200)
                for content in visible_content:
                    self.assertContains(response, content)
