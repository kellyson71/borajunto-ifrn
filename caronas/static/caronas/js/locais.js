const configuracao = JSON.parse(document.getElementById('maps-config').textContent);

const LOCAIS = ['origem', 'destino', 'ponto_encontro'];

const NOMES = {
  origem: 'a origem',
  destino: 'o destino',
  ponto_encontro: 'o ponto de encontro',
};

const modal = document.getElementById('modal-mapa');
const botaoConfirmar = document.getElementById('confirmar-local');

let mapaDoModal = null;
let pinoDoModal = null;
let localDoModal = null;
let posicaoEscolhida = null;

for (const nome of LOCAIS) {
  const campo = document.getElementById('id_' + nome);
  campo.addEventListener('input', function () {
    document.getElementById('id_' + nome + '_lat').value = '';
    document.getElementById('id_' + nome + '_lng').value = '';
    atualizarBotaoDoMapa(nome);
  });
}

function iniciarLocais() {
  for (const nome of LOCAIS) {
    prepararCampo(nome);
    prepararBotaoDoMapa(nome);
    atualizarBotaoDoMapa(nome);
  }

  document.getElementById('fechar-modal').addEventListener('click', function () {
    modal.close();
  });

  document.getElementById('minha-localizacao').addEventListener('click', usarMinhaLocalizacao);

  botaoConfirmar.addEventListener('click', function () {
    salvarCoordenadas(localDoModal, posicaoEscolhida.lat, posicaoEscolhida.lng);
    preencherTextoSeVazio(localDoModal, posicaoEscolhida);
    modal.close();
  });
}

async function preencherTextoSeVazio(nome, posicao) {
  const campo = document.getElementById('id_' + nome);

  if (campo.value.trim() !== '') {
    tirarErroDoCampo(nome);
    return;
  }

  campo.value = 'Local marcado no mapa';
  tirarErroDoCampo(nome);

  try {
    const pedido = {
      fields: ['displayName'],
      locationRestriction: { center: posicao, radius: 150 },
      maxResultCount: 1,
      rankPreference: google.maps.places.SearchNearbyRankPreference.DISTANCE,
      language: 'pt-BR',
    };

    const resposta = await google.maps.places.Place.searchNearby(pedido);

    if (resposta.places.length > 0 && campo.value === 'Local marcado no mapa') {
      campo.value = 'Perto de ' + resposta.places[0].displayName;
    }
  } catch (erro) {
    return;
  }
}

function tirarErroDoCampo(nome) {
  const caixa = document.getElementById('id_' + nome).closest('.campo');
  caixa.classList.remove('invalido');

  const bloco = caixa.parentElement;
  for (const erro of bloco.querySelectorAll('.erro')) {
    erro.remove();
  }
}

function lerCoordenadas(nome) {
  const latitude = document.getElementById('id_' + nome + '_lat').value;
  const longitude = document.getElementById('id_' + nome + '_lng').value;

  if (latitude === '' || longitude === '') {
    return null;
  }

  return { lat: Number(latitude), lng: Number(longitude) };
}

function salvarCoordenadas(nome, latitude, longitude) {
  document.getElementById('id_' + nome + '_lat').value = latitude.toFixed(6);
  document.getElementById('id_' + nome + '_lng').value = longitude.toFixed(6);
  atualizarBotaoDoMapa(nome);
}

function prepararBotaoDoMapa(nome) {
  const botao = document.querySelector('[data-abrir-mapa="' + nome + '"]');
  botao.addEventListener('click', function () {
    abrirModal(nome);
  });
}

function atualizarBotaoDoMapa(nome) {
  const botao = document.querySelector('[data-abrir-mapa="' + nome + '"]');

  if (lerCoordenadas(nome)) {
    botao.classList.add('marcado');
    botao.title = 'Marcado no mapa. Toque para mudar.';
  } else {
    botao.classList.remove('marcado');
    botao.title = 'Marcar no mapa';
  }
}

function abrirModal(nome) {
  localDoModal = nome;
  document.getElementById('nome-do-local').textContent = NOMES[nome];

  if (mapaDoModal === null) {
    criarMapaDoModal();
  }

  posicaoEscolhida = lerCoordenadas(nome);

  if (posicaoEscolhida) {
    colocarPino(posicaoEscolhida);
    mapaDoModal.setCenter(posicaoEscolhida);
    mapaDoModal.setZoom(17);
  } else {
    tirarPino();
    mapaDoModal.setCenter(centroInicial());
    mapaDoModal.setZoom(14);
  }

  document.getElementById('instrucao-modal').textContent = 'Toque no mapa para colocar o pino. Dá para arrastar e ajustar.';
  modal.showModal();
}

function centroInicial() {
  for (const nome of LOCAIS) {
    const coordenadas = lerCoordenadas(nome);
    if (coordenadas) {
      return coordenadas;
    }
  }
  return { lat: configuracao.centro_lat, lng: configuracao.centro_lng };
}

function criarMapaDoModal() {
  mapaDoModal = new google.maps.Map(document.getElementById('mapa-modal'), {
    mapId: 'DEMO_MAP_ID',
    disableDefaultUI: true,
    zoomControl: true,
    clickableIcons: false,
    gestureHandling: 'greedy',
  });

  mapaDoModal.addListener('click', function (evento) {
    const posicao = { lat: evento.latLng.lat(), lng: evento.latLng.lng() };
    colocarPino(posicao);
  });
}

function colocarPino(posicao) {
  posicaoEscolhida = posicao;
  botaoConfirmar.disabled = false;

  if (pinoDoModal) {
    pinoDoModal.position = posicao;
    pinoDoModal.map = mapaDoModal;
    return;
  }

  const desenho = new google.maps.marker.PinElement({
    background: '#4c47ed',
    borderColor: '#2d1cb6',
    glyphColor: '#ffffff',
  });

  pinoDoModal = new google.maps.marker.AdvancedMarkerElement({
    map: mapaDoModal,
    position: posicao,
    content: desenho,
    gmpDraggable: true,
  });

  pinoDoModal.addListener('dragend', function () {
    const novaPosicao = new google.maps.LatLng(pinoDoModal.position);
    posicaoEscolhida = { lat: novaPosicao.lat(), lng: novaPosicao.lng() };
  });
}

function usarMinhaLocalizacao() {
  const instrucao = document.getElementById('instrucao-modal');

  if (!navigator.geolocation) {
    instrucao.textContent = 'Seu navegador não informa a localização. Toque no mapa para marcar.';
    return;
  }

  instrucao.textContent = 'Procurando sua localização...';

  navigator.geolocation.getCurrentPosition(
    function (resultado) {
      const posicao = {
        lat: resultado.coords.latitude,
        lng: resultado.coords.longitude,
      };
      colocarPino(posicao);
      mapaDoModal.setCenter(posicao);
      mapaDoModal.setZoom(17);
      instrucao.textContent = 'Pronto. Se precisar, arraste o pino para ajustar.';
    },
    function () {
      instrucao.textContent = 'Não conseguimos sua localização. Toque no mapa para marcar.';
    },
    { enableHighAccuracy: true, timeout: 10000 }
  );
}

function tirarPino() {
  posicaoEscolhida = null;
  botaoConfirmar.disabled = true;

  if (pinoDoModal) {
    pinoDoModal.map = null;
  }
}

