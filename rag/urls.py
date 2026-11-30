from django.urls import path
from . import views

app_name = 'rag'

urlpatterns = [
    path('', views.index, name='index'),
    path('consultar/', views.consultar_api, name='consultar'),
    path('reindexar/', views.reindexar_api, name='reindexar'),
]
