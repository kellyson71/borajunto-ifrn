from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('denuncias', '0002_acoes_de_moderacao'),
    ]

    operations = [
        migrations.AddField(
            model_name='decisaomoderacao',
            name='reativar_ao_reverter',
            field=models.BooleanField(default=True, editable=False),
        ),
    ]
