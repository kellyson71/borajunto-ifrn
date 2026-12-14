const botaoInverter = document.getElementById('inverter');

function trocarValores(idA, idB) {
  const campoA = document.getElementById(idA);
  const campoB = document.getElementById(idB);

  const valorDeA = campoA.value;
  campoA.value = campoB.value;
  campoB.value = valorDeA;
}

botaoInverter.addEventListener('click', function () {
  trocarValores('id_origem', 'id_destino');

  if (document.getElementById('id_origem_lat')) {
    trocarValores('id_origem_lat', 'id_destino_lat');
    trocarValores('id_origem_lng', 'id_destino_lng');
  }

  document.getElementById('id_ponto_encontro').value = '';
  document.getElementById('id_ponto_encontro_lat').value = '';
  document.getElementById('id_ponto_encontro_lng').value = '';
  if (typeof atualizarBotaoDoMapa === 'function') {
    atualizarBotaoDoMapa('origem');
    atualizarBotaoDoMapa('destino');
    atualizarBotaoDoMapa('ponto_encontro');
  }
});
