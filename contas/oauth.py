import base64
import hashlib
import secrets
import time
from urllib.parse import urlencode

import suapy
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .backends import ERRO_VINCULO, SuapBackend


def registrar_aceite(usuario):
    perfil = usuario.perfil
    perfil.termos_aceitos_em = timezone.now()
    perfil.save(update_fields=['termos_aceitos_em'])


def configurado():
    return bool(settings.SUAP_CLIENT_ID and settings.SUAP_CLIENT_SECRET)


def iniciar(request, destino):
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode()).digest()
    state = secrets.token_urlsafe(32)
    retorno = request.build_absolute_uri(reverse('contas:retorno'))
    request.session['oauth'] = {
        'state': state,
        'verifier': verifier,
        'expira': time.time() + 600,
        'destino': destino,
        'retorno': retorno,
    }
    with suapy.Suap(settings.SUAP_URL) as cliente:
        return redirect(cliente.url_autorizacao(
            client_id=settings.SUAP_CLIENT_ID,
            redirect_uri=retorno,
            state=state,
            code_challenge=base64.urlsafe_b64encode(digest).decode().rstrip('='),
        ))


@never_cache
@require_GET
def retorno(request):
    tentativa = request.session.pop('oauth', None)
    if request.user.is_authenticated:
        return redirect('contas:inicio')
    if (not tentativa or tentativa['expira'] < time.time()
            or not constant_time_compare(tentativa['state'], request.GET.get('state', ''))):
        messages.error(request, 'Autorização inválida ou expirada. Comece novamente.')
        return redirect('contas:entrar')

    destino = tentativa['destino']
    entrada = reverse('contas:entrar') + '?' + urlencode({'next': destino})
    if request.GET.get('error') == 'access_denied':
        messages.info(request, 'Autorização cancelada. Você continua fora da conta.')
        return redirect(entrada)

    codigo = request.GET.get('code')
    if codigo and configurado() and 'error' not in request.GET:
        try:
            with suapy.Suap(settings.SUAP_URL) as cliente:
                cliente.login_oauth(
                    code=codigo,
                    client_id=settings.SUAP_CLIENT_ID,
                    client_secret=settings.SUAP_CLIENT_SECRET,
                    redirect_uri=tentativa['retorno'],
                    code_verifier=tentativa['verifier'],
                )
                perfil = cliente.obter_perfil()
        except suapy.SuapError:
            pass
        else:
            usuario = SuapBackend().validar_perfil(request, perfil)
            if not usuario or not usuario.is_active:
                messages.error(request, ERRO_VINCULO)
                return redirect(entrada)
            registrar_aceite(usuario)
            login(request, usuario, backend='contas.backends.SuapBackend')
            return redirect(destino)

    messages.error(request, 'Falha na autorização pelo SUAP. Tente a entrada alternativa.')
    return redirect(entrada + '&alternativa=1')
