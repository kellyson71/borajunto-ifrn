(function () {
  var CHAVE = 'borajunto-acessibilidade';
  var raiz = document.documentElement;

  function ler() {
    try {
      return JSON.parse(localStorage.getItem(CHAVE)) || {};
    } catch (erro) {
      return {};
    }
  }

  function carregarVlibras() {
    if (document.getElementById('vlibras-script')) {
      return;
    }
    var caixa = document.createElement('div');
    caixa.setAttribute('vw', '');
    caixa.className = 'enabled';
    caixa.innerHTML = '<div vw-access-button class="active"></div><div vw-plugin-wrapper><div class="vw-plugin-top-wrapper"></div></div>';
    document.body.appendChild(caixa);
    var script = document.createElement('script');
    script.id = 'vlibras-script';
    script.src = 'https://vlibras.gov.br/app/vlibras-plugin.js';
    script.onload = function () {
      new window.VLibras.Widget('https://vlibras.gov.br/app');
    };
    document.body.appendChild(script);
  }

  function pintarBarra() {
    var meta = document.querySelector('meta[name="theme-color"]');
    var elemento = document.elementFromPoint(innerWidth / 2, 20);
    while (elemento && getComputedStyle(elemento).backgroundColor === 'rgba(0, 0, 0, 0)') {
      elemento = elemento.parentElement;
    }
    if (!meta || !elemento || elemento.closest('dialog') || getComputedStyle(elemento).backgroundColor === meta.content) {
      return;
    }
    meta.content = getComputedStyle(elemento).backgroundColor;
    var antiga = document.querySelector('.faixa-do-topo');
    if (antiga) {
      antiga.remove();
    }
    var faixa = document.createElement('div');
    faixa.className = 'faixa-do-topo';
    faixa.style.background = meta.content;
    document.body.appendChild(faixa);
  }

  function aplicar(opcoes) {
    var nomes = ['texto', 'contraste', 'movimento', 'links', 'foco', 'espacamento', 'fonte'];
    nomes.forEach(function (nome) {
      if (opcoes[nome]) {
        raiz.setAttribute('data-a11y-' + nome, opcoes[nome]);
      } else {
        raiz.removeAttribute('data-a11y-' + nome);
      }
    });
    if (document.body) {
      pintarBarra();
    }
    if (opcoes.libras && document.body) {
      carregarVlibras();
    }
  }

  window.acessibilidade = {
    ler: ler,
    aplicar: aplicar,
    salvar: function (opcoes) {
      localStorage.setItem(CHAVE, JSON.stringify(opcoes));
      aplicar(opcoes);
    },
    limpar: function () {
      localStorage.removeItem(CHAVE);
      aplicar({});
    },
  };

  aplicar(ler());
  document.addEventListener('DOMContentLoaded', function () {
    aplicar(ler());
  });
  addEventListener('load', pintarBarra);
  addEventListener('scroll', pintarBarra);
})();
