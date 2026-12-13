from datetime import datetime, timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from notificacoes.lembretes import lembrar, perto_do_horario
from notificacoes.models import Notificacao

from . import rotas
from .forms import CancelarCaronaForm, EditarCaronaForm, OferecerTrajetoForm, VagasForm
from .models import Carona, Reserva, caronas_concluidas


@login_required
def oferecer(request):
    if request.method == 'POST':
        form = OferecerTrajetoForm(request.POST)
        if form.is_valid():
            dados = form.cleaned_data
            nova_carona = {
                'origem': dados['origem'],
                'destino': dados['destino'],
                'ponto_encontro': dados['ponto_encontro'],
                'data': dados['data'].strftime('%Y-%m-%d'),
                'horario': dados['horario'].strftime('%H:%M'),
            }

            if rotas.maps_configurado():
                try:
                    adicionar_rota(nova_carona, form)
                except rotas.ErroRota as erro:
                    form.add_error(None, str(erro))
                    return renderizar_trajeto(request, form)

            request.session['nova_carona'] = nova_carona
            return redirect('caronas:oferecer_vagas')
    else:
        ultima_carona = buscar_ultima_carona(request.user)
        if 'repetir' in request.GET and ultima_carona:
            form = OferecerTrajetoForm(initial=copiar_locais(ultima_carona))
        else:
            form = OferecerTrajetoForm(initial=request.session.get('nova_carona'))
    return renderizar_trajeto(request, form)


def buscar_ultima_carona(motorista):
    caronas_do_motorista = Carona.objects.filter(motorista=motorista)
    return caronas_do_motorista.order_by('-criada_em').first()


def copiar_locais(carona):
    return {
        'origem': carona.origem,
        'destino': carona.destino,
        'ponto_encontro': carona.ponto_encontro,
        'origem_lat': carona.origem_lat,
        'origem_lng': carona.origem_lng,
        'destino_lat': carona.destino_lat,
        'destino_lng': carona.destino_lng,
        'ponto_encontro_lat': carona.ponto_encontro_lat,
        'ponto_encontro_lng': carona.ponto_encontro_lng,
    }


def adicionar_rota(nova_carona, form, pontos_no_caminho=()):
    origem = form.coordenadas('origem')
    destino = form.coordenadas('destino')
    ponto_encontro = form.coordenadas('ponto_encontro')

    args = (origem, destino, ponto_encontro)
    rota = rotas.calcular(*args, pontos_no_caminho) if pontos_no_caminho else rotas.calcular(*args)

    nova_carona['origem_lat'] = str(origem[0])
    nova_carona['origem_lng'] = str(origem[1])
    nova_carona['destino_lat'] = str(destino[0])
    nova_carona['destino_lng'] = str(destino[1])
    nova_carona['ponto_encontro_lat'] = str(ponto_encontro[0])
    nova_carona['ponto_encontro_lng'] = str(ponto_encontro[1])
    nova_carona['distancia_metros'] = rota.distancia_metros
    nova_carona['duracao_segundos'] = rota.duracao_segundos
    nova_carona['rota_polyline'] = rota.polyline


def configuracao_do_mapa():
    return {
        'chave': settings.GOOGLE_MAPS_BROWSER_KEY if rotas.maps_configurado() else '',
        'centro_lat': settings.GOOGLE_MAPS_CENTRO_LAT,
        'centro_lng': settings.GOOGLE_MAPS_CENTRO_LNG,
        'raio': settings.GOOGLE_MAPS_RAIO_METROS,
        'sugerido': {
            'nome': settings.LOCAL_SUGERIDO_NOME,
            'detalhe': settings.LOCAL_SUGERIDO_DETALHE,
            'lat': settings.LOCAL_SUGERIDO_LAT,
            'lng': settings.LOCAL_SUGERIDO_LNG,
        },
    }


def renderizar_trajeto(request, form):

    ultima_carona = None
    formulario_vazio = not form.is_bound and not form.initial
    if formulario_vazio:
        ultima_carona = buscar_ultima_carona(request.user)

    return render(request, 'caronas/oferecer_trajeto.html', {
        'form': form,
        'maps': configuracao_do_mapa(),
        'locais': OferecerTrajetoForm.LOCAIS,
        'ultima_carona': ultima_carona,
    })


