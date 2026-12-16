from datetime import datetime, timedelta

from django.conf import settings
from django.core.paginator import Paginator
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from notificacoes.lembretes import lembrar, perto_do_horario
from notificacoes.models import Notificacao, marcar_ciente

from . import rotas
from .forms import CancelarCaronaForm, EditarCaronaForm, PublicarCaronaForm, VagasForm
from .models import Carona, PontoDeReferencia, Reserva, carona_em_conflito, caronas_concluidas, mensagem_de_conflito


@login_required
def oferecer(request):
    inicial = {**request.session.get('nova_carona', {}), **request.session.get('rascunho_das_vagas', {})}
    if 'repetir' in request.GET:
        ultima = buscar_ultima_carona(request.user)
        if ultima:
            inicial = copiar_locais(ultima)

    form = PublicarCaronaForm(request.POST if request.method == 'POST' else None, initial=inicial)
    if form.is_valid():
        dados = form.cleaned_data
        trajeto = {nome: dados[nome] for nome in form.LOCAIS}
        vagas = {'vagas': dados['vagas'], 'observacoes': dados['observacoes']}
        saida = timezone.make_aware(datetime.combine(dados['data'], dados['horario']))
        try:
            if rotas.maps_configurado():
                adicionar_rota(trajeto, form, anterior=request.session.get("nova_carona"))
        except rotas.ErroRota as erro:
            form.add_error(None, str(erro))
        else:
            conflito = carona_em_conflito(request.user, saida, trajeto.get('duracao_segundos'))
            if conflito:
                form.add_error(None, mensagem_de_conflito(conflito))
            elif not rotas.maps_configurado():
                return publicar(request, data_hora=saida, **trajeto, **vagas)
            else:
                trajeto['data'] = dados['data'].isoformat()
                trajeto['horario'] = dados['horario'].strftime('%H:%M')
                request.session['nova_carona'] = trajeto
                request.session['rascunho_das_vagas'] = vagas
                return redirect('caronas:oferecer_vagas')
    return renderizar_trajeto(request, form)


def bloquear_agendas(*ids):
    # Reservas de caronas diferentes podem disputar o horário da mesma pessoa.
    list(get_user_model().objects.select_for_update().filter(pk__in=ids).order_by('pk').values_list('pk', flat=True))


def participantes(carona, status):
    return [carona.motorista_id, *carona.reservas.filter(status__in=status).values_list('passageiro_id', flat=True)]


@transaction.atomic
def publicar(request, **dados):
    bloquear_agendas(request.user.pk)
    conflito = carona_em_conflito(request.user, dados['data_hora'], dados.get('duracao_segundos'))
    if conflito:
        messages.error(request, mensagem_de_conflito(conflito))
        return redirect('caronas:oferecer')
    carona = Carona.objects.create(motorista=request.user, **dados)
    request.session.pop('nova_carona', None)
    request.session.pop('rascunho_das_vagas', None)
    messages.success(request, 'Carona publicada. Você recebe uma notificação a cada solicitação.')
    return voltar_para_carona(carona)


def voltar_para_carona(carona):
    return redirect(reverse('caronas:viagens', query={'aba': 'ofereci'}, fragment=f'carona-{carona.pk}'))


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


def saida_do_trajeto(trajeto):
    return timezone.make_aware(
        datetime.strptime(trajeto['data'] + ' ' + trajeto['horario'], '%Y-%m-%d %H:%M'))


def adicionar_rota(nova_carona, form, pontos_no_caminho=(), anterior=None):
    origem = form.coordenadas('origem')
    destino = form.coordenadas('destino')
    ponto_encontro = form.coordenadas('ponto_encontro')

    nova_carona['origem_lat'] = str(origem[0])
    nova_carona['origem_lng'] = str(origem[1])
    nova_carona['destino_lat'] = str(destino[0])
    nova_carona['destino_lng'] = str(destino[1])
    nova_carona['ponto_encontro_lat'] = str(ponto_encontro[0])
    nova_carona['ponto_encontro_lng'] = str(ponto_encontro[1])
    if anterior and anterior.get('rota_polyline') and not anterior.get('pontos_no_caminho') and not pontos_no_caminho:
        campos = [nome + eixo for nome in form.LOCAIS for eixo in ('_lat', '_lng')]
        if all(round(float(anterior[k]), 6) == round(float(nova_carona[k]), 6) for k in campos):
            for k in ('distancia_metros', 'duracao_segundos', 'rota_polyline'):
                nova_carona[k] = anterior[k]
            nova_carona['trechos_publicos'] = anterior.get('trechos_publicos', [])
            return

    rota = rotas.calcular(origem, destino, ponto_encontro, pontos_no_caminho=pontos_no_caminho)
    nova_carona['distancia_metros'] = rota.distancia_metros
    nova_carona['duracao_segundos'] = rota.duracao_segundos
    nova_carona['rota_polyline'] = rota.polyline
    nova_carona['trechos_publicos'] = rota.trechos_publicos


