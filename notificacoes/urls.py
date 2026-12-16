from django.urls import path

from . import views

app_name = 'notificacoes'

urlpatterns = [
    path('', views.lista, name='lista'),
    path('alteracao/', views.alteracao_pendente, name='alteracao_pendente'),
    path('alteracao/<int:carona>/ciente/', views.ciente, name='ciente'),
]