@login_required
def oferecer_vagas(request):
    trajeto = request.session.get('nova_carona')
    if trajeto is None:
        return redirect('caronas:oferecer')

    if request.method == 'POST':
        form = VagasForm(request.POST)
        data_hora = timezone.make_aware(
            datetime.strptime(trajeto['data'] + ' ' + trajeto['horario'], '%Y-%m-%d %H:%M'))
        if data_hora <= timezone.now():  # RN05: o horário pode ter passado durante o passo 2
            messages.error(request, 'O horário da carona já passou. Escolha um novo horário.')
            return redirect('caronas:oferecer')
        if form.is_valid():
            Carona.objects.create(
                motorista=request.user,
                origem=trajeto['origem'],
                destino=trajeto['destino'],
                ponto_encontro=trajeto['ponto_encontro'],
                data_hora=data_hora,
                vagas=form.cleaned_data['vagas'],
                observacoes=form.cleaned_data['observacoes'],
                origem_lat=trajeto.get('origem_lat'),
                origem_lng=trajeto.get('origem_lng'),
                destino_lat=trajeto.get('destino_lat'),
                destino_lng=trajeto.get('destino_lng'),
                ponto_encontro_lat=trajeto.get('ponto_encontro_lat'),
                ponto_encontro_lng=trajeto.get('ponto_encontro_lng'),
                distancia_metros=trajeto.get('distancia_metros'),
                duracao_segundos=trajeto.get('duracao_segundos'),
                rota_polyline=trajeto.get('rota_polyline', ''),
                pontos_no_caminho=trajeto.get('pontos_no_caminho', []),
                observacao_caminho=form.cleaned_data['observacao_caminho'],
            )
            del request.session['nova_carona']
            request.session.pop('rascunho_das_vagas', None)
            messages.success(request, 'Carona publicada. Você recebe uma notificação a cada solicitação.')
            return redirect('caronas:viagens')
    else:
        form = VagasForm(initial=request.session.get('rascunho_das_vagas'))
    return render(request, 'caronas/oferecer_vagas.html', {
        'form': form,
        'trajeto': trajeto,
        'distancia': rotas.formatar_distancia(trajeto.get('distancia_metros')),
        'duracao': rotas.formatar_duracao(trajeto.get('duracao_segundos')),
        'chegada': calcular_chegada(trajeto),
        'mapa': montar_mapa(trajeto),
    })


LIMITE_DE_PONTOS_NO_CAMINHO = 5

NOMES_DOS_PONTOS = {
    'parada': 'Ponto no mapa',
    'passagem': 'Ponto no mapa',
}


@login_required
def mudar_caminho(request):
    trajeto = request.session.get('nova_carona')
    if request.method != 'POST' or trajeto is None or not trajeto.get('rota_polyline'):
        return redirect('caronas:oferecer')

    request.session['rascunho_das_vagas'] = {
        'vagas': request.POST.get('vagas'),
        'observacoes': request.POST.get('observacoes', ''),
        'observacao_caminho': request.POST.get('observacao_caminho', ''),
    }

    pontos = list(trajeto.get('pontos_no_caminho', []))

    if 'remover' in request.POST:
        indice = request.POST['remover']
        if indice not in {str(i) for i in range(len(pontos))}:
            messages.error(request, 'Escolha um ponto válido para remover.')
            return redirect('caronas:oferecer_vagas')
        pontos.pop(int(indice))
    else:
        novo_ponto = ler_novo_ponto(request.POST)
        if novo_ponto is None:
            messages.error(request, 'Toque no mapa para escolher o ponto.')
            return redirect('caronas:oferecer_vagas')
        if len(pontos) >= LIMITE_DE_PONTOS_NO_CAMINHO:
            messages.error(request, 'Dá para adicionar no máximo 5 pontos no caminho.')
            return redirect('caronas:oferecer_vagas')
        pontos.append(novo_ponto)

    origem = (trajeto['origem_lat'], trajeto['origem_lng'])
    destino = (trajeto['destino_lat'], trajeto['destino_lng'])
    ponto_encontro = (trajeto['ponto_encontro_lat'], trajeto['ponto_encontro_lng'])

    try:
        rota = rotas.calcular(origem, destino, ponto_encontro, pontos)
    except rotas.ErroRota as erro:
        messages.error(request, str(erro))
        return redirect('caronas:oferecer_vagas')

    trajeto['pontos_no_caminho'] = pontos
    trajeto['distancia_metros'] = rota.distancia_metros
    trajeto['duracao_segundos'] = rota.duracao_segundos
    trajeto['rota_polyline'] = rota.polyline
    request.session['nova_carona'] = trajeto
    return redirect('caronas:oferecer_vagas')