def locais_recentes(usuario):
    recentes = {}
    for carona in Carona.objects.filter(motorista=usuario).order_by('-criada_em')[:10]:
        for campo in ('origem', 'destino', 'ponto_encontro'):
            nome = getattr(carona, campo)
            lat, lng = getattr(carona, campo + '_lat'), getattr(carona, campo + '_lng')
            if nome and lat is not None and lng is not None:
                recentes.setdefault((lat, lng), dict(nome=nome, lat=lat, lng=lng, detalhe='Usado por você'))
    return list(recentes.values())


def configuracao_do_mapa(usuario):
    if not rotas.maps_configurado():
        return {'chave': ''}
    return {
        'chave': settings.GOOGLE_MAPS_BROWSER_KEY,
        'centro_lat': settings.GOOGLE_MAPS_CENTRO_LAT,
        'centro_lng': settings.GOOGLE_MAPS_CENTRO_LNG,
        'raio': settings.GOOGLE_MAPS_RAIO_METROS,
        'estados': settings.GOOGLE_MAPS_ESTADOS,
        'recentes': locais_recentes(usuario),
        'pontos': list(PontoDeReferencia.objects.values('nome', 'apelidos', 'bairro', 'lat', 'lng')),
    }


def renderizar_trajeto(request, form):

    ultima_carona = None
    formulario_vazio = not form.is_bound and not form.initial
    if formulario_vazio:
        ultima_carona = buscar_ultima_carona(request.user)

    return render(request, 'caronas/oferecer_trajeto.html', {
        'form': form,
        'maps': configuracao_do_mapa(request.user),
        'locais': PublicarCaronaForm.LOCAIS,
        'ultima_carona': ultima_carona,
        'hoje': timezone.localdate(),
        'amanha': timezone.localdate() + timedelta(days=1),
    })


@login_required
def oferecer_vagas(request):
    trajeto = request.session.get('nova_carona')
    if trajeto is None:
        return redirect('caronas:oferecer')

    if request.method == 'POST':
        form = VagasForm(request.POST)
        data_hora = saida_do_trajeto(trajeto)
        if data_hora <= timezone.now():
            messages.error(request, 'O horário da carona já passou. Escolha um novo horário.')
            return redirect('caronas:oferecer')
        conflito = carona_em_conflito(request.user, data_hora, trajeto.get('duracao_segundos'))
        if conflito:
            messages.error(request, mensagem_de_conflito(conflito))
            return redirect('caronas:oferecer')
        if form.is_valid():
            locais = {k: v for k, v in trajeto.items() if k not in ('data', 'horario')}
            return publicar(request, data_hora=data_hora, **locais, **form.cleaned_data)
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
    if request.method != 'POST' or not rotas.maps_configurado() or not trajeto or not trajeto.get('rota_polyline'):
        return redirect('caronas:oferecer')

    request.session['rascunho_das_vagas'] = {
        'vagas': request.POST.get('vagas'),
        'observacoes': request.POST.get('observacoes', ''),
        'observacao_caminho': request.POST.get('observacao_caminho', ''),
    }

    pontos = list(trajeto.get('pontos_no_caminho', []))

    if 'remover' in request.POST:
        try:
            indice = int(request.POST['remover'])
        except ValueError:
            indice = -1
        if not 0 <= indice < len(pontos):
            messages.error(request, 'Escolha um ponto válido para remover.')
            return redirect('caronas:oferecer_vagas')
        pontos.pop(indice)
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
    trajeto['trechos_publicos'] = rota.trechos_publicos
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
    if not rotas.maps_configurado():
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
    carona = get_object_or_404(
        Carona.objects.com_vagas_restantes().com_reputacao_do_motorista()
        .select_related('motorista__perfil').defer('motorista__perfil__foto'),
        pk=pk,
    )
    reserva = carona.reservas.filter(passageiro=request.user, status__in=Reserva.ATIVAS).first()
    privada = carona.motorista_id == request.user.pk or (reserva and reserva.status == Reserva.Status.ACEITA)
    mapa = montar_mapa(vars(carona))
    if mapa and not privada:
        mapa.update(origem=None, polyline='', trechos=carona.trechos_publicos)
    return render(request, 'caronas/detalhe.html', {
        'saida': carona.origem if privada else carona.ponto_encontro,
        'mostrar_origem': privada,
        'link_mapa': rotas.link_publico(carona) if not mapa or not (privada or carona.trechos_publicos) else None,
        'carona': carona,
        'caronas_do_motorista': caronas_concluidas(carona.motorista),
        'passageiros': [r.passageiro for r in carona.reservas
                        .filter(status=Reserva.Status.ACEITA)
                        .select_related('passageiro__perfil')
                        .defer('passageiro__perfil__foto')
                        .order_by('pk')],
        'livres': range(max(carona.vagas_restantes, 0)),
        'reserva': reserva,
        'disponivel': Carona.objects.disponiveis().filter(pk=carona.pk).exists(),
        'mapa': mapa,
    })


@login_required
def solicitar(request, pk):
    detalhe_url = reverse('caronas:detalhe', args=[pk])
    if request.method != 'POST':
        return redirect(detalhe_url)

    with transaction.atomic():
        carona = get_object_or_404(Carona.objects.select_for_update(), pk=pk)
        bloquear_agendas(request.user.pk)
        conflito = carona_em_conflito(request.user, carona.data_hora, carona.duracao_segundos,
                                      ignorar=carona, passageiro=True)

        if carona.motorista_id == request.user.pk:
            messages.error(request, 'Você não pode solicitar vaga na sua própria carona.')
        elif not Carona.objects.disponiveis().filter(pk=carona.pk).exists():
            messages.error(request, 'Essa carona não está mais recebendo solicitações.')
        elif carona.reservas.filter(passageiro=request.user, status__in=Reserva.ATIVAS).exists():
            messages.error(request, 'Você já solicitou uma vaga nessa carona.')
        elif conflito:
            messages.error(request, mensagem_de_conflito(conflito))
        else:
            Reserva.objects.create(carona=carona, passageiro=request.user)
            nome = request.user.get_full_name() or request.user.username
            Notificacao.objects.create(
                destinatario=carona.motorista,
                carona=carona,
                tipo='solicitacao',
                mensagem=f'{nome} pediu uma vaga em {carona.ponto_encontro} → {carona.destino}.',
            )
            messages.success(request, 'Vaga solicitada. Avisamos quando o motorista responder.')
            return redirect(reverse('caronas:viagens') + '?aba=solicitei')
    return redirect(detalhe_url)


@login_required
def cancelar(request, pk):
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
            carona.atualizar_lotacao()
            marcar_ciente(request.user.notificacoes.filter(carona=carona, tipo=Notificacao.Tipo.ALTERACAO))
            nome = request.user.get_full_name() or request.user.username
            Notificacao.objects.create(
                destinatario=carona.motorista,
                carona=carona,
                tipo='cancelamento',
                mensagem=f'{nome} cancelou {"a reserva" if confirmada else "o pedido de vaga"} em {carona.ponto_encontro} → {carona.destino}.',
            )
            messages.success(request, 'Reserva cancelada.' if confirmada else 'Solicitação cancelada.')
    return redirect(reverse('caronas:viagens') + '?aba=solicitei')


def novidades_passageiro(request):
    return request.user.notificacoes.filter(
        lida=False,
        carona__reservas__passageiro=request.user,
        pk__gt=request.session.get('viagem_vista', 0),
    ).distinct()


def avisos_viagens(request):
    if not request.user.is_authenticated:
        return {}
    pedidos = Reserva.objects.filter(
        carona__motorista=request.user,
        status=Reserva.Status.PENDENTE,
        carona__status__in=[Carona.Status.PUBLICADA, Carona.Status.LOTADA],
    ).count()
    return {'pedidos': pedidos, 'novidades': novidades_passageiro(request).count()}


