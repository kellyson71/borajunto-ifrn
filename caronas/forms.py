import math
from datetime import datetime
from decimal import Decimal

from django import forms
from django.db.models import Q
from django.utils import timezone

from . import rotas

METROS_POR_GRAU = 111_320


class BuscaForm(forms.Form):
    RAIO_METROS = 3000

    origem = forms.CharField(label='Origem', max_length=255, required=False)
    destino = forms.CharField(label='Destino', max_length=255, required=False)
    origem_lat = forms.DecimalField(min_value=-90, max_value=90, required=False, widget=forms.HiddenInput)
    origem_lng = forms.DecimalField(min_value=-180, max_value=180, required=False, widget=forms.HiddenInput)
    destino_lat = forms.DecimalField(min_value=-90, max_value=90, required=False, widget=forms.HiddenInput)
    destino_lng = forms.DecimalField(min_value=-180, max_value=180, required=False, widget=forms.HiddenInput)
    data = forms.DateField(label='Data', required=False,
                           widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))
    hora = forms.TimeField(label='A partir de', required=False,
                           widget=forms.TimeInput(attrs={'type': 'time'}, format='%H:%M'))

    def filtrar(self, caronas):
        dados = self.cleaned_data
        if dados['data']:
            caronas = caronas.filter(data_hora__date=dados['data'])
        if dados['hora']:
            caronas = caronas.filter(data_hora__time__gte=dados['hora'])
        return self.filtrar_local(self.filtrar_local(caronas, 'origem'), 'destino')

    def filtrar_local(self, caronas, nome):
        """Pelo nome; se o lugar veio do Maps, também as caronas a até RAIO_METROS dele."""
        ponto = (self.cleaned_data[nome + '_lat'], self.cleaned_data[nome + '_lng'])
        campo = 'ponto_encontro' if nome == 'origem' else nome
        texto = Q(**{campo + '__icontains': self.cleaned_data[nome]})
        if None in ponto:
            return caronas.filter(texto)
        # O banco já corta pelo quadrado em volta do ponto; a distância exata só é calculada para o que sobrou.
        lat, lng = float(ponto[0]), float(ponto[1])
        graus_lat = self.RAIO_METROS / METROS_POR_GRAU
        graus_lng = self.RAIO_METROS / (METROS_POR_GRAU * max(math.cos(math.radians(lat)), 0.01))
        candidatas = caronas.filter(**{
            campo + '_lat__range': (lat - graus_lat, lat + graus_lat),
            campo + '_lng__range': (lng - graus_lng, lng + graus_lng),
        })
        perto = [carona['pk'] for carona in candidatas.values('pk', campo + '_lat', campo + '_lng')
                 if rotas.distancia_em_metros(ponto, (carona[campo + '_lat'], carona[campo + '_lng'])) <= self.RAIO_METROS]
        return caronas.filter(texto | Q(pk__in=perto))


class TrajetoForm(forms.Form):
    origem = forms.CharField(label='Origem', max_length=255)
    destino = forms.CharField(label='Destino', max_length=255)
    ponto_encontro = forms.CharField(label='Ponto de encontro', max_length=255)
    data = forms.DateField(label='Data', widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))
    horario = forms.TimeField(label='Horário', widget=forms.TimeInput(attrs={'type': 'time'}))

    def clean(self):
        dados = super().clean()
        data = dados.get('data')
        horario = dados.get('horario')
        if data and horario:
            data_hora = timezone.make_aware(datetime.combine(data, horario))
            if data_hora < timezone.now():
                raise forms.ValidationError('A data e o horário precisam ser no futuro.')
        return dados


