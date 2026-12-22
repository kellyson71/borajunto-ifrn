const dadosDoMapa = JSON.parse(document.getElementById('mapa-config').textContent);

function mostrarMapaDaRota() {
  const mapa = new google.maps.Map(document.getElementById('mapa-rota'), {
    mapId: 'DEMO_MAP_ID',
    disableDefaultUI: true,
    zoomControl: true,
    clickableIcons: false,
  });

  const trechos = dadosDoMapa.trechos || [dadosDoMapa.polyline];
  const caminho = trechos.flatMap(trecho => google.maps.geometry.encoding.decodePath(trecho));

  new google.maps.Polyline({
    map: mapa,
    path: caminho,
    strokeColor: '#1c7430',
    strokeWeight: 5,
  });

  if (dadosDoMapa.origem) {
    colocarMarcador(mapa, dadosDoMapa.origem, ICONE_CARRO, 'Saída', '#1c7430', '#12491f');
  }
  colocarMarcador(mapa, dadosDoMapa.ponto_encontro, ICONE_PESSOA, 'Ponto de encontro', '#ffffff', '#1c7430');
  colocarMarcador(mapa, dadosDoMapa.destino, ICONE_BANDEIRA, 'Chegada', '#cd191e', '#8f1115');

  let numero = 1;
  for (const ponto of dadosDoMapa.pontos_no_caminho) {
    colocarMarcadorDoCaminho(mapa, ponto, numero);
    numero = numero + 1;
  }

  // Só o passo 2 da publicação deixa escolher pontos; o detalhe da carona apenas mostra a rota.
  if (document.getElementById('ponto-escolhido')) {
    prepararEscolhaDePonto(mapa);
  }

  const limites = new google.maps.LatLngBounds();
  limites.extend(dadosDoMapa.ponto_encontro);
  limites.extend(dadosDoMapa.destino);
  for (const ponto of dadosDoMapa.pontos_no_caminho) limites.extend({lat: ponto.lat, lng: ponto.lng});
  for (const ponto of caminho) {
    limites.extend(ponto);
  }
  mapa.fitBounds(limites, 30);
}

const ICONE_CARRO = '<path d="M19 17h2c.6 0 1-.4 1-1v-3c0-.9-.7-1.7-1.5-1.9C18.7 10.6 16 10 16 10s-1.3-1.4-2.2-2.3c-.5-.4-1.1-.7-1.8-.7H5c-.6 0-1.1.4-1.4.9l-1.4 2.9A3.7 3.7 0 0 0 2 12v4c0 .6.4 1 1 1h2"/><circle cx="7" cy="17" r="2"/><path d="M9 17h6"/><circle cx="17" cy="17" r="2"/>';
const ICONE_PESSOA = '<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>';
const ICONE_BANDEIRA = '<path d="M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1z"/><path d="M4 22v-7"/>';

function colocarMarcador(mapa, posicao, desenho, titulo, fundo, borda) {
  const cor = fundo === '#ffffff' ? borda : '#ffffff';
  const icone = document.createElement('span');
  icone.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="' + cor + '" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">' + desenho + '</svg>';

  const pino = new google.maps.marker.PinElement({
    glyph: icone,
    background: fundo,
    borderColor: borda,
    scale: 1.15,
  });

  new google.maps.marker.AdvancedMarkerElement({
    map: mapa,
    position: posicao,
    title: titulo,
    content: pino,
  });
}

function colocarMarcadorDoCaminho(mapa, ponto, numero) {
  const pino = new google.maps.marker.PinElement({
    glyphText: String(numero),
    glyphColor: '#1c7430',
    background: '#ffffff',
    borderColor: '#1c7430',
    scale: 0.85,
  });

  new google.maps.marker.AdvancedMarkerElement({
    map: mapa,
    position: { lat: ponto.lat, lng: ponto.lng },
    title: ponto.nome,
    content: pino,
  });
}

function prepararEscolhaDePonto(mapa) {
  const painel = document.getElementById('ponto-escolhido');
  const campoNome = document.getElementById('ponto-nome');
  let pinoEscolhido = null;

  mapa.addListener('click', function (evento) {
    const posicao = { lat: evento.latLng.lat(), lng: evento.latLng.lng() };

    document.getElementById('ponto-lat').value = posicao.lat.toFixed(6);
    document.getElementById('ponto-lng').value = posicao.lng.toFixed(6);

    if (pinoEscolhido === null) {
      pinoEscolhido = new google.maps.marker.AdvancedMarkerElement({
        map: mapa,
        position: posicao,
        title: 'Ponto escolhido',
      });
    } else {
      pinoEscolhido.position = posicao;
    }

    campoNome.value = '';
    painel.hidden = false;
    sugerirNomeDoLugar(posicao, campoNome);
  });
}

async function sugerirNomeDoLugar(posicao, campoNome) {
  try {
    const resposta = await google.maps.places.Place.searchNearby({
      fields: ['displayName'],
      locationRestriction: { center: posicao, radius: 150 },
      maxResultCount: 1,
      rankPreference: google.maps.places.SearchNearbyRankPreference.DISTANCE,
      language: 'pt-BR',
    });

    if (resposta.places.length > 0 && campoNome.value === '') {
      campoNome.value = resposta.places[0].displayName;
    }
  } catch (erro) {
    campoNome.placeholder = 'Nome do lugar (opcional)';
  }
}
