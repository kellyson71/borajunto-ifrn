const UFS = [
  'AC', 'AL', 'AP', 'AM', 'BA', 'CE', 'DF', 'ES', 'GO', 'MA', 'MT', 'MS', 'MG', 'PA',
  'PB', 'PR', 'PE', 'PI', 'RJ', 'RN', 'RS', 'RO', 'RR', 'SC', 'SP', 'SE', 'TO',
];

const NOMES_DOS_ESTADOS = {
  'rio grande do norte': 'RN',
  'ceara': 'CE',
  'paraiba': 'PB',
};

function semAcento(texto) {
  return texto.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
}
function estadoDaSugestao(lugar) {
  const texto = lugar.secondaryText ? lugar.secondaryText.text : lugar.text.text;

  const siglas = [...texto.matchAll(/(?:^|[\s-])([A-Z]{2})(?=,|$)/g)]
    .map((encontrado) => encontrado[1])
    .filter((sigla) => UFS.includes(sigla));
  if (siglas.length > 0) {
    return siglas[siglas.length - 1];
  }

  const normalizado = semAcento(texto);
  for (const [nome, sigla] of Object.entries(NOMES_DOS_ESTADOS)) {
    if (normalizado.includes(nome)) {
      return sigla;
    }
  }
  return null;
}
function lugaresDaRegiao(sugestoes, estados) {
  const lugares = [];
  for (const sugestao of sugestoes) {
    const lugar = sugestao.placePrediction;
    if (!lugar) {
      continue;
    }
    const estado = estadoDaSugestao(lugar);
    if (estado === null || estados.includes(estado)) {
      lugares.push(lugar);
    }
  }
  return lugares;
}

let carregamentoMaps;

function carregarMaps() {
  if (!carregamentoMaps) {
    carregamentoMaps = new Promise((resolve, reject) => {
      const script = document.createElement('script');
      window.mapsPronto = resolve;
      script.onerror = () => {
        carregamentoMaps = null;
        script.remove();
        reject(new Error('Google Maps indisponível'));
      };
      const chave = encodeURIComponent(configuracao.chave);
      script.src = 'https://maps.googleapis.com/maps/api/js?key=' + chave +
        '&libraries=places,marker&language=pt-BR&region=BR&loading=async&callback=mapsPronto';
      document.head.append(script);
    });
  }
  return carregamentoMaps;
}

function sugestoesLocais(texto) {
  const busca = semAcento(texto.trim());
  const resultados = new Map();
  for (const ponto of [...configuracao.recentes, ...configuracao.pontos]) {
    const termos = [ponto.nome, ponto.apelidos, ponto.bairro].filter(Boolean).map(semAcento);
    if (busca ? !termos.some(t => t.includes(busca)) : !ponto.detalhe && !ponto.nome.startsWith('IFRN')) continue;
    const chave = ponto.lat + ',' + ponto.lng;
    if (!resultados.has(chave)) resultados.set(chave, ponto);
  }
  const prioridade = p => semAcento(p.nome) === busca ? 0 : semAcento(p.nome).startsWith(busca) ? 1 : 2;
  return [...resultados.values()].sort((a, b) => prioridade(a) - prioridade(b)).slice(0, 5);
}

function itemLocal(ponto, selecionar) {
  const item = document.createElement('li');
  const botao = document.createElement('button');
  botao.type = 'button';
  botao.innerHTML = '<strong></strong><span></span>';
  botao.firstChild.textContent = ponto.nome;
  botao.lastChild.textContent = ponto.detalhe || (ponto.bairro || 'Pau dos Ferros') + ' · © OpenStreetMap';
  botao.addEventListener('click', () => selecionar(ponto));
  item.append(botao);
  return item;
}
