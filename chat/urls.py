from django.urls import path
from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path("api/preguntar/", views.preguntar_ia, name="preguntar_ia"),
    path("api/limpiar/", views.limpiar_memoria, name="limpiar_memoria"),
    path("api/calendario/", views.api_calendario, name="api_calendario"),
    path("api/notas/", views.api_notas, name="api_notas"),
]