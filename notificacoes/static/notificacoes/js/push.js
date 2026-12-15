(function () {
  var dados = document.currentScript.dataset;
  var chave = document.getElementById('push');
  var pedido = document.getElementById('pedir-push');
  if (!('PushManager' in window) || Notification.permission === 'denied') {
    if (chave) {
      chave.closest('label').remove();
    }
    return;
  }

  function salvar(tipo, inscricao) {
    return fetch(dados.url, {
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
    var base64 = dados.chave.replace(/-/g, '+').replace(/_/g, '/');
    return Uint8Array.from(atob(base64), function (letra) {
      return letra.charCodeAt(0);
    });
  }

  navigator.serviceWorker.ready.then(function (registro) {
    function ativar() {
      return registro.pushManager
        .subscribe({ userVisibleOnly: true, applicationServerKey: chaveDoServidor() })
        .then(function (inscricao) {
          return salvar('subscribe', inscricao);
        });
    }

    function desativar() {
      return registro.pushManager.getSubscription().then(function (inscricao) {
        return inscricao && salvar('unsubscribe', inscricao).then(function () {
          return inscricao.unsubscribe();
        });
      });
    }

    registro.pushManager.getSubscription().then(function (inscricao) {
      var ativo = Boolean(inscricao) && Notification.permission === 'granted';
      if (chave) {
        chave.checked = ativo;
      }
      if (!ativo && !localStorage.getItem('borajunto-push') && !sessionStorage.getItem('borajunto-push')) {
        pedido.showModal();
      }
    });

    pedido.querySelector('[value=ativar]').addEventListener('click', ativar);
    pedido.addEventListener('close', function () {
      if (pedido.returnValue === 'nunca') {
        localStorage.setItem('borajunto-push', 'nunca');
      }
      sessionStorage.setItem('borajunto-push', 'perguntado');
    });

    if (chave) {
      chave.addEventListener('change', function () {
        chave.disabled = true;
        (chave.checked ? ativar() : desativar())
          .catch(function () {
            chave.checked = false;
          })
          .finally(function () {
            chave.disabled = false;
          });
      });
    }
  });
})();
