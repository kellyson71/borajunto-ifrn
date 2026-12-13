from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('contas', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='perfil',
            name='suspensa_ate',
            field=models.DateTimeField(blank=True, null=True, verbose_name='suspensa até'),
        ),
    ]