class OferecerTrajetoForm(TrajetoForm):
    LOCAIS = ('origem', 'destino', 'ponto_encontro')
    origem_lat = forms.DecimalField(min_value=-90, max_value=90, required=False, widget=forms.HiddenInput)
    origem_lng = forms.DecimalField(min_value=-180, max_value=180, required=False, widget=forms.HiddenInput)
    destino_lat = forms.DecimalField(min_value=-90, max_value=90, required=False, widget=forms.HiddenInput)
    destino_lng = forms.DecimalField(min_value=-180, max_value=180, required=False, widget=forms.HiddenInput)
    ponto_encontro_lat = forms.DecimalField(min_value=-90, max_value=90, required=False, widget=forms.HiddenInput)
    ponto_encontro_lng = forms.DecimalField(min_value=-180, max_value=180, required=False, widget=forms.HiddenInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for nome in self.LOCAIS:
            self.preparar_campo_de_local(nome)

    def preparar_campo_de_local(self, nome):
        campo = self.fields[nome]
        campo.widget.attrs['autocomplete'] = 'off'
        campo.widget.attrs['data-local'] = nome
        campo.widget.attrs['placeholder'] = 'Digite o endereço ou um ponto de referência'

    def clean(self):
        dados = super().clean()
        self.validar_locais()
        return dados

    def validar_locais(self):
        self.verificar_se_origem_e_destino_sao_diferentes()
        if rotas.maps_configurado():
            for nome in self.LOCAIS:
                self.verificar_coordenadas(nome)

    def verificar_se_origem_e_destino_sao_diferentes(self):
        mensagem = 'O destino não pode ser o mesmo lugar da origem.'

        origem = self.cleaned_data.get('origem', '').strip().lower()
        destino = self.cleaned_data.get('destino', '').strip().lower()
        if origem and origem == destino:
            self.add_error('destino', mensagem)
            return

        ponto_origem = self.coordenadas('origem')
        ponto_destino = self.coordenadas('destino')
        if ponto_origem is None or ponto_destino is None:
            return

        distancia = rotas.distancia_em_metros(ponto_origem, ponto_destino)
        if distancia < 200:
            self.add_error('destino', mensagem)

    def verificar_coordenadas(self, nome):
        endereco = self.cleaned_data.get(nome)
        if not endereco:
            return

        if self.coordenadas(nome) is None:
            self.add_error(nome, 'Marque no mapa onde fica esse local (ícone ao lado).')

    def coordenadas(self, nome):
        lat = self.cleaned_data.get(nome + '_lat')
        lng = self.cleaned_data.get(nome + '_lng')

        if lat is None or lng is None:
            return None

        seis_casas = Decimal('0.000001')
        lat = lat.quantize(seis_casas)
        lng = lng.quantize(seis_casas)
        return (lat, lng)


PLACEHOLDER_OBSERVACOES = 'Ex.: carro prata, aceito dividir a gasolina (opcional)'


class VagasForm(forms.Form):
    vagas = forms.IntegerField(label='Vagas disponíveis', min_value=1, max_value=6, initial=3)
    observacoes = forms.CharField(label='Observações', max_length=500, required=False,
                                  widget=forms.Textarea(attrs={'rows': 3, 'aria-label': 'Observações',
                                                               'placeholder': PLACEHOLDER_OBSERVACOES}))
    observacao_caminho = forms.CharField(
        label='Algo sobre o caminho?',
        max_length=200,
        required=False,
        widget=forms.TextInput(attrs={'placeholder': 'Ex.: volto pela RN-177 (opcional)'}),
    )


class PublicarCaronaForm(OferecerTrajetoForm, VagasForm):
    observacao_caminho = None


class EditarCaronaForm(OferecerTrajetoForm):

    vagas = forms.IntegerField(label='Vagas', min_value=1, max_value=6)
    observacoes = forms.CharField(label='Observações', max_length=500, required=False,
                                  widget=forms.Textarea(attrs={'rows': 3, 'placeholder': PLACEHOLDER_OBSERVACOES}))

    def __init__(self, *args, confirmadas=0, **kwargs):
        super().__init__(*args, **kwargs)
        self.confirmadas = confirmadas

    def validar_locais(self):
        if self.mudou_local():
            super().validar_locais()

    def mudou_local(self):
        return any(self.cleaned_data.get(nome) != self.initial.get(nome) for nome in self.LOCAIS) \
            or bool(self.locais_movidos_no_mapa())

    def locais_movidos_no_mapa(self):
        """Locais cujo ponto no mapa mudou, mesmo mantendo o nome."""
        if not rotas.maps_configurado():
            return []
        movidos = []
        for nome in self.LOCAIS:
            anterior = (self.initial.get(nome + '_lat'), self.initial.get(nome + '_lng'))
            atual = self.coordenadas(nome)
            if atual is not None and atual != anterior:
                movidos.append(nome)
        return movidos

    def clean_vagas(self):
        vagas = self.cleaned_data['vagas']
        if vagas < self.confirmadas:
            raise forms.ValidationError(
                f'Já há {self.confirmadas} passageiro(s) confirmado(s); as vagas não podem ficar abaixo disso.')
        return vagas


class CancelarCaronaForm(forms.Form):
    motivo = forms.CharField(label='Motivo do cancelamento', max_length=500,
                             widget=forms.Textarea(attrs={'rows': 3}))
