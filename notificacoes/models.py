import requests
from django.conf import settings
from django.db import models, transaction
from django.urls import reverse
from pywebpush import WebPushException
from webpush import send_user_notification


class NotificacaoQuerySet(models.QuerySet):
    def bulk_create(self, objs, *args, **kwargs):
        notificacoes = super().bulk_create(objs, *args, **kwargs)
        for notificacao in notificacoes:
            transaction.on_commit(notificacao.enviar_push)
        return notificacoes


class Notificacao(models.Model):
    class Tipo(models.TextChoices):
        SOLICITACAO = 'solicitacao', 'Nova solicitação'
        DECISAO = 'decisao', 'Decisão do motorista'
        ALTERACAO = 'alteracao', 'Alteração da carona'
        CANCELAMENTO = 'cancelamento', 'Cancelamento'
        LEMBRETE = 'lembrete', 'Lembrete'
        MODERACAO = 'moderacao', 'Moderação'

    destinatario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notificacoes',
    )
    carona = models.ForeignKey(
        'caronas.Carona',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='notificacoes',
    )
    tipo = models.CharField(max_length=12, choices=Tipo.choices)
    mensagem = models.CharField(max_length=255)
    lida = models.BooleanField(default=False)
    criada_em = models.DateTimeField(auto_now_add=True)

    objects = NotificacaoQuerySet.as_manager()

    class Meta:
        ordering = ['-criada_em']
        verbose_name = 'notificação'
        verbose_name_plural = 'notificações'
        constraints = [
            models.UniqueConstraint(
                fields=['destinatario', 'carona'],
                condition=models.Q(tipo='lembrete'),
                name='lembrete_unico_por_carona',
            ),
        ]

    @property
    def texto_publico(self):
        # Avisos antigos podiam conter o endereço de saída.
        if self.carona_id and self.carona.origem:
            return self.mensagem.replace(f'{self.carona.origem} →', f'{self.carona.ponto_encontro} →')
        return self.mensagem

    def save(self, *args, **kwargs):
        nova = self._state.adding
        super().save(*args, **kwargs)
        if nova:
            transaction.on_commit(self.enviar_push)

    def enviar_push(self):
        if not settings.WEBPUSH_SETTINGS['VAPID_PRIVATE_KEY']:
            return
        if self.carona_id:
            url = reverse('caronas:detalhe', args=[self.carona_id])
        else:
            url = reverse('notificacoes:lista')
        aviso = {'head': self.get_tipo_display(), 'body': self.texto_publico, 'url': url}
        try:
            send_user_notification(self.destinatario, aviso, ttl=86400)
        except (WebPushException, requests.RequestException):
            pass

    def __str__(self):
        return f'{self.get_tipo_display()} para {self.destinatario}'
