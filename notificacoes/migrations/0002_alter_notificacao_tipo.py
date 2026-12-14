from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('notificacoes', '0001_initial'),
    ]

    operations = [
        migrations.AlterField(
            model_name='notificacao',
            name='tipo',
            field=models.CharField(choices=[('solicitacao', 'Nova solicitação'), ('decisao', 'Decisão do motorista'), ('alteracao', 'Alteração da carona'), ('cancelamento', 'Cancelamento'), ('lembrete', 'Lembrete'), ('moderacao', 'Moderação')], max_length=12),
        ),
    ]
