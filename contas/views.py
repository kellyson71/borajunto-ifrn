from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from suapy import SuapError
from suapy.web import OAuthWeb

from avaliacoes.models import Avaliacao
from caronas.forms import BuscaForm
from caronas.models import Carona, Reserva, caronas_concluidas
from caronas.views import configuracao_do_mapa
from notificacoes.lembretes import enviar_lembretes

from .backends import SuapBackend
from .forms import EditarPerfilForm, EntrarForm
from .models import Perfil


class EntrarView(auth_views.LoginView):
    form_class = EntrarForm
    template_name = 'contas/entrar.html'
    redirect_authenticated_user = True

    def usar_oauth(self):
        configurado = bool(settings.SUAP_CLIENT_ID and settings.SUAP_CLIENT_SECRET)
        alternativa = self.request.GET.get('matricula') and self.request.session.get('falha_oauth')
        return configurado and not alternativa

    def post(self, request, *args, **kwargs):
        if request.POST.get('aceite') != 'sim':
            form = self.form_class(request, initial={'username': request.POST.get('username', '')})
            contexto = self.get_context_data(form=form, erro_aceite=True)
            return self.render_to_response(contexto)
        if not self.usar_oauth():
            return super().post(request, *args, **kwargs)

        request.session.pop('falha_oauth', None)
        tentativa = {'destino': self.get_success_url()}
        try:
            url = fluxo_suap(request).iniciar(tentativa)
        except (SuapError, ValueError):
            return entrada_alternativa(request, tentativa['destino'])
        request.session['oauth'] = tentativa
        return redirect(url)

    def form_valid(self, form):
        self.request.session.pop('falha_oauth', None)
        return super().form_valid(form)


def entrada_alternativa(request, destino):
    request.session['falha_oauth'] = True
    return redirect(reverse('contas:entrar', query={'next': destino, 'matricula': 1}))


def fluxo_suap(request):
    return OAuthWeb(
        client_id=settings.SUAP_CLIENT_ID,
        client_secret=settings.SUAP_CLIENT_SECRET,
        redirect_uri=settings.SUAP_REDIRECT_URI or request.build_absolute_uri(
            reverse('contas:retorno')),
        url_base=settings.SUAP_URL,
    )


@never_cache
@require_GET
def retorno(request):
    if request.user.is_authenticated:
        return redirect('contas:inicio')
    tentativa = request.session.pop('oauth', None)
    if not tentativa:
        return redirect('contas:entrar')
    try:
        perfil = fluxo_suap(request).concluir(tentativa, request.GET)
    except (SuapError, ValueError):
        return entrada_alternativa(request, tentativa['destino'])

    usuario = SuapBackend().validar_perfil(request, perfil)
    if not usuario:
        messages.error(request, request.erro_suap)
        return redirect('contas:entrar')
    login(request, usuario, backend='contas.backends.SuapBackend')
    return redirect(tentativa['destino'])


def saudacao(agora):
    if agora.hour < 12:
        return 'Bom dia'
    if agora.hour < 18:
        return 'Boa tarde'
    return 'Boa noite'


@login_required
def inicio(request):
    """Tela inicial: dados do perfil, busca e lista das caronas disponíveis (UC04)."""
    enviar_lembretes(usuario=request.user)
    busca = BuscaForm(request.GET or None)
    caronas = (Carona.objects.disponiveis()
               .exclude(motorista=request.user)
               .com_reputacao_do_motorista()
               .select_related('motorista__perfil')
               .defer('motorista__perfil__foto'))
    if busca.is_bound and busca.is_valid():
        caronas = busca.filtrar(caronas)
    return render(request, 'contas/inicio.html', {
        'saudacao': saudacao(timezone.localtime()),
        'busca': busca,
        'filtrada': any(request.GET.values()),
        'caronas': caronas,
        'maps': configuracao_do_mapa(),
        'notificacoes_nao_lidas': request.user.notificacoes.filter(lida=False).exists(),
    })


@login_required
def perfil(request):
    return render(request, 'contas/perfil.html', {
        'caronas': caronas_concluidas(request.user),
        'reputacao': Avaliacao.objects.reputacao(request.user),
    })


@login_required
def editar_perfil(request):
    perfil = get_object_or_404(Perfil, usuario=request.user)
    form = EditarPerfilForm(request.POST or None, request.FILES or None, instance=perfil)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Perfil atualizado.')
        return redirect('contas:perfil')
    return render(request, 'contas/editar_perfil.html', {'form': form, 'perfil': perfil})


@login_required
def foto(request, usuario_id):
    perfil = get_object_or_404(Perfil, usuario_id=usuario_id, foto__isnull=False)
    resposta = HttpResponse(bytes(perfil.foto), content_type='image/jpeg')
    resposta['Cache-Control'] = 'private, max-age=31536000, immutable'
    return resposta


@login_required
def perfil_publico(request, pk):
    """Perfil de outro estudante: dados do SUAP, reputação e próximas caronas (RF25)."""
    if pk == request.user.pk:
        return redirect('contas:perfil')

    pessoa = get_object_or_404(get_user_model(), pk=pk, is_active=True)
    caronas = caronas_concluidas(pessoa)
    como_motorista = Carona.objects.filter(motorista=pessoa, status='concluida').count()

    # Carona concluída mais recente, como motorista ou como passageiro.
    ultima_carona = (Carona.objects
                     .filter(Q(motorista=pessoa) | Q(reservas__passageiro=pessoa, reservas__status='aceita'),
                             status='concluida')
                     .order_by('-data_hora')
                     .first())

    return render(request, 'contas/perfil_publico.html', {
        'pessoa': pessoa,
        'caronas': caronas,
        'como_motorista': como_motorista,
        'como_passageiro': caronas - como_motorista,
        'reputacao': Avaliacao.objects.reputacao(pessoa),
        'proximas': Carona.objects.disponiveis().filter(motorista=pessoa),
        'ultima_carona': ultima_carona,
        'avaliacoes_feitas': Avaliacao.objects.validas().filter(avaliador=pessoa).count(),
        'reservas_canceladas': Reserva.objects.filter(passageiro=pessoa, status='cancelada').count(),
    })
