import logging

import suapy
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import BaseBackend, ModelBackend
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from .models import Perfil, conta_suspensa

logger = logging.getLogger(__name__)

ERRO_IDADE = 'O BoraJunto é para estudantes a partir de 18 anos.'
ERRO_VINCULO = 'Sua matrícula não tem vínculo de aluno ativo no SUAP.'
ERRO_SUAP = 'Não foi possível falar com o SUAP agora. Tente novamente em alguns minutos.'


def menor_de_idade(usuario):
    perfil = getattr(usuario, 'perfil', None)
    return perfil is not None and perfil.maior_de_idade is False


def motivo_bloqueio(usuario):
    if not usuario.is_active:
        return 'Sua conta foi suspensa pela moderação. Procure a administração do BoraJunto para revisar o acesso.'
    if usuario.is_staff or usuario.is_superuser:
        return 'Conta administrativa. Use o painel de administração para entrar.'
    if conta_suspensa(usuario):
        fim = timezone.localtime(usuario.perfil.suspensa_ate)
        return f'Sua conta está suspensa até {fim:%d/%m/%Y às %H:%M}.'


class SuapBackend(BaseBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        if not username or not password:
            return None
        try:
            perfil_suap = suapy.autenticar(
                username.strip(), password, url_base=settings.SUAP_URL)
        except suapy.SuapAuthError:
            return None
        except suapy.SuapError:
            logger.warning('Falha ao acessar o SUAP durante o login.', exc_info=True)
            self._registrar_erro(request, ERRO_SUAP)
            return None
        return self.validar_perfil(request, perfil_suap)

    def validar_perfil(self, request, perfil_suap):
        if perfil_suap.maior_de_idade is False:
            self._bloquear_menor(perfil_suap.matricula)
            if request is not None:
                request.meses_ate_18 = perfil_suap.meses_ate_18
            self._registrar_erro(request, ERRO_IDADE)
            return None
        if not perfil_suap.aluno_ativo:
            self._registrar_erro(request, ERRO_VINCULO)
            return None
        return self._sincronizar(request, perfil_suap)

    def get_user(self, user_id):
        User = get_user_model()
        try:
            usuario = User.objects.select_related('perfil').get(pk=user_id)
        except User.DoesNotExist:
            return None
        if conta_suspensa(usuario) or menor_de_idade(usuario):
            return None
        return usuario

    @staticmethod
    @transaction.atomic
    def _bloquear_menor(matricula):
        from caronas.models import cancelar_compromissos

        perfil = Perfil.objects.select_related('usuario').filter(usuario__username=matricula).first()
        if perfil is None or perfil.maior_de_idade is False:
            return
        perfil.maior_de_idade = False
        perfil.save(update_fields=['maior_de_idade'])
        cancelar_compromissos(perfil.usuario, 'Conta desativada', 'porque a conta foi desativada')

    @staticmethod
    def _registrar_erro(request, mensagem):
        if request is not None:
            request.erro_suap = mensagem

    @transaction.atomic
    def _sincronizar(self, request, perfil_suap):
        User = get_user_model()
        user, criado = User.objects.get_or_create(username=perfil_suap.matricula)
        if not criado and (motivo := motivo_bloqueio(user)):
            self._registrar_erro(request, motivo)
            return None
        if criado:
            user.set_unusable_password()
        nome, _, sobrenome = perfil_suap.nome.partition(' ')
        user.first_name = nome[:150]
        user.last_name = sobrenome[:150]
        user.email = perfil_suap.email
        user.save()
        Perfil.objects.update_or_create(
            usuario=user,
            defaults={
                'matricula': perfil_suap.matricula,
                'curso': perfil_suap.vinculo_aluno_ativo.curso or '',
                'campus': perfil_suap.campus,
                'foto_url': perfil_suap.foto,
                'maior_de_idade': perfil_suap.maior_de_idade,
            },
        )
        return user


class AdminBackend(ModelBackend):
    """Login por senha só no Django Admin; estudantes entram apenas pelo SUAP."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if request is None or not request.path.startswith(reverse('admin:index')):
            return None
        return super().authenticate(request, username=username, password=password, **kwargs)
