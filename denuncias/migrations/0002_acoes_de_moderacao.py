import django.core.validators
from django.conf import settings
from django.db import migrations, models


def converter_acoes(apps, schema_editor):
    DecisaoModeracao = apps.get_model('denuncias', 'DecisaoModeracao')
    decisoes = DecisaoModeracao.objects.select_related('denuncia')
    for decisao in decisoes.exclude(acao='nenhuma'):
        if decisao.resultado != 'procedente':
            decisao.acao = 'nenhuma'
        elif decisao.acao == 'restringir_conta':
            decisao.acao = 'nenhuma'
        elif decisao.acao == 'ocultar_conteudo':
            if decisao.denuncia.carona_id:
                decisao.acao = 'cancelar_carona'
            elif decisao.denuncia.avaliacao_id:
                decisao.acao = 'remover_avaliacao'
            else:
                decisao.acao = 'nenhuma'
        decisao.save(update_fields=['acao'])


class Migration(migrations.Migration):

    dependencies = [
        ('denuncias', '0001_initial'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='decisaomoderacao',
            name='dias_suspensao',
            field=models.PositiveSmallIntegerField(blank=True, help_text='Só para "Suspender conta". Deixe vazio para suspender até reativação manual.', null=True, validators=[django.core.validators.MinValueValidator(1)], verbose_name='dias de suspensão'),
        ),
        migrations.AlterField(
            model_name='decisaomoderacao',
            name='acao',
            field=models.CharField(choices=[('nenhuma', 'Nenhuma ação'), ('suspender_conta', 'Suspender conta'), ('cancelar_carona', 'Cancelar carona'), ('remover_avaliacao', 'Remover avaliação')], default='nenhuma', max_length=20, verbose_name='ação'),
        ),
        migrations.RunPython(converter_acoes, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name='decisaomoderacao',
            constraint=models.CheckConstraint(condition=models.Q(('resultado', 'procedente'), ('acao', 'nenhuma'), _connector='OR'), name='decisao_improcedente_sem_acao'),
        ),
        migrations.AddConstraint(
            model_name='decisaomoderacao',
            constraint=models.CheckConstraint(condition=models.Q(('dias_suspensao__isnull', True), ('acao', 'suspender_conta'), _connector='OR'), name='decisao_dias_so_com_suspensao'),
        ),
    ]