def ler_novo_ponto(dados):
    tipo = dados.get('acao')
    if tipo not in NOMES_DOS_PONTOS:
        return None

    try:
        latitude = round(float(dados.get('ponto_lat')), 6)
        longitude = round(float(dados.get('ponto_lng')), 6)
    except (TypeError, ValueError):
        return None

    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        return None

    nome = dados.get('ponto_nome', '').strip()[:80]
    if not nome:
        nome = NOMES_DOS_PONTOS[tipo]

    return {
        'tipo': tipo,
        'nome': nome,
        'lat': latitude,
        'lng': longitude,
    }


def calcular_chegada(trajeto):
    duracao_segundos = trajeto.get('duracao_segundos')
    if duracao_segundos is None:
        return ''

    saida = datetime.strptime(trajeto['horario'], '%H:%M')
    chegada = saida + timedelta(seconds=duracao_segundos)
    return chegada.strftime('%H:%M')


def montar_mapa(trajeto):
    if not settings.GOOGLE_MAPS_BROWSER_KEY:
        return None

    if not trajeto.get('rota_polyline'):
        return None

    return {
        'chave': settings.GOOGLE_MAPS_BROWSER_KEY,
        'polyline': trajeto['rota_polyline'],
        'origem': {
            'lat': float(trajeto['origem_lat']),
            'lng': float(trajeto['origem_lng']),
        },
        'destino': {
            'lat': float(trajeto['destino_lat']),
            'lng': float(trajeto['destino_lng']),
        },
        'ponto_encontro': {
            'lat': float(trajeto['ponto_encontro_lat']),
            'lng': float(trajeto['ponto_encontro_lng']),
        },
        'pontos_no_caminho': trajeto.get('pontos_no_caminho', []),
    }


@login_required
def detalhe(request, pk):
    """Detalhes da carona com a opção de solicitar ou cancelar a vaga (RF14, UC05)."""
    carona = get_object_or_404(
        Carona.objects.com_vagas_restantes().com_reputacao_do_motorista()
        .select_related('motorista__perfil').defer('motorista__perfil__foto'),
        pk=pk,
    )
    return render(request, 'caronas/detalhe.html', {
        'carona': carona,
        'caronas_do_motorista': caronas_concluidas(carona.motorista),
        'livres': range(max(carona.vagas_restantes, 0)),
        'ocupadas': range(carona.vagas - max(carona.vagas_restantes, 0)),
        'reserva': carona.reservas.filter(passageiro=request.user, status__in=Reserva.ATIVAS).first(),
        'disponivel': Carona.objects.disponiveis().filter(pk=carona.pk).exists(),
    })


@login_required
def solicitar(request, pk):
    """Registra a solicitação de vaga como pendente e avisa o motorista (UC05)."""
    detalhe_url = reverse('caronas:detalhe', args=[pk])
    if request.method != 'POST':
        return redirect(detalhe_url)

    with transaction.atomic():
        # Trava a carona para que duas solicitações não disputem a última vaga (UC05 E1).
        carona = get_object_or_404(Carona.objects.select_for_update(), pk=pk)
        saida = carona.data_hora
        proximas = Reserva.objects.filter(
            passageiro=request.user,
            status__in=Reserva.ATIVAS,
            carona__data_hora__gt=saida - timedelta(minutes=60),
            carona__data_hora__lt=saida + timedelta(minutes=60),
        ).exclude(carona=carona)

        if carona.motorista_id == request.user.pk:
            messages.error(request, 'Você não pode solicitar vaga na sua própria carona.')
        elif not Carona.objects.disponiveis().filter(pk=carona.pk).exists():
            messages.error(request, 'Essa carona não está mais recebendo solicitações.')
        elif carona.reservas.filter(passageiro=request.user, status__in=Reserva.ATIVAS).exists():
            messages.error(request, 'Você já solicitou uma vaga nessa carona.')
        elif proximas.exists():
            messages.error(request, 'Você já tem uma reserva em outra carona com saída a menos de 60 minutos dessa.')
        else:
            Reserva.objects.create(carona=carona, passageiro=request.user)
            nome = request.user.get_full_name() or request.user.username
            Notificacao.objects.create(
                destinatario=carona.motorista,
                carona=carona,
                tipo='solicitacao',
                mensagem=f'{nome} pediu uma vaga em {carona.origem} → {carona.destino}.',
            )
            messages.success(request, 'Vaga solicitada. Avisamos quando o motorista responder.')
            return redirect(reverse('caronas:viagens') + '?aba=solicitei')
    return redirect(detalhe_url)


