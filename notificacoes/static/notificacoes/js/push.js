(function () {
  var chave = document.getElementById('push');
  if (!chave) {
    return;
  }
  if (!('PushManager' in window) || Notification.permission === 'denied') {
    chave.closest('label').remove();
    return;
  }

  function salvar(tipo, inscricao) {
    return fetch(chave.dataset.url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        status_type: tipo,
        subscription: inscricao.toJSON(),
        browser: 'web',
        user_agent: navigator.userAgent,
      }),
    });
  }

  function chaveDoServidor() {
    var base64 = chave.dataset.chave.replace(/-/g, '+').replace(/_/g, '/');
    return Uint8Array.from(atob(base64), function (letra) {
      return letra.charCodeAt(0);
    });
  }

  navigator.serviceWorker.ready.then(function (registro) {
    registro.pushManager.getSubscription().then(function (inscricao) {
      chave.checked = Boolean(inscricao) && Notification.permission === 'granted';
    });

    chave.addEventListener('change', function () {
      chave.disabled = true;
      var pedido = chave.checked
        ? registro.pushManager
            .subscribe({ userVisibleOnly: true, applicationServerKey: chaveDoServidor() })
            .then(function (inscricao) {
              return salvar('subscribe', inscricao);
            })
        : registro.pushManager.getSubscription().then(function (inscricao) {
            return inscricao && salvar('unsubscribe', inscricao).then(function () {
              return inscricao.unsubscribe();
            });
          });
      pedido
        .catch(function () {
          chave.checked = false;
        })
        .finally(function () {
          chave.disabled = false;
        });
    });
  });
})();
