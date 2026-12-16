(function () {
  var script = document.currentScript;
  var url = script.dataset.url;
  var intervalo = 30000;
  var buscando = false;
  // Carona cujo aviso a pessoa fechou no próprio detalhe: não reabre enquanto estiver nessa página.
  var ignorar = null;

  function aberto() {
    return document.querySelector('dialog[open]');
  }

  function mostrar(html) {
    var caixa = document.createElement('div');
    caixa.innerHTML = html.trim();
    var dialogo = caixa.querySelector('dialog');
    if (!dialogo || aberto()) return;
    if (dialogo.dataset.detalhe === location.pathname) {
      dialogo.querySelector('a.aviso-ver').hidden = true;
      var fechar = dialogo.querySelector('[data-aviso="fechar"]');
      fechar.hidden = false;
      fechar.addEventListener('click', function () {
        ignorar = dialogo.dataset.carona;
        dialogo.close();
        dialogo.remove();
        verificar();
      });
    }
    document.body.appendChild(dialogo);
    dialogo.addEventListener('cancel', function (evento) {
      evento.preventDefault();
    });
    dialogo.querySelector('[data-aviso="continuar"]').addEventListener('submit', function (evento) {
      evento.preventDefault();
      var form = evento.target;
      var botao = form.querySelector('button');
      var erro = form.querySelector('.aviso-erro');
      botao.disabled = true;
      erro.hidden = true;
      fetch(form.action, { method: 'POST', body: new FormData(form), credentials: 'same-origin' })
        .then(function (resposta) {
          if (!resposta.ok) throw new Error(resposta.status);
          dialogo.close();
          dialogo.remove();
          // No detalhe da própria carona, recarrega para mostrar os dados novos.
          if (dialogo.dataset.detalhe === location.pathname) location.reload();
          else verificar();
        })
        .catch(function () {
          botao.disabled = false;
          erro.hidden = false;
        });
    });
    dialogo.showModal();
  }

  function verificar() {
    if (buscando || document.hidden || aberto()) return;
    buscando = true;
    var endereco = ignorar ? url + '?ignorar=' + encodeURIComponent(ignorar) : url;
    fetch(endereco, { credentials: 'same-origin', headers: { Accept: 'text/html' } })
      .then(function (resposta) {
        return resposta.status === 200 ? resposta.text() : '';
      })
      .then(function (html) {
        if (html) mostrar(html);
      })
      .catch(function () {})
      .finally(function () {
        buscando = false;
      });
  }

  verificar();
  setInterval(verificar, intervalo);
  document.addEventListener('visibilitychange', verificar);
})();
