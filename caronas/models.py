from datetime import timedelta

from django.conf import settings
from django.db import models
from django.db.models import Avg, Count, F, OuterRef, Q, Subquery
from django.utils import timezone

from .rotas import formatar_distancia, formatar_duracao


class CaronaQuerySet(models.QuerySet):
    def disponiveis(self):
        return (self.com_vagas_restantes()
                .filter(status=Carona.Status.PUBLICADA, data_hora__gt=timezone.now(),
                        vagas_restantes__gt=0))

    def com_vagas_restantes(self):
        confirmadas = Count('reservas', filter=Q(reservas__status=Reserva.Status.ACEITA))
        return self.annotate(vagas_restantes=F('vagas') - confirmadas)

    def com_reputacao_do_motorista(self):
        from avaliacoes.models import Avaliacao

        recebidas = (Avaliacao.objects.validas()
                     .filter(avaliado=OuterRef('motorista'))
                     .values('avaliado'))
        return self.annotate(
            reputacao_media=Subquery(recebidas.annotate(m=Avg('nota')).values('m')),
            reputacao_quantidade=Subquery(recebidas.annotate(q=Count('id')).values('q')),
        )


class Carona(models.Model):
    ANTECEDENCIA_INICIO = timedelta(minutes=30)
    DURACAO_PADRAO = 3600  # sem rota calculada, contamos uma hora de viagem
    LIMITE_EM_ANDAMENTO = timedelta(hours=12)

    class Status(models.TextChoices):
        PUBLICADA = 'publicada', 'Publicada'
        LOTADA = 'lotada', 'Lotada'
        EM_ANDAMENTO = 'em_andamento', 'Em andamento'
        CONCLUIDA = 'concluida', 'Concluída'
        CANCELADA = 'cancelada', 'Cancelada'

    motorista = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='caronas',
    )
    origem = models.CharField(max_length=255)
    destino = models.CharField(max_length=255)
    ponto_encontro = models.CharField(max_length=255)
    data_hora = models.DateTimeField()
    vagas = models.PositiveSmallIntegerField()
    observacoes = models.TextField(blank=True)
    motivo_cancelamento = models.TextField(blank=True)
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.PUBLICADA,
    )
    criada_em = models.DateTimeField(auto_now_add=True)

    origem_lat = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    origem_lng = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    destino_lat = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    destino_lng = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    ponto_encontro_lat = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    ponto_encontro_lng = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    distancia_metros = models.PositiveIntegerField(null=True, blank=True)
    duracao_segundos = models.PositiveIntegerField(null=True, blank=True)
    rota_polyline = models.TextField(blank=True)
    trechos_publicos = models.JSONField(default=list, blank=True)
    pontos_no_caminho = models.JSONField(default=list, blank=True)
    observacao_caminho = models.CharField(max_length=200, blank=True)

    objects = CaronaQuerySet.as_manager()

    class Meta:
        ordering = ['data_hora']

    def __str__(self):
        return f'{self.origem} → {self.destino} ({self.data_hora:%d/%m/%Y %H:%M})'

    @property
    def distancia_texto(self):
        return formatar_distancia(self.distancia_metros)

    @property
    def duracao_texto(self):
        return formatar_duracao(self.duracao_segundos)

    @property
    def chegada(self):
        return self.data_hora + timedelta(seconds=self.duracao_segundos or self.DURACAO_PADRAO)

    @property
    def aberta(self):
        return self.status in (self.Status.PUBLICADA, self.Status.LOTADA)

    @property
    def pode_iniciar(self):
        return self.aberta and timezone.now() >= self.data_hora - self.ANTECEDENCIA_INICIO

    def cancelar(self, motivo, aviso):
        from notificacoes.models import Notificacao

        ativas = self.reservas.filter(status__in=Reserva.ATIVAS)
        Notificacao.objects.bulk_create(
            Notificacao(destinatario_id=passageiro, carona=self,
                        tipo=Notificacao.Tipo.CANCELAMENTO, mensagem=aviso[:255])
            for passageiro in ativas.values_list('passageiro', flat=True)
        )
        ativas.update(status=Reserva.Status.CANCELADA)
        self.status = self.Status.CANCELADA
        self.motivo_cancelamento = motivo
        self.save()

    def atualizar_lotacao(self):
        if not self.aberta:
            return
        confirmadas = self.reservas.filter(status=Reserva.Status.ACEITA).count()
        situacao = self.Status.LOTADA if confirmadas >= self.vagas else self.Status.PUBLICADA
        if situacao != self.status:
            self.status = situacao
            self.save(update_fields=['status'])


