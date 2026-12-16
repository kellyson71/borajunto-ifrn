// Sugestões do Google Maps na origem e no destino da busca. Escolher uma guarda as coordenadas,
// e a busca passa a achar também as caronas perto do lugar.
const configuracao = JSON.parse(document.getElementById('maps-config').textContent);

function iniciarBusca() {
  for (const nome of ['origem', 'destino']) {
    const campo = document.getElementById('id_' + nome);
    const lat = document.getElementById('id_' + nome + '_lat');
    const lng = document.getElementById('id_' + nome + '_lng');
    const lista = document.createElement('ul');
    lista.className = 'sugestoes';
    lista.hidden = true;
    campo.closest('.local-busca').append(lista);

    let espera = null;
    campo.addEventListener('input', function () {
      lat.value = lng.value = '';
      lista.hidden = true;
      clearTimeout(espera);
      const texto = campo.value.trim();
      const locais = texto ? sugestoesLocais(texto) : [];
      if (locais.length) {
        lista.replaceChildren(...locais.map(ponto => itemLocal(ponto, () => {
          campo.value = ponto.nome;
          lat.value = ponto.lat;
          lng.value = ponto.lng;
          lista.hidden = true;
        })));
        lista.hidden = false;
      } else if (texto.length >= 3) {
        espera = setTimeout(() => sugerir(campo, lat, lng, lista).catch(() => { lista.hidden = true; }), 400);
      }
    });
    document.addEventListener('click', (evento) => {
      if (evento.target !== campo) lista.hidden = true;
    });
  }
}

async function sugerir(campo, lat, lng, lista) {
  const texto = campo.value.trim();
  await carregarMaps();
  if (campo.value.trim() !== texto) return;
  const graus = configuracao.raio / 111000;
  const { suggestions } = await google.maps.places.AutocompleteSuggestion.fetchAutocompleteSuggestions({
    input: campo.value.trim(),
    language: 'pt-BR',
    region: 'br',
    locationRestriction: {
      north: configuracao.centro_lat + graus, south: configuracao.centro_lat - graus,
      east: configuracao.centro_lng + graus, west: configuracao.centro_lng - graus,
    },
  });

  if (campo.value.trim() !== texto) return;
  const lugares = lugaresDaRegiao(suggestions, configuracao.estados).slice(0, 5);
  lista.innerHTML = '';
  for (const lugar of lugares) {
    const botao = document.createElement('button');
    botao.type = 'button';
    botao.innerHTML = '<strong></strong><span></span>';
    botao.firstChild.textContent = lugar.mainText.text;
    botao.lastChild.textContent = lugar.secondaryText ? lugar.secondaryText.text : '';
    botao.addEventListener('click', async function () {
      campo.value = lugar.mainText.text;
      const local = lugar.toPlace();
      await local.fetchFields({ fields: ['location'] });
      lat.value = local.location.lat().toFixed(6);
      lng.value = local.location.lng().toFixed(6);
    });
    const item = document.createElement('li');
    item.append(botao);
    lista.append(item);
  }
  lista.hidden = lugares.length === 0;
}