def viagens_motorista(caronas):
    reservas = Reserva.objects.select_related('passageiro__perfil').defer('passageiro__perfil__foto')
    for carona in caronas.prefetch_related(Prefetch('reservas', queryset=reservas)):
        carona.saida = carona.origem
        carona.confirmadas = []
        carona.pendentes = []
        for reserva in carona.reservas.all():
            if reserva.status == Reserva.Status.ACEITA:
                carona.confirmadas.append(reserva.passageiro)
            elif reserva.status == Reserva.Status.PENDENTE and carona.aberta:
                carona.pendentes.append(reserva)
        carona.livres = max(0, carona.vagas - len(carona.confirmadas))
        yield carona


def viagens_passageiro(request, pedidos):
    avisos = {}
    for aviso in novidades_passageiro(request).order_by('pk'):
        avisos[aviso.carona_id] = aviso.mensagem
        request.session['viagem_vista'] = aviso.pk
    pedidos = pedidos.select_related('carona__motorista__perfil').defer('carona__motorista__perfil__foto')
    for pedido in pedidos.order_by('carona__data_hora'):
        carona = pedido.carona
        carona.saida = carona.origem if pedido.status == Reserva.Status.ACEITA else carona.ponto_encontro
        carona.pedido = pedido
        carona.aviso = avisos.get(carona.pk)
        yield carona


HISTORICO_POR_PAGINA = 10


@login_required
def viagens(request):
    caronas = Carona.objects.filter(motorista=request.user)
    pedidos = Reserva.objects.filter(passageiro=request.user)
    aba = request.GET.get('aba')
    if aba not in ('solicitei', 'ofereci'):
        aba = 'ofereci' if caronas.exists() and not pedidos.exists() else 'solicitei'

    ofereci = aba == 'ofereci'
    lista = viagens_motorista(caronas) if ofereci else viagens_passageiro(request, pedidos)
    destaques, proximas, historico = [], [], []
    for carona in lista:
        destaque = carona.pendentes if ofereci else carona.aviso
        encerrada = carona.status in (Carona.Status.CANCELADA, Carona.Status.CONCLUIDA)
        if destaque:
            destaques.append(carona)
        elif encerrada or (not ofereci and carona.pedido.status not in Reserva.ATIVAS):
            historico.append(carona)
        else:
            proximas.append(carona)

    titulo = 'Pedidos para responder' if ofereci else 'Novidades'
    pagina = Paginator(historico[::-1], HISTORICO_POR_PAGINA).get_page(request.GET.get('pagina'))
    grupos = [
        (titulo, destaques, len(destaques), None),
        ('Próximas e em curso', proximas, len(proximas), None),
        ('Histórico', pagina.object_list, len(historico), pagina),
    ]
    return render(request, 'caronas/viagens.html', {
        'ofereci': ofereci,
        'aba': aba,
        'grupos': [grupo for grupo in grupos if grupo[2]],
    })


@login_required
def aceitar(request, pk):
    reserva = get_object_or_404(Reserva, pk=pk, carona__motorista=request.user)
    if request.method != 'POST':
        return redirect(reverse('caronas:viagens', query={'aba': 'ofereci'}))

    with transaction.atomic():
        carona = Carona.objects.select_for_update().get(pk=reserva.carona_id)
        bloquear_agendas(reserva.passageiro_id)
        reserva.refresh_from_db()
        confirmadas = carona.reservas.filter(status=Reserva.Status.ACEITA).count()
        if reserva.status != Reserva.Status.PENDENTE:
            messages.error(request, 'Essa solicitação já foi respondida.')
        elif not carona.aberta or carona.data_hora <= timezone.now():
            messages.error(request, 'Essa carona não recebe mais passageiros.')
        elif confirmadas >= carona.vagas:
            messages.error(request, 'Todas as vagas dessa carona já estão ocupadas.')
        elif carona_em_conflito(reserva.passageiro, carona.data_hora, carona.duracao_segundos,
                                 ignorar=carona, passageiro=True, aceitar=True):
            messages.error(request, 'O passageiro já tem outra viagem nesse horário.')
        else:
            reserva.status = Reserva.Status.ACEITA
            reserva.save()
            carona.atualizar_lotacao()
            Notificacao.objects.create(
                destinatario=reserva.passageiro,
                carona=carona,
                tipo='decisao',
                mensagem=f'Sua vaga em {carona.ponto_encontro} → {carona.destino} foi confirmada.',
            )
            if perto_do_horario(carona):
                lembrar(carona)
            messages.success(request, 'Vaga confirmada.')
    return voltar_para_carona(carona)


