from datetime import timedelta

from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from caronas.models import Carona, Reserva
from notificacoes.models import Notificacao

from .models import DecisaoModeracao, Denuncia

MOTIVO_MODERACAO = 'Cancelada pela moderação.'


def aplicar_decisao(decisao, responsavel):
    denuncia = decisao.denuncia
    denuncia.status = decisao.resultado
    denuncia.save(update_fields=['status'])

    Acao = DecisaoModeracao.Acao
    if decisao.resultado == Denuncia.Status.IMPROCEDENTE:
        _reverter_acoes(decisao, responsavel)
    elif decisao.acao == Acao.SUSPENDER_CONTA:
        _suspender_conta(responsavel, decisao)
    elif decisao.acao == Acao.CANCELAR_CARONA:
        carona = denuncia.carona
        carona.cancelar(
            MOTIVO_MODERACAO,
            f'A carona {carona.ponto_encontro} → {carona.destino} foi cancelada pela moderação.')
    elif decisao.acao == Acao.REMOVER_AVALIACAO:
        denuncia.avaliacao.removida = True
        denuncia.avaliacao.save(update_fields=['removida'])

    _notificar_envolvidos(decisao)


def acoes_anteriores(decisao):
    anteriores = decisao.denuncia.decisoes.filter(pk__lt=decisao.pk)
    ultima_reversao = anteriores.filter(resultado=Denuncia.Status.IMPROCEDENTE).order_by(
        '-pk').values_list('pk', flat=True).first()
    return anteriores.filter(pk__gt=ultima_reversao or 0)


def _acoes_vigentes(alvos, acao):
    reversoes = DecisaoModeracao.objects.filter(
        denuncia_id=OuterRef('denuncia_id'), pk__gt=OuterRef('pk'),
        resultado=Denuncia.Status.IMPROCEDENTE,
    )
    return DecisaoModeracao.objects.filter(alvos, acao=acao).filter(~Exists(reversoes))


def _suspensoes_vigentes(usuario):
    alvos = (Q(denuncia__usuario=usuario) | Q(denuncia__carona__motorista=usuario)
             | Q(denuncia__avaliacao__avaliador=usuario))
    return _acoes_vigentes(alvos, DecisaoModeracao.Acao.SUSPENDER_CONTA)


def pode_reativar_ao_reverter(usuario):
    return usuario.is_active or _suspensoes_vigentes(usuario).filter(
        dias_suspensao__isnull=True, reativar_ao_reverter=True,
    ).exists()


def _fim_da_suspensao(decisao):
    return decisao.decidida_em + timedelta(days=decisao.dias_suspensao)


def _reverter_acoes(decisao, usuario):
    Acao = DecisaoModeracao.Acao
    anteriores = acoes_anteriores(decisao)
    suspensoes = list(anteriores.filter(acao=Acao.SUSPENDER_CONTA))
    if suspensoes:
        _reverter_suspensoes(usuario, suspensoes)

    if anteriores.filter(acao=Acao.REMOVER_AVALIACAO).exists():
        avaliacao = decisao.denuncia.avaliacao
        if not _acoes_vigentes(Q(denuncia__avaliacao=avaliacao), Acao.REMOVER_AVALIACAO).exists():
            avaliacao.removida = False
            avaliacao.save(update_fields=['removida'])


def _reverter_suspensoes(usuario, revogadas):
    restantes = list(_suspensoes_vigentes(usuario))
    pode_reativar = any(
        decisao.dias_suspensao is None and decisao.reativar_ao_reverter
        for decisao in revogadas
    )
    if pode_reativar and all(decisao.dias_suspensao for decisao in restantes):
        usuario.is_active = True
        usuario.save(update_fields=['is_active'])

    perfil = getattr(usuario, 'perfil', None)
    if not perfil or not perfil.suspensa_ate:
        return

    prazos_revogados = {
        _fim_da_suspensao(decisao) for decisao in revogadas if decisao.dias_suspensao
    }
    if perfil.suspensa_ate not in prazos_revogados:
        return

    agora = timezone.now()
    prazos = [_fim_da_suspensao(decisao) for decisao in restantes if decisao.dias_suspensao]
    perfil.suspensa_ate = max((fim for fim in prazos if fim > agora), default=None)
    perfil.save(update_fields=['suspensa_ate'])


def _suspender_conta(usuario, decisao):
    if decisao.dias_suspensao:
        perfil = usuario.perfil
        fim = _fim_da_suspensao(decisao)
        if not perfil.suspensa_ate or perfil.suspensa_ate < fim:
            perfil.suspensa_ate = fim
            perfil.save(update_fields=['suspensa_ate'])
        fim = perfil.suspensa_ate if usuario.is_active else None
    else:
        fim = None
        usuario.is_active = False
        usuario.save(update_fields=['is_active'])

    caronas = Carona.objects.select_for_update().filter(
        motorista=usuario, status__in=(Carona.Status.PUBLICADA, Carona.Status.LOTADA))
    if fim:
        caronas = caronas.filter(data_hora__lt=fim)
    for carona in caronas:
        carona.cancelar(
            MOTIVO_MODERACAO,
            f'A carona {carona.ponto_encontro} → {carona.destino} foi cancelada pela moderação.')

    reservas = Reserva.objects.select_related('carona').filter(
        passageiro=usuario, status__in=Reserva.ATIVAS,
        carona__status__in=(Carona.Status.PUBLICADA, Carona.Status.LOTADA))
    if fim:
        reservas = reservas.filter(carona__data_hora__lt=fim)
    nome = usuario.get_full_name() or usuario.username
    for reserva in reservas:
        reserva.status = Reserva.Status.CANCELADA
        reserva.save(update_fields=['status', 'atualizada_em'])
        carona = reserva.carona
        carona.atualizar_lotacao()
        Notificacao.objects.create(
            destinatario=carona.motorista,
            carona=carona,
            tipo=Notificacao.Tipo.CANCELAMENTO,
            mensagem=f'A reserva de {nome} em {carona.ponto_encontro} → {carona.destino} foi cancelada pela moderação.'[:255],
        )


def _notificar_envolvidos(decisao):
    denuncia = decisao.denuncia
    motivo = denuncia.get_motivo_display()
    avisos = [Notificacao(
        destinatario=denuncia.denunciante,
        tipo=Notificacao.Tipo.MODERACAO,
        mensagem=f'Sua denúncia por "{motivo}" foi analisada e considerada '
                 f'{decisao.get_resultado_display().lower()}.',
    )]

    Acao = DecisaoModeracao.Acao
    carona = None
    if decisao.acao == Acao.CANCELAR_CARONA:
        carona = denuncia.carona
        efeito = f'Sua carona {carona.ponto_encontro} → {carona.destino} foi cancelada pela moderação'
    elif decisao.acao == Acao.REMOVER_AVALIACAO:
        efeito = 'Uma avaliação sua foi removida pela moderação'
    else:
        efeito = None

    if efeito:
        avisos.append(Notificacao(
            destinatario=denuncia.responsavel,
            carona=carona,
            tipo=Notificacao.Tipo.MODERACAO,
            mensagem=f'{efeito} após uma denúncia por "{motivo}".'[:255],
        ))
    Notificacao.objects.bulk_create(avisos)