@login_required
def cancelar(request, pk):
    """Cancela uma solicitação pendente ou uma reserva confirmada (UC05 A1, A2)."""
    reserva = get_object_or_404(Reserva, pk=pk, passageiro=request.user)
    if request.method != 'POST':
        return redirect(reverse('caronas:viagens') + '?aba=solicitei')

    with transaction.atomic():
        carona = Carona.objects.select_for_update().get(pk=reserva.carona_id)
        reserva = Reserva.objects.select_related('carona').get(pk=reserva.pk)
        if not reserva.cancelavel:
            messages.error(request, 'Essa solicitação não pode mais ser cancelada.')
        else:
            confirmada = reserva.status == Reserva.Status.ACEITA
            reserva.status = Reserva.Status.CANCELADA
            reserva.save()
            # A vaga devolvida reabre a carona para novas solicitações (RN12).
            carona.atualizar_lotacao()
            nome = request.user.get_full_name() or request.user.username
            Notificacao.objects.create(
                destinatario=carona.motorista,
                carona=carona,
                tipo='cancelamento',
                mensagem=f'{nome} cancelou {"a reserva" if confirmada else "o pedido de vaga"} em {carona.origem} → {carona.destino}.',
            )
            messages.success(request, 'Reserva cancelada.' if confirmada else 'Solicitação cancelada.')
    return redirect(reverse('caronas:viagens') + '?aba=solicitei')


@login_required
def viagens(request):
    if request.GET.get('aba') == 'solicitei':
        reservas = (Reserva.objects.filter(passageiro=request.user)
                    .select_related('carona__motorista').order_by('-criada_em'))
        return render(request, 'caronas/viagens.html', {'aba': 'solicitei', 'reservas': reservas})

    caronas = Carona.objects.filter(
        motorista=request.user,
        status__in=['publicada', 'lotada', 'em_andamento'],
    ).prefetch_related(
        Prefetch('reservas', to_attr='confirmadas', queryset=Reserva.objects.filter(
            status=Reserva.Status.ACEITA).select_related('passageiro')),
        Prefetch('reservas', to_attr='pendentes', queryset=Reserva.objects.filter(
            status=Reserva.Status.PENDENTE).select_related('passageiro__perfil')
            .defer('passageiro__perfil__foto')),
    )
    for carona in caronas:
        carona.livres = range(max(carona.vagas - len(carona.confirmadas), 0))
    historico = (Carona.objects.filter(motorista=request.user, status__in=['concluida', 'cancelada'])
                 .order_by('-data_hora'))
    return render(request, 'caronas/viagens.html', {
        'aba': 'ofereci', 'caronas': caronas, 'historico': historico})