@login_required
def recusar(request, pk):
    reserva = get_object_or_404(Reserva, pk=pk, carona__motorista=request.user)
    if request.method != 'POST':
        return redirect(reverse('caronas:viagens', query={'aba': 'ofereci'}))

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
                mensagem=f'Sua vaga em {carona.ponto_encontro} → {carona.destino} foi recusada.',
            )
            messages.success(request, 'Solicitação recusada.')
    return voltar_para_carona(carona)


def notificar_passageiros(carona, tipo, mensagem, status=(Reserva.Status.ACEITA,), alteracoes=()):
    passageiros = carona.reservas.filter(status__in=status).values_list('passageiro', flat=True)
    Notificacao.objects.bulk_create(
        Notificacao(destinatario_id=passageiro, carona=carona, tipo=tipo, mensagem=mensagem,
                    alteracoes=list(alteracoes))
        for passageiro in passageiros
    )


def alteracoes_da_carona(carona, novo, movidos_no_mapa=()):
    antes = timezone.localtime(carona.data_hora)
    depois = timezone.localtime(novo['data_hora'])
    alteracoes = []
    for nome, campo in (('origem', 'Origem'), ('destino', 'Destino'), ('ponto_encontro', 'Ponto de encontro')):
        de, para = getattr(carona, nome), novo[nome]
        if de != para:
            alteracoes.append({'campo': campo, 'antes': de, 'depois': para})
        elif nome in movidos_no_mapa:
            alteracoes.append({'campo': campo, 'antes': de, 'depois': para, 'mapa': True})
    for campo, de, para in (('Dia', f'{antes:%d/%m}', f'{depois:%d/%m}'),
                            ('Horário', f'{antes:%H:%M}', f'{depois:%H:%M}')):
        if de != para:
            alteracoes.append({'campo': campo, 'antes': de, 'depois': para})
    return alteracoes


def carona_do_motorista(request, pk):
    return get_object_or_404(Carona.objects.select_for_update(), pk=pk, motorista=request.user)


@login_required
@transaction.atomic
def editar(request, pk):
    caronas = Carona.objects.select_for_update() if request.method == 'POST' else Carona.objects
    carona = get_object_or_404(caronas, pk=pk, motorista=request.user)
    if not carona.aberta:
        messages.error(request, 'Essa carona não pode mais ser editada.')
        return redirect(reverse('caronas:viagens', query={'aba': 'ofereci'}))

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
        mudou_local = form.mudou_local()
        mudou_horario = novo['data_hora'] != carona.data_hora.replace(second=0, microsecond=0)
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
                novo.update(distancia_metros=None, duracao_segundos=None, rota_polyline='', trechos_publicos=[],
                            pontos_no_caminho=[])
        bloquear_agendas(*participantes(carona, Reserva.ATIVAS))
        duracao = novo.get('duracao_segundos', carona.duracao_segundos)
        conflito = carona_em_conflito(request.user, novo['data_hora'], duracao, ignorar=carona)
        if conflito:
            form.add_error(None, mensagem_de_conflito(conflito))
            return renderizar_edicao(request, form, carona)
        if mudou_horario or duracao != carona.duracao_segundos:
            passageiro = passageiro_em_conflito(carona, novo['data_hora'], duracao)
            if passageiro:
                nome = passageiro.get_full_name() or passageiro.username
                form.add_error(None, f'{nome} já reservou vaga nessa carona e tem outra viagem nesse horário. '
                                     'Escolha outro horário.')
                return renderizar_edicao(request, form, carona)
        alteracoes = alteracoes_da_carona(carona, novo, form.locais_movidos_no_mapa() if mudou_local else ())
        for campo, valor in novo.items():
            setattr(carona, campo, valor)
        carona.vagas = dados['vagas']
        carona.observacoes = dados['observacoes']
        carona.save()
        carona.atualizar_lotacao()
        if mudou_horario:
            carona.notificacoes.filter(tipo=Notificacao.Tipo.LEMBRETE).delete()
        mensagem = 'Carona atualizada.'
        if mudou_local or mudou_horario:
            notificar_passageiros(
                carona, Notificacao.Tipo.ALTERACAO,
                f'A carona {carona.ponto_encontro} → {carona.destino} mudou. Confira o novo horário e o ponto de encontro.',
                alteracoes=alteracoes)
            if confirmadas:
                mensagem += ' Os passageiros confirmados foram avisados.'
        messages.success(request, mensagem)
        return voltar_para_carona(carona)
    return renderizar_edicao(request, form, carona)


