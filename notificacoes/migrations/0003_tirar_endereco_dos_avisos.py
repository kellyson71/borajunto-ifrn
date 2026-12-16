import re

from django.db import migrations

# Avisos antigos usavam o endereço de saída do motorista: "Sua vaga em <endereço> → <destino>".
ROTA = re.compile(r'(\bem |[Cc]arona )(.+?) → ')


def trocar_endereco(apps, schema_editor):
    Notificacao = apps.get_model('notificacoes', 'Notificacao')
    for aviso in Notificacao.objects.select_related('carona').filter(mensagem__contains=' → '):
        carona = aviso.carona
        if carona is not None:
            texto = ROTA.sub(lambda m: f'{m[1]}{carona.ponto_encontro} → ', aviso.mensagem, count=1)
        else:
            texto = ROTA.sub(lambda m: 'em uma carona para ' if m[1] == 'em ' else f'{m[1]}para ',
                             aviso.mensagem, count=1)
        if texto != aviso.mensagem:
            aviso.mensagem = texto[:255]
            aviso.save(update_fields=['mensagem'])


class Migration(migrations.Migration):
    dependencies = [
        ('notificacoes', '0002_alter_notificacao_tipo'),
        ('caronas', '0007_carona_trechos_publicos'),
    ]

    operations = [migrations.RunPython(trocar_endereco, migrations.RunPython.noop)]
