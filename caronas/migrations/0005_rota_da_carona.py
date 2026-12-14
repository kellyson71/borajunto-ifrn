from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('caronas', '0004_carona_motivo_cancelamento'),
    ]

    operations = [
        migrations.AddField(
            model_name='carona',
            name='destino_lat',
            field=models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True),
        ),
        migrations.AddField(
            model_name='carona',
            name='destino_lng',
            field=models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True),
        ),
        migrations.AddField(
            model_name='carona',
            name='distancia_metros',
            field=models.PositiveIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='carona',
            name='duracao_segundos',
            field=models.PositiveIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='carona',
            name='observacao_caminho',
            field=models.CharField(blank=True, max_length=200),
        ),
        migrations.AddField(
            model_name='carona',
            name='origem_lat',
            field=models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True),
        ),
        migrations.AddField(
            model_name='carona',
            name='origem_lng',
            field=models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True),
        ),
        migrations.AddField(
            model_name='carona',
            name='ponto_encontro_lat',
            field=models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True),
        ),
        migrations.AddField(
            model_name='carona',
            name='ponto_encontro_lng',
            field=models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True),
        ),
        migrations.AddField(
            model_name='carona',
            name='pontos_no_caminho',
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.AddField(
            model_name='carona',
            name='rota_polyline',
            field=models.TextField(blank=True),
        ),
    ]
