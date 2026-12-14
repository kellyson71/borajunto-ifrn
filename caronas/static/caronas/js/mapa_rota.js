const dadosDoMapa = JSON.parse(document.getElementById('mapa-config').textContent);

function mostrarMapaDaRota() {
  const mapa = new google.maps.Map(document.getElementById('mapa-rota'), {
    mapId: 'DEMO_MAP_ID',
    disableDefaultUI: true,
    zoomControl: true,
    clickableIcons: false,
  });

  const caminho = google.maps.geometry.encoding.decodePath(dadosDoMapa.polyline);

  new google.maps.Polyline({
    map: mapa,
    path: caminho,
    strokeColor: '#4c47ed',
    strokeWeight: 5,
  });

  colocarMarcador(mapa, dadosDoMapa.origem, 'A', 'Origem');
  colocarMarcador(mapa, dadosDoMapa.ponto_encontro, 'P', 'Ponto de encontro');
  colocarMarcador(mapa, dadosDoMapa.destino, 'B', 'Destino');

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
  for (const ponto of caminho) {
    limites.extend(ponto);
  }
  mapa.fitBounds(limites, 30);
}

function colocarMarcador(mapa, posicao, letra, titulo) {
  const pino = new google.maps.marker.PinElement({
    glyphText: letra,
    glyphColor: '#ffffff',
    background: '#4c47ed',
    borderColor: '#2d1cb6',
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
    glyphColor: '#4c47ed',
    background: '#ffffff',
    borderColor: '#4c47ed',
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
