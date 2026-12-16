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
    if (!dialogo || aberto()) return;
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
