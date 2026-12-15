(function () {
  var script = document.currentScript;
  var url = script.dataset.url;
  var intervalo = 30000;
  var buscando = false;

  function aberto() {
    return document.querySelector('dialog[open]');
  }

  function mostrar(html) {
    var caixa = document.createElement('div');
    caixa.innerHTML = html.trim();
    var dialogo = caixa.querySelector('dialog');
    if (!dialogo || aberto() || dialogo.dataset.detalhe === location.pathname) return;
    document.body.appendChild(dialogo);
    dialogo.addEventListener('cancel', function (evento) {
      evento.preventDefault();
    });
    dialogo.querySelector('[data-aviso="continuar"]').addEventListener('submit', function (evento) {
      evento.preventDefault();
      var form = evento.target;
      form.querySelector('button').disabled = true;
      fetch(form.action, { method: 'POST', body: new FormData(form), credentials: 'same-origin' })
        .finally(function () {
          dialogo.close();
          dialogo.remove();
          verificar();
        });
    });
    dialogo.showModal();
  }

  function verificar() {
    if (buscando || document.hidden || aberto()) return;
    buscando = true;
    fetch(url, { credentials: 'same-origin', headers: { Accept: 'text/html' } })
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