@login_required
def aceitar(request, pk):
    """Confirma a vaga do passageiro sem passar do limite de vagas (RF16, RN11, RNF08)."""
    reserva = get_object_or_404(Reserva, pk=pk, carona__motorista=request.user)
    if request.method != 'POST':
        return redirect('caronas:viagens')

    with transaction.atomic():
        # Trava a carona para que dois aceites não ocupem a mesma última vaga.
        carona = Carona.objects.select_for_update().get(pk=reserva.carona_id)
        reserva.refresh_from_db()
        confirmadas = carona.reservas.filter(status=Reserva.Status.ACEITA).count()
        if reserva.status != Reserva.Status.PENDENTE:
            messages.error(request, 'Essa solicitação já foi respondida.')
        elif not carona.aberta or carona.data_hora <= timezone.now():
            messages.error(request, 'Essa carona não recebe mais passageiros.')
        elif confirmadas >= carona.vagas:
            messages.error(request, 'Todas as vagas dessa carona já estão ocupadas.')
        else:
            reserva.status = Reserva.Status.ACEITA
            reserva.save()
            carona.atualizar_lotacao()
            Notificacao.objects.create(
                destinatario=reserva.passageiro,
                carona=carona,
                tipo='decisao',
                mensagem=f'Sua vaga em {carona.origem} → {carona.destino} foi confirmada.',
            )
            # Reserva confirmada a menos de 60 minutos da saída já recebe o lembrete (RN16).
            if perto_do_horario(carona):
                lembrar(carona)
            messages.success(request, 'Vaga confirmada.')
    return redirect('caronas:viagens')


@login_required
def recusar(request, pk):
    reserva = get_object_or_404(Reserva, pk=pk, carona__motorista=request.user)
    if request.method != 'POST':
        return redirect('caronas:viagens')

    with transaction.atomic():
        reserva = Reserva.objects.select_for_update().select_related('carona').get(pk=reserva.pk)
        carona = reserva.carona
        if reserva.status != Reserva.Status.PENDENTE:
            messages.error(request, 'Essa solicitação já foi respondida.')
        else:
            reserva.status = Reserva.Status.RECUSADA
            reserva.save()
            Notificacao.objects.create(
                destinatario=reserva.passageiro,
                carona=carona,
                tipo='decisao',
                mensagem=f'Sua vaga em {carona.origem} → {carona.destino} foi recusada.',
            )
            messages.success(request, 'Solicitação recusada.')
    return redirect('caronas:viagens')


def notificar_passageiros(carona, tipo, mensagem, status=(Reserva.Status.ACEITA,)):
    """Cria uma notificação para cada passageiro da carona nas situações indicadas."""
    passageiros = carona.reservas.filter(status__in=status).values_list('passageiro', flat=True)
    Notificacao.objects.bulk_create(
        Notificacao(destinatario_id=passageiro, carona=carona, tipo=tipo, mensagem=mensagem)
        for passageiro in passageiros
    )


def carona_do_motorista(request, pk):
    """Só o motorista autor gerencia a carona (RN04); para os demais, 404."""
    return get_object_or_404(Carona.objects.select_for_update(), pk=pk, motorista=request.user)


@login_required
@transaction.atomic
def editar(request, pk):
    """Altera uma carona ainda não iniciada e avisa os confirmados (RF06, RN13, RN14)."""
    caronas = Carona.objects.select_for_update() if request.method == 'POST' else Carona.objects
    carona = get_object_or_404(caronas, pk=pk, motorista=request.user)
    if not carona.aberta:  # UC06 E3
        messages.error(request, 'Essa carona não pode mais ser editada.')
        return redirect('caronas:viagens')

    confirmadas = carona.reservas.filter(status=Reserva.Status.ACEITA).count()
    local = timezone.localtime(carona.data_hora)
    inicial = {
        **copiar_locais(carona),
        'data': local.date(), 'horario': local.time().replace(second=0, microsecond=0),
        'vagas': carona.vagas, 'observacoes': carona.observacoes,
    }
    form = EditarCaronaForm(request.POST if request.method == 'POST' else None, initial=inicial, confirmadas=confirmadas)
    if request.method == 'POST' and form.is_valid():
        dados = form.cleaned_data
        novo = {
            'origem': dados['origem'], 'destino': dados['destino'],
            'ponto_encontro': dados['ponto_encontro'],
            'data_hora': timezone.make_aware(datetime.combine(dados['data'], dados['horario'])),
        }
        atual = {
            'origem': carona.origem, 'destino': carona.destino,
            'ponto_encontro': carona.ponto_encontro,
            'data_hora': carona.data_hora.replace(second=0, microsecond=0),
        }
        mudou_local = form.mudou_local()
        relevante = atual != novo or mudou_local
        if mudou_local:
            if rotas.maps_configurado():
                pontos = carona.pontos_no_caminho
                try:
                    adicionar_rota(novo, form, pontos)
                except rotas.ErroRota as erro:
                    form.add_error(None, str(erro))
                    return renderizar_edicao(request, form, carona)
            else:
                for nome in form.LOCAIS:
                    novo[nome + '_lat'] = novo[nome + '_lng'] = None
                novo.update(distancia_metros=None, duracao_segundos=None, rota_polyline='',
                            pontos_no_caminho=[])
        for campo, valor in novo.items():
            setattr(carona, campo, valor)
        carona.vagas = dados['vagas']
        carona.observacoes = dados['observacoes']
        carona.save()
        carona.atualizar_lotacao()
        # Só mudanças de horário ou de local geram aviso (UC06 A1).
        if relevante:
            notificar_passageiros(
                carona, Notificacao.Tipo.ALTERACAO,
                f'A carona {carona.origem} → {carona.destino} mudou. Confira o novo horário e o ponto de encontro.')
        messages.success(request, 'Carona atualizada.' + (' Os passageiros confirmados foram avisados.' if relevante else ''))
        return redirect('caronas:viagens')
    return renderizar_edicao(request, form, carona)


