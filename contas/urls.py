from django.contrib.auth import views as auth_views
from django.urls import path
from django.views.generic import TemplateView

from . import oauth, views

app_name = 'contas'

urlpatterns = [
    path('', views.inicio, name='inicio'),
    path('perfil/', views.perfil, name='perfil'),
    path('perfil/editar/', views.editar_perfil, name='editar_perfil'),
    path('perfil/foto/<int:usuario_id>/', views.foto, name='foto'),
    path('perfil/<int:pk>/', views.perfil_publico, name='perfil_publico'),
    path('entrar/', views.EntrarView.as_view(), name='entrar'),
    path('entrar/suap/retorno/', oauth.retorno, name='retorno'),
    path('termos/', TemplateView.as_view(template_name='contas/termos.html'), name='termos'),
    path('sair/', auth_views.LogoutView.as_view(), name='sair'),
]
