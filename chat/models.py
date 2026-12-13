from django.conf import settings
from django.db import models


class Mensagem(models.Model):
    carona = models.ForeignKey('caronas.Carona', on_delete=models.CASCADE)
    autor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    texto = models.CharField(max_length=500)
    criada = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']
