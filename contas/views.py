from django.apps import apps
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache

from avaliacoes.models import Avaliacao
from caronas.forms import BuscaForm
from caronas.models import Carona, Reserva, caronas_concluidas
from notificacoes.lembretes import enviar_lembretes

from .forms import EditarPerfilForm, EntrarForm
from .models import Perfil


class EntrarView(auth_views.LoginView):
    form_class = EntrarForm
    template_name = 'contas/entrar.html'
    redirect_authenticated_user = True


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
        'notificacoes_nao_lidas': request.user.notificacoes.filter(lida=False).exists(),
    })


@login_required
def perfil(request):
    return render(request, 'contas/perfil.html', {
        'caronas': caronas_concluidas(request.user),
        'reputacao': Avaliacao.objects.reputacao(request.user),
    })


@login_required
@never_cache
def dados_suap(request):
    return render(request, 'contas/dados_suap.html')


@login_required
@never_cache
def privacidade(request):
    confirmadas = Carona.objects.filter(
        Q(motorista=request.user) | Q(reservas__passageiro=request.user),
        reservas__status=Reserva.Status.ACEITA,
        status__in=[Carona.Status.PUBLICADA, Carona.Status.LOTADA, Carona.Status.EM_ANDAMENTO],
    ).distinct().order_by('data_hora')
    return render(request, 'contas/privacidade.html', {
        'confirmadas': confirmadas,
        'chat_disponivel': apps.is_installed('chat'),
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
