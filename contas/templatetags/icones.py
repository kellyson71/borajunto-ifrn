from pathlib import Path

from django import template
from django.utils.safestring import mark_safe

register = template.Library()

PASTA = Path(__file__).resolve().parent.parent / 'static' / 'contas' / 'icones'


@register.simple_tag
def icone(nome, tamanho=18):
    svg = (PASTA / f'{nome}.svg').read_text()
    atributos = f'class="ic" width="{tamanho}" height="{tamanho}" aria-hidden="true"'
    return mark_safe(svg.replace('<svg', f'<svg {atributos}', 1))

ICONES_STATUS = {
    'aceita': 'confirmado',
    'pendente': 'relogio',
    'recusada': 'recusada',
    'publicada': 'publicada',
    'lotada': 'lotada',
    'em_andamento': 'carro',
    'concluida': 'bandeira',
    'cancelada': 'bloqueado',
}


@register.simple_tag
def icone_status(status):
    return icone(ICONES_STATUS[status], 15)


@register.simple_tag
def lugares(total, livres):
    """Desenho dos lugares do carro: motorista, vagas ocupadas e vagas livres."""
    livres = min(max(livres, 0), total)
    ocupados = '<i></i>' * (total - livres)
    return mark_safe(f'<span class="lugares" aria-hidden="true"><i class="volante"></i>{ocupados}{"<i class=vago></i>" * livres}</span>')
