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
