from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from .models import Notificacao

ANTECEDENCIA = timedelta(minutes=60)


def lembrar(carona):
    from caronas.models import Reserva
    from contas.models import Perfil

    pessoas = [carona.motorista_id, *carona.reservas.filter(
        status=Reserva.Status.ACEITA).values_list('passageiro_id', flat=True)]
    desligados = set(Perfil.objects.filter(usuario_id__in=pessoas, receber_lembretes=False)
                     .values_list('usuario_id', flat=True))
    pessoas = [pessoa for pessoa in pessoas if pessoa not in desligados]
    horario = timezone.localtime(carona.data_hora)
    mensagem = f'Sua carona {carona.ponto_encontro} → {carona.destino} sai em {horario:%d/%m} às {horario:%H:%M}.'
    if len(mensagem) > 255:
        mensagem = f'Sua carona sai em {horario:%d/%m} às {horario:%H:%M}. Confira o trajeto em Minhas viagens.'
    criados = 0
    for pessoa in pessoas:
        _, novo = Notificacao.objects.get_or_create(
            destinatario_id=pessoa, carona=carona, tipo=Notificacao.Tipo.LEMBRETE,
            defaults={'mensagem': mensagem})
        criados += novo
    return criados


def perto_do_horario(carona, agora=None):
    agora = agora or timezone.now()
    return agora < carona.data_hora <= agora + ANTECEDENCIA


def enviar_lembretes(agora=None, *, usuario=None):
    """O cron cobre até o fim da próxima janela de execução. No app, verifica a próxima hora."""
    from caronas.models import Carona

    agora = agora or timezone.now()
    limite = agora + ANTECEDENCIA
    if usuario is None:
        limite = timezone.localtime(agora).replace(hour=6, minute=0, second=0, microsecond=0) + timedelta(days=1)
    caronas = Carona.objects.filter(
        status__in=[Carona.Status.PUBLICADA, Carona.Status.LOTADA],
        data_hora__gt=agora, data_hora__lte=limite)
    if usuario is not None:
        caronas = caronas.filter(
            Q(motorista=usuario) | Q(reservas__passageiro=usuario, reservas__status='aceita')
        ).distinct()
    return sum(lembrar(carona) for carona in caronas)