function prepararCampo(nome) {
  const campo = document.getElementById('id_' + nome);

  const lista = document.createElement('ul');
  lista.className = 'sugestoes';
  lista.hidden = true;
  campo.closest('.campo').after(lista);

  let sessao = null;
  let temporizador = null;

  campo.addEventListener('focus', function () {
    if (campo.value.trim().length < 3) {
      mostrarSugestoes([]);
    }
  });

  campo.addEventListener('input', function () {
    clearTimeout(temporizador);

    const texto = campo.value.trim();
    if (texto.length < 3) {
      mostrarSugestoes([]);
      return;
    }

    temporizador = setTimeout(function () {
      buscarSugestoes(texto);
    }, 400);
  });

  campo.addEventListener('keydown', function (evento) {
    if (evento.key === 'Escape') {
      fecharLista();
    }
  });

  document.addEventListener('click', function (evento) {
    const clicouNoCampo = evento.target === campo;
    const clicouNaLista = lista.contains(evento.target);
    if (!clicouNoCampo && !clicouNaLista) {
      fecharLista();
    }
  });

  async function buscarSugestoes(texto) {
    if (sessao === null) {
      sessao = new google.maps.places.AutocompleteSessionToken();
    }

    const graus = configuracao.raio / 111000;

    const pedido = {
      input: texto,
      sessionToken: sessao,
      language: 'pt-BR',
      region: 'br',
      locationRestriction: {
        north: configuracao.centro_lat + graus,
        south: configuracao.centro_lat - graus,
        east: configuracao.centro_lng + graus,
        west: configuracao.centro_lng - graus,
      },
    };

    let lugares = [];
    try {
      const resultado = await google.maps.places.AutocompleteSuggestion.fetchAutocompleteSuggestions(pedido);
      for (const sugestao of resultado.suggestions) {
        if (sugestao.placePrediction) {
          lugares.push(sugestao.placePrediction);
        }
      }
    } catch (erro) {
      lugares = [];
    }

    if (campo.value.trim() !== texto) {
      return;
    }

    mostrarSugestoes(lugares);
  }

  function mostrarSugestoes(lugares) {
    lista.innerHTML = '';

    lista.append(criarItemSugerido());

    const texto = campo.value.trim();
    if (texto.length >= 3 && lugares.length === 0) {
      const aviso = document.createElement('li');
      aviso.className = 'vazio';
      aviso.textContent = 'Não encontramos esse lugar.';
      lista.append(aviso);
    }

    const outrosLugares = [];
    for (const lugar of lugares) {
      const nomeDoLugar = lugar.text.text.toUpperCase();
      if (!nomeDoLugar.startsWith('IFRN')) {
        outrosLugares.push(lugar);
      }
    }

    for (const lugar of outrosLugares.slice(0, 4)) {
      const botao = document.createElement('button');
      botao.type = 'button';

      const nomePrincipal = document.createElement('strong');
      nomePrincipal.textContent = lugar.mainText ? lugar.mainText.text : lugar.text.text;

      const detalhe = document.createElement('span');
      detalhe.textContent = lugar.secondaryText ? lugar.secondaryText.text : '';

      botao.append(nomePrincipal, detalhe);
      botao.addEventListener('click', function () {
        escolherLugar(lugar);
      });

      const item = document.createElement('li');
      item.append(botao);
      lista.append(item);
    }

    lista.append(criarItemMarcarNoMapa());
    lista.hidden = false;
  }

  function criarItemSugerido() {
    const sugerido = configuracao.sugerido;

    const botao = document.createElement('button');
    botao.type = 'button';

    const nomePrincipal = document.createElement('strong');
    nomePrincipal.textContent = sugerido.nome;

    const detalhe = document.createElement('span');
    detalhe.textContent = sugerido.detalhe;

    botao.append(nomePrincipal, detalhe);
    botao.addEventListener('click', function () {
      fecharLista();
      campo.value = sugerido.nome;
      salvarCoordenadas(nome, sugerido.lat, sugerido.lng);
      tirarErroDoCampo(nome);
    });

    const item = document.createElement('li');
    item.append(botao);
    return item;
  }

  function criarItemMarcarNoMapa() {
    const botao = document.createElement('button');
    botao.type = 'button';
    botao.className = 'marcar-no-mapa';

    const icone = document.getElementById('icone-pin').content.cloneNode(true);

    const texto = document.createElement('span');
    texto.textContent = 'Não achou? Marcar no mapa';

    botao.append(icone, texto);
    botao.addEventListener('click', function () {
      fecharLista();
      abrirModal(nome);
    });

    const item = document.createElement('li');
    item.append(botao);
    return item;
  }

  async function escolherLugar(lugar) {
    fecharLista();

    try {
      const local = lugar.toPlace();
      await local.fetchFields({ fields: ['location'] });

      campo.value = lugar.mainText ? lugar.mainText.text : lugar.text.text;
      salvarCoordenadas(nome, local.location.lat(), local.location.lng());
      tirarErroDoCampo(nome);
      sessao = null;
    } catch (erro) {
      abrirModal(nome);
    }
  }

  function fecharLista() {
    lista.hidden = true;
    lista.innerHTML = '';
  }
}
