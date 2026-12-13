from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.core.exceptions import ImproperlyConfigured
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from suapy import SuapAuthError, SuapError
from suapy.web import OAuthWeb

from .backends import ERRO_VINCULO, SuapBackend


def registrar_aceite(usuario):
    perfil = usuario.perfil
    perfil.termos_aceitos_em = timezone.now()
    perfil.save(update_fields=['termos_aceitos_em'])


def configurado():
    return bool(settings.SUAP_CLIENT_ID and settings.SUAP_CLIENT_SECRET)


def _fluxo(request):
    if settings.SESSION_ENGINE == 'django.contrib.sessions.backends.signed_cookies':
        raise ImproperlyConfigured('O login SUAP exige sessões no servidor.')
    return OAuthWeb(
        client_id=settings.SUAP_CLIENT_ID,
        client_secret=settings.SUAP_CLIENT_SECRET,
        redirect_uri=settings.SUAP_REDIRECT_URI or request.build_absolute_uri(
            reverse('contas:retorno')),
        url_base=settings.SUAP_URL,
    )


def iniciar(request, destino):
    # A tentativa e o destino validado pelo LoginView são consumidos juntos.
    tentativa = {'destino': destino}
    request.session.pop('oauth', None)
    try:
        url = _fluxo(request).iniciar(tentativa)
    except ValueError:
        return _alternativa(request, destino)
    request.session['oauth'] = tentativa
    return redirect(url)


def _alternativa(request, destino):
    messages.error(request, 'Falha na autorização pelo SUAP. Tente a entrada alternativa.')
    return redirect(reverse('contas:entrar') + '?' + urlencode({
        'next': destino, 'alternativa': 1,
    }))


@never_cache
@require_GET
def retorno(request):
    tentativa = request.session.pop('oauth', {})
    if request.user.is_authenticated:
        return redirect('contas:inicio')
    destino = tentativa.get('destino', '/')
    entrada = reverse('contas:entrar') + '?' + urlencode({'next': destino})
    if not configurado():
        return _alternativa(request, destino)
    try:
        perfil = _fluxo(request).concluir(tentativa, request.GET)
    except SuapAuthError:
        if request.GET.get('error') == 'access_denied':
            messages.info(request, 'Autorização cancelada. Você continua fora da conta.')
            return redirect(entrada)
        if request.GET.get('error'):
            return _alternativa(request, destino)
        messages.error(request, 'Autorização inválida ou expirada. Comece novamente.')
        return redirect('contas:entrar')
    except (SuapError, ValueError):
        return _alternativa(request, destino)

    usuario = SuapBackend().validar_perfil(request, perfil)
    if not usuario or not usuario.is_active:
        messages.error(request, ERRO_VINCULO)
        return redirect(entrada)
    registrar_aceite(usuario)
    login(request, usuario, backend='contas.backends.SuapBackend')
    return redirect(destino)
