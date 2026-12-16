(function () {
  var ALVOS = 'a[href], button:not(:disabled), summary, label';

  document.addEventListener('pointerdown', function (evento) {
    var alvo = evento.target.closest(ALVOS);
    if (!alvo || (alvo.tagName === 'LABEL' && !alvo.querySelector('input:not(:disabled)'))) {
      return;
    }
    var inicio = Date.now();
    alvo.classList.add('pressionado');

    function soltar() {
      removeEventListener('pointerup', soltar);
      removeEventListener('pointercancel', soltar);
      setTimeout(function () {
        alvo.classList.remove('pressionado');
      }, Math.max(0, 150 - (Date.now() - inicio)));
    }

    addEventListener('pointerup', soltar);
    addEventListener('pointercancel', soltar);
  }, { passive: true });

  addEventListener('pageshow', function () {
    document.querySelectorAll('.pressionado').forEach(function (elemento) {
      elemento.classList.remove('pressionado');
    });
  });
})();