class Reserva(models.Model):
    class Status(models.TextChoices):
        PENDENTE = 'pendente', 'Pendente'
        ACEITA = 'aceita', 'Aceita'
        RECUSADA = 'recusada', 'Recusada'
        CANCELADA = 'cancelada', 'Cancelada'

    ATIVAS = (Status.PENDENTE, Status.ACEITA)

    carona = models.ForeignKey(
        Carona,
        on_delete=models.CASCADE,
        related_name='reservas',
    )
    passageiro = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='reservas',
    )
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDENTE,
    )
    criada_em = models.DateTimeField(auto_now_add=True)
    atualizada_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['criada_em']
        constraints = [
            models.UniqueConstraint(
                fields=['carona', 'passageiro'],
                condition=models.Q(status__in=['pendente', 'aceita']),
                name='reserva_ativa_unica_por_carona',
            ),
        ]

    def __str__(self):
        return f'{self.passageiro} em {self.carona} ({self.get_status_display()})'

    @property
    def cancelavel(self):
        return (self.status in self.ATIVAS and self.carona.aberta
                and self.carona.data_hora > timezone.now())


def carona_em_conflito(usuario, saida, duracao_segundos, ignorar=None, *, passageiro=False, aceitar=False):
    """Carona aberta do usuário, como motorista ou com reserva ativa, que ocupa o mesmo horário."""
    status = [Reserva.Status.ACEITA] if aceitar else Reserva.ATIVAS
    intervalo = timedelta(hours=1)
    chegada = saida + timedelta(seconds=duracao_segundos or Carona.DURACAO_PADRAO)
    limite = max(chegada, saida + intervalo) if passageiro else chegada
    caronas = (Carona.objects
               .filter(status__in=['publicada', 'lotada', 'em_andamento'],
                       data_hora__lt=limite)
               .filter(Q(motorista=usuario)
                       | Q(reservas__passageiro=usuario, reservas__status__in=status))
               .exclude(pk=ignorar.pk if ignorar else None)
               .distinct())
    for carona in caronas:
        if passageiro and carona.motorista_id != usuario.pk and abs(carona.data_hora - saida) < intervalo:
            return carona
        if carona.data_hora < chegada and carona.chegada > saida:
            return carona
    return None


def mensagem_de_conflito(carona):
    return (f'Você já tem a carona {carona.ponto_encontro} → {carona.destino} nesse horário '
            f'({timezone.localtime(carona.data_hora):%d/%m %H:%M} às {timezone.localtime(carona.chegada):%H:%M}).')


def caronas_concluidas(usuario):
    """Quantas caronas concluídas o usuário fez, como motorista ou como passageiro."""
    como_motorista = Carona.objects.filter(motorista=usuario, status='concluida').count()
    como_passageiro = Reserva.objects.filter(
        passageiro=usuario, status='aceita', carona__status='concluida').count()
    return como_motorista + como_passageiro


class PontoDeReferencia(models.Model):
    nome = models.CharField(max_length=150, unique=True)
    apelidos = models.CharField(max_length=250, blank=True)
    bairro = models.CharField(max_length=100, blank=True)
    lat = models.DecimalField(max_digits=9, decimal_places=6)
    lng = models.DecimalField(max_digits=9, decimal_places=6)

    class Meta:
        ordering = ['nome']
        verbose_name = 'ponto de referência'
        verbose_name_plural = 'pontos de referência'

    def __str__(self):
        return self.nome


def cancelar_compromissos(usuario, motivo, complemento, ate=None):
    """Cancela as caronas abertas e as reservas ativas de quem perdeu o acesso e avisa os envolvidos."""
    from notificacoes.models import Notificacao

    caronas = Carona.objects.select_for_update().filter(
        motorista=usuario, status__in=(Carona.Status.PUBLICADA, Carona.Status.LOTADA))
    if ate:
        caronas = caronas.filter(data_hora__lt=ate)
    for carona in caronas:
        carona.cancelar(motivo, f'A carona {carona.ponto_encontro} → {carona.destino} foi cancelada {complemento}.')

    reservas = Reserva.objects.select_related('carona').filter(
        passageiro=usuario, status__in=Reserva.ATIVAS,
        carona__status__in=(Carona.Status.PUBLICADA, Carona.Status.LOTADA))
    if ate:
        reservas = reservas.filter(carona__data_hora__lt=ate)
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
            mensagem=f'A reserva de {nome} em {carona.ponto_encontro} → {carona.destino} foi cancelada {complemento}.'[:255],
        )
