"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from django.contrib.auth import views as auth_views
from drf_yasg import openapi
from drf_yasg.views import get_schema_view
from rest_framework import permissions

schema_view = get_schema_view(
    openapi.Info(
        title="API Plataforma de Retos",
        default_version="v1",
        description="API REST de la plataforma de retos de programación",
    ),
    public=True,
    permission_classes=[permissions.IsAdminUser],
)

urlpatterns = [
    path("gestion/swagger/", schema_view.with_ui("swagger", cache_timeout=0), name="gestion-swagger"),
    path("gestion/redoc/", schema_view.with_ui("redoc", cache_timeout=0), name="gestion-redoc"),
    path("gestion/openapi.json", schema_view.without_ui(cache_timeout=0), name="gestion-openapi-json"),
    path("admin/swagger/", schema_view.with_ui("swagger", cache_timeout=0), name="admin-swagger"),
    path("admin/redoc/", schema_view.with_ui("redoc", cache_timeout=0), name="admin-redoc"),
    path("admin/swagger.json", schema_view.without_ui(cache_timeout=0), name="admin-swagger-json"),
    path("admin/", admin.site.urls),
    path("login/", auth_views.LoginView.as_view(template_name="retos/login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(next_page="home"), name="logout"),
    path("", include("retos.urls")),
]

handler404 = "retos.views.pagina_error_404"