"""
URL configuration for borajunto project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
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
from django.urls import include, path

from chat import views as chat
from notificacoes.cron import lembretes

urlpatterns = [
    path("chat/<int:pk>/", chat.conversa, name="chat"),
    path("chat/avisos/", chat.avisos, name="chat_avisos"),
    path("interno/lembretes/", lembretes, name="cron_lembretes"),
    path("admin/", admin.site.urls),
    path("", include("contas.urls")),
    path("caronas/", include("caronas.urls")),
    path("notificacoes/", include("notificacoes.urls")),
    path("avaliacoes/", include("avaliacoes.urls")),
    path("", include("pwa.urls")),
    path("webpush/", include("webpush.urls")),
    path("denuncias/", include("denuncias.urls")),
]