def renderizar_edicao(request, form, carona):
    return render(request, 'caronas/editar.html', {
        'form': form,
        'carona': carona,
        'maps': configuracao_do_mapa(),
        'locais': form.LOCAIS,
    })


@login_required
def cancelar_carona(request, pk):
    """Cancela a carona com motivo, encerra as reservas e avisa os passageiros (RF07)."""
    carona = get_object_or_404(Carona, pk=pk, motorista=request.user)
    if not carona.aberta:
        messages.error(request, 'Essa carona não pode mais ser cancelada.')
        return redirect('caronas:viagens')

    form = CancelarCaronaForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            carona = carona_do_motorista(request, pk)
            if carona.aberta:
                motivo = form.cleaned_data['motivo']
                notificar_passageiros(
                    carona, Notificacao.Tipo.CANCELAMENTO,
                    f'A carona {carona.origem} → {carona.destino} foi cancelada pelo motorista. Motivo: {motivo}'[:255],
                    status=Reserva.ATIVAS)
                carona.reservas.filter(status__in=Reserva.ATIVAS).update(status=Reserva.Status.CANCELADA)
                carona.status = Carona.Status.CANCELADA
                carona.motivo_cancelamento = motivo
                carona.save()
                messages.success(request, 'Carona cancelada. Os passageiros foram avisados.')
        return redirect('caronas:viagens')
    return render(request, 'caronas/cancelar.html', {'form': form, 'carona': carona})


@login_required
def iniciar(request, pk):
    """Marca a saída da carona; pedidos ainda pendentes são recusados (RF08, RN15)."""
    if request.method != 'POST':
        return redirect('caronas:viagens')
    with transaction.atomic():
        carona = carona_do_motorista(request, pk)
        if not carona.pode_iniciar:  # UC06 E2
            messages.error(request, 'A carona só pode ser iniciada perto do horário de saída.')
        else:
            notificar_passageiros(
                carona, Notificacao.Tipo.DECISAO,
                f'A carona {carona.origem} → {carona.destino} já saiu e seu pedido não foi aceito.',
                status=(Reserva.Status.PENDENTE,))
            carona.reservas.filter(status=Reserva.Status.PENDENTE).update(status=Reserva.Status.RECUSADA)
            carona.status = Carona.Status.EM_ANDAMENTO
            carona.save()
            messages.success(request, 'Carona iniciada. Boa viagem!')
    return redirect('caronas:viagens')


@login_required
def concluir(request, pk):
    """Encerra a carona em andamento e libera as avaliações (RF08, RF24)."""
    if request.method != 'POST':
        return redirect('caronas:viagens')
    with transaction.atomic():
        carona = carona_do_motorista(request, pk)
        if carona.status != Carona.Status.EM_ANDAMENTO:
            messages.error(request, 'Só uma carona em andamento pode ser concluída.')
        else:
            carona.status = Carona.Status.CONCLUIDA
            carona.save()
            notificar_passageiros(
                carona, Notificacao.Tipo.ALTERACAO,
                f'A carona {carona.origem} → {carona.destino} foi concluída. Avalie os participantes.')
            messages.success(request, 'Carona concluída.')
    return redirect('caronas:viagens')
