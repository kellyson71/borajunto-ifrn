from datetime import datetime
from decimal import Decimal

from django import forms
from django.utils import timezone

from . import rotas


class BuscaForm(forms.Form):
    """Filtros da busca de caronas por origem, destino e data (RF13)."""

    origem = forms.CharField(label='Origem', max_length=255, required=False)
    destino = forms.CharField(label='Destino', max_length=255, required=False)
    data = forms.DateField(label='Data', required=False,
                           widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))
    hora = forms.TimeField(label='A partir de', required=False,
                           widget=forms.TimeInput(attrs={'type': 'time'}, format='%H:%M'))

    def filtrar(self, caronas):
        dados = self.cleaned_data
        if dados['origem']:
            caronas = caronas.filter(origem__icontains=dados['origem'])
        if dados['destino']:
            caronas = caronas.filter(destino__icontains=dados['destino'])
        if dados['data']:
            caronas = caronas.filter(data_hora__date=dados['data'])
        if dados['hora']:
            caronas = caronas.filter(data_hora__time__gte=dados['hora'])
        return caronas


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
        self.limpar_locais()
        return dados

    def limpar_locais(self):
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


class VagasForm(forms.Form):
    vagas = forms.IntegerField(label='Vagas disponíveis', min_value=1, max_value=6, initial=3)
    observacoes = forms.CharField(label='Observações', max_length=500, required=False,
                                  widget=forms.Textarea(attrs={'rows': 3}))
    observacao_caminho = forms.CharField(
        label='Algo sobre o caminho?',
        max_length=200,
        required=False,
        widget=forms.TextInput(attrs={'placeholder': 'Ex.: volto pela RN-177 (opcional)'}),
    )


class EditarCaronaForm(OferecerTrajetoForm):
    """Alteração de uma carona publicada e ainda não iniciada (RF06)."""

    vagas = forms.IntegerField(label='Vagas', min_value=1, max_value=6)
    observacoes = forms.CharField(label='Observações', max_length=500, required=False,
                                  widget=forms.Textarea(attrs={'rows': 3}))

    def __init__(self, *args, confirmadas=0, **kwargs):
        super().__init__(*args, **kwargs)
        self.confirmadas = confirmadas

    def mudou_local(self):
        return any(
            self.cleaned_data.get(nome) != self.initial[nome]
            or (
                rotas.maps_configurado()
                and self.coordenadas(nome) is not None
                and self.coordenadas(nome) != (
                    self.initial[nome + '_lat'], self.initial[nome + '_lng']
                )
            )
            for nome in self.LOCAIS
        )

    def clean(self):
        dados = TrajetoForm.clean(self)
        if self.mudou_local():
            self.limpar_locais()
        return dados

    def clean_vagas(self):
        vagas = self.cleaned_data['vagas']
        if vagas < self.confirmadas:  # RN13
            raise forms.ValidationError(
                f'Já há {self.confirmadas} passageiro(s) confirmado(s); as vagas não podem ficar abaixo disso.')
        return vagas


class CancelarCaronaForm(forms.Form):
    motivo = forms.CharField(label='Motivo do cancelamento', max_length=500,
                             widget=forms.Textarea(attrs={'rows': 3}))
