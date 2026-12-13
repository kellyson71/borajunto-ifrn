from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from avaliacoes.models import Avaliacao
from caronas.forms import BuscaForm
from caronas.models import Carona, Reserva, caronas_concluidas

from . import oauth
from .forms import EditarPerfilForm, EntrarForm
from .models import Perfil


class EntrarView(auth_views.LoginView):
    form_class = EntrarForm
    template_name = 'contas/entrar.html'
    redirect_authenticated_user = True

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto['alternativa'] = (
            not oauth.configurado() or self.request.GET.get('alternativa') == '1'
            or self.request.POST.get('metodo') == 'jwt'
        )
        contexto['oauth_disponivel'] = oauth.configurado()
        return contexto

    def form_valid(self, form):
        oauth.registrar_aceite(form.get_user())
        return super().form_valid(form)

    def post(self, request, *args, **kwargs):
        if request.POST.get('aceite') != 'sim':
            return self.render_to_response(self.get_context_data(
                falta_aceite=True, form=EntrarForm(request)))
        if request.POST.get('metodo') == 'jwt':
            return super().post(request, *args, **kwargs)
        if oauth.configurado():
            return oauth.iniciar(request, self.get_success_url())
        return redirect('contas:entrar')


def saudacao(agora):
    if agora.hour < 12:
        return 'Bom dia'
    if agora.hour < 18:
        return 'Boa tarde'
    return 'Boa noite'


@login_required
def inicio(request):
    """Tela inicial: dados do perfil, busca e lista das caronas disponíveis (UC04)."""
    busca = BuscaForm(request.GET or None)
    caronas = (Carona.objects.disponiveis()
               .exclude(motorista=request.user)  # RN09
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