def passageiro_em_conflito(carona, saida, duracao_segundos):
    """Primeiro passageiro com reserva ativa que teria outra carona no novo horário."""
    reservas = carona.reservas.filter(status__in=Reserva.ATIVAS).select_related('passageiro')
    return next((reserva.passageiro for reserva in reservas
                 if carona_em_conflito(reserva.passageiro, saida, duracao_segundos, ignorar=carona, passageiro=True)), None)


def renderizar_edicao(request, form, carona):
    return render(request, 'caronas/editar.html', {
        'form': form,
        'carona': carona,
        'maps': configuracao_do_mapa(request.user),
        'locais': form.LOCAIS,
    })


@login_required
def cancelar_carona(request, pk):
    carona = get_object_or_404(Carona, pk=pk, motorista=request.user)
    if not carona.aberta:
        messages.error(request, 'Essa carona não pode mais ser cancelada.')
        return redirect(reverse('caronas:viagens', query={'aba': 'ofereci'}))

    form = CancelarCaronaForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            carona = carona_do_motorista(request, pk)
            if carona.aberta:
                motivo = form.cleaned_data['motivo']
                carona.cancelar(
                    motivo,
                    f'A carona {carona.ponto_encontro} → {carona.destino} foi cancelada pelo motorista. Motivo: {motivo}')
                messages.success(request, 'Carona cancelada. Os passageiros foram avisados.')
        return redirect(reverse('caronas:viagens', query={'aba': 'ofereci'}))
    return render(request, 'caronas/cancelar.html', {'form': form, 'carona': carona})


@login_required
def iniciar(request, pk):
    if request.method != 'POST':
        return redirect(reverse('caronas:viagens', query={'aba': 'ofereci'}))
    with transaction.atomic():
        carona = carona_do_motorista(request, pk)
        pessoas = participantes(carona, [Reserva.Status.ACEITA])
        bloquear_agendas(*pessoas)
        # Uma carona esquecida em andamento só trava as outras por algumas horas.
        recente = timezone.now() - Carona.LIMITE_EM_ANDAMENTO
        em_curso = Carona.objects.filter(status=Carona.Status.EM_ANDAMENTO, data_hora__gt=recente).exclude(pk=pk).filter(
            Q(motorista_id__in=pessoas) | Q(reservas__passageiro_id__in=pessoas, reservas__status=Reserva.Status.ACEITA))
        if not carona.pode_iniciar:
            messages.error(request, 'A carona só pode ser iniciada perto do horário de saída.')
        elif em_curso.exists():
            messages.error(request, 'Você ou um passageiro ainda está em outra carona. Aguarde a conclusão.')
        else:
            notificar_passageiros(
                carona, Notificacao.Tipo.DECISAO,
                f'A carona {carona.ponto_encontro} → {carona.destino} já saiu e seu pedido não foi aceito.',
                status=(Reserva.Status.PENDENTE,))
            carona.reservas.filter(status=Reserva.Status.PENDENTE).update(status=Reserva.Status.RECUSADA)
            carona.status = Carona.Status.EM_ANDAMENTO
            carona.save()
            messages.success(request, 'Carona iniciada. Boa viagem!')
    return redirect(reverse('caronas:viagens', query={'aba': 'ofereci'}))


@login_required
def concluir(request, pk):
    if request.method != 'POST':
        return redirect(reverse('caronas:viagens', query={'aba': 'ofereci'}))
    with transaction.atomic():
        carona = carona_do_motorista(request, pk)
        if carona.status != Carona.Status.EM_ANDAMENTO:
            messages.error(request, 'Só uma carona em andamento pode ser concluída.')
        else:
            carona.status = Carona.Status.CONCLUIDA
            carona.save()
            notificar_passageiros(
                carona, Notificacao.Tipo.ALTERACAO,
                f'A carona {carona.ponto_encontro} → {carona.destino} foi concluída. Avalie os participantes.')
            messages.success(request, 'Carona concluída.')
    return redirect(reverse('caronas:viagens', query={'aba': 'ofereci'}))
