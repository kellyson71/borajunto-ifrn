from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('contas', '0002_perfil_foto_apresentacao_lembretes'),
    ]

    operations = [
        migrations.AddField(
            model_name='perfil',
            name='termos_aceitos_em',
            field=models.DateTimeField(editable=False, null=True),
        ),
    ]
