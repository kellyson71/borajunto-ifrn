from django.contrib import admin

from .models import Perfil


@admin.register(Perfil)
class PerfilAdmin(admin.ModelAdmin):
    list_display = ('matricula', 'usuario', 'curso', 'campus', 'receber_lembretes', 'suspensa_ate', 'atualizado_em')
    search_fields = ('matricula', 'usuario__first_name', 'usuario__last_name', 'usuario__email')
    readonly_fields = ('usuario', 'matricula', 'curso', 'campus', 'foto_url', 'atualizado_em')
