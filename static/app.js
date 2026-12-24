/* Minhas Finanças — Interatividade do Hexágono em relevo e formulários.
   Progressivo: todos os links e formulários funcionam sem JS. */
(function () {
  "use strict";

  // 1. Destaque suave das pétalas brancas, anel cromático e medalhão central
  var workspace = document.querySelector("[data-hex-workspace]");
  if (workspace) {
    var bladesGroup = workspace.querySelector("[data-hex-blades]");
    var ringGroup = workspace.querySelector("[data-hex-ring-group]");
    var petals = workspace.querySelectorAll("[data-hex-trigger]");
    var ringSegs = workspace.querySelectorAll("[data-hex-ring-seg]");
    var centerBox = workspace.querySelector("[data-hex-center]");
    var centerRim = workspace.querySelector("[data-hex-rim]");
    var hexAura = workspace.querySelector("[data-hex-aura]");
    var centerLabel = workspace.querySelector("[data-hex-center-label]");
    var centerValue = workspace.querySelector("[data-hex-center-value]");
    var centerMeta = workspace.querySelector("[data-hex-center-meta]");

    var saldoPadrao = workspace.getAttribute("data-saldo") || "R$ 0,00";
    var saldoPositivo = workspace.getAttribute("data-saldo-positivo") !== "false";
    var periodoTexto = workspace.getAttribute("data-periodo") === "Anual" ? "Saldo do ano" : "Saldo do mês";
    var petalMap = {};

    for (var m = 0; m < petals.length; m += 1) {
      petalMap[petals[m].getAttribute("data-hex-trigger")] = petals[m];
    }

    function limparDestaque() {
      if (bladesGroup) bladesGroup.classList.remove("has-zoom");
      if (ringGroup) ringGroup.classList.remove("has-zoom");
      for (var i = 0; i < petals.length; i += 1) {
        petals[i].classList.remove("is-zoomed");
      }
      for (var r = 0; r < ringSegs.length; r += 1) {
        ringSegs[r].classList.remove("is-active");
      }
      if (centerRim) centerRim.removeAttribute("data-accent");
      if (hexAura) hexAura.removeAttribute("data-accent");
      if (centerBox) centerBox.classList.remove("is-previewing");
      if (centerLabel && centerValue && centerMeta) {
        centerLabel.textContent = periodoTexto;
        centerValue.textContent = saldoPadrao;
        centerValue.classList.toggle("is-negative", !saldoPositivo);
        centerMeta.textContent = "Toque p/ abrir";
      }
    }

    function destacarPetala(id) {
      var petal = petalMap[id];
      if (!petal) return;

      if (bladesGroup) bladesGroup.classList.add("has-zoom");
      if (ringGroup) ringGroup.classList.add("has-zoom");

      for (var i = 0; i < petals.length; i += 1) {
        petals[i].classList.toggle("is-zoomed", petals[i] === petal);
      }
      for (var r = 0; r < ringSegs.length; r += 1) {
        ringSegs[r].classList.toggle(
          "is-active",
          ringSegs[r].getAttribute("data-hex-ring-seg") === id
        );
      }

      if (centerRim) centerRim.setAttribute("data-accent", id);
      if (hexAura) hexAura.setAttribute("data-accent", id);
      if (centerBox) centerBox.classList.add("is-previewing");
      if (centerLabel && centerValue && centerMeta) {
        centerLabel.textContent = petal.getAttribute("data-hex-title") || "";
        centerValue.textContent = petal.getAttribute("data-hex-total") || "";
        centerValue.classList.remove("is-negative");
        centerMeta.textContent = "Abrir função →";
      }
    }

    for (var p = 0; p < petals.length; p += 1) {
      petals[p].addEventListener("pointerenter", function () {
        destacarPetala(this.getAttribute("data-hex-trigger"));
      });
      petals[p].addEventListener("focus", function () {
        destacarPetala(this.getAttribute("data-hex-trigger"));
      });
      petals[p].addEventListener("touchstart", function () {
        destacarPetala(this.getAttribute("data-hex-trigger"));
      }, { passive: true });
      petals[p].addEventListener("blur", function () {
        limparDestaque();
      });
    }

    var svg = workspace.querySelector(".hex-svg");
    if (svg) {
      svg.addEventListener("pointerleave", function () {
        limparDestaque();
      });
    }
  }

  // 2. Auto-ocultar avisos de sucesso
  var avisos = document.querySelectorAll(".aviso-sucesso");
  if (avisos.length) {
    window.setTimeout(function () {
      for (var i = 0; i < avisos.length; i += 1) {
        avisos[i].classList.add("aviso-saindo");
      }
    }, 6000);
  }

  // 3. Sheet de adicionar (acessibilidade)
  var adicionarSheet = document.querySelector("[data-add-sheet]");
  if (adicionarSheet) {
    var fecharSheet = adicionarSheet.querySelector(".adicionar-fechar");
    var focaveis = adicionarSheet.querySelectorAll("a[href], button:not([disabled])");
    if (fecharSheet) fecharSheet.focus();

    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && fecharSheet) {
        event.preventDefault();
        fecharSheet.click();
        return;
      }
      if (event.key !== "Tab" || focaveis.length === 0) return;
      var primeiro = focaveis[0];
      var ultimo = focaveis[focaveis.length - 1];
      if (event.shiftKey && document.activeElement === primeiro) {
        event.preventDefault();
        ultimo.focus();
      } else if (!event.shiftKey && document.activeElement === ultimo) {
        event.preventDefault();
        primeiro.focus();
      }
    });
  }

  // 4. Filtro de busca de categoria nos formulários
  var buscasCategoria = document.querySelectorAll("[data-category-search]");
  for (var buscaIndex = 0; buscaIndex < buscasCategoria.length; buscaIndex += 1) {
    buscasCategoria[buscaIndex].addEventListener("input", function () {
      var termo = this.value.trim().toLocaleLowerCase("pt-BR")
        .normalize("NFD").replace(/[\u0300-\u036f]/g, "");
      var grupoCategoria = this.closest(".grupo");
      var opcoes = grupoCategoria.querySelectorAll(".opcao");
      var totalVisivel = 0;
      for (var opcaoIndex = 0; opcaoIndex < opcoes.length; opcaoIndex += 1) {
        var nome = opcoes[opcaoIndex].textContent.toLocaleLowerCase("pt-BR")
          .normalize("NFD").replace(/[\u0300-\u036f]/g, "");
        opcoes[opcaoIndex].hidden = nome.indexOf(termo) === -1;
        if (!opcoes[opcaoIndex].hidden) totalVisivel += 1;
      }
      var semResultados = grupoCategoria.querySelector("[data-category-empty]");
      if (semResultados) semResultados.hidden = totalVisivel > 0;
    });
  }

  // 5. Formatação BRL ao sair do campo de valor
  function formatarValor(texto) {
    var limpo = texto.replace(/R\$/g, "").replace(/\s/g, "");
    if (!limpo) return "";
    var normalizado = limpo;
    if (/^\d{1,3}(\.\d{3})+(,\d{1,2})?$/.test(limpo)) {
      normalizado = limpo.replace(/\./g, "").replace(",", ".");
    } else if (/^\d{1,9}(,\d{1,2})?$/.test(limpo)) {
      normalizado = limpo.replace(",", ".");
    } else if (!/^\d{1,9}(\.\d{1,2})?$/.test(limpo)) {
      return texto;
    }
    var numero = Number(normalizado);
    if (!isFinite(numero) || numero <= 0) return texto;
    return numero.toLocaleString("pt-BR", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2
    });
  }

  var camposValor = document.querySelectorAll('input[name="valor"], input[name="valor_total"]');
  for (var v = 0; v < camposValor.length; v += 1) {
    camposValor[v].addEventListener("blur", function () {
      this.value = formatarValor(this.value);
    });
  }

  // 6. Evita envio duplicado de formulários
  var formularios = document.querySelectorAll("form");
  for (var f = 0; f < formularios.length; f += 1) {
    var botaoEnvio = formularios[f].querySelector('button[type="submit"]');
    if (botaoEnvio) {
      botaoEnvio.setAttribute("data-texto-original", botaoEnvio.textContent);
    }
    formularios[f].addEventListener("invalid", function () {
      var botao = this.querySelector('button[type="submit"]');
      if (botao) {
        botao.disabled = false;
        botao.removeAttribute("aria-busy");
        botao.textContent = botao.getAttribute("data-texto-original");
      }
    }, true);
    formularios[f].addEventListener("submit", function () {
      var botao = this.querySelector('button[type="submit"]');
      if (botao) {
        botao.disabled = true;
        botao.setAttribute("aria-busy", "true");
        botao.textContent = botao.getAttribute("data-enviando") || "Salvando...";
      }
    });
  }

  // 7. Menu radial: a tecla Esc fecha e devolve o foco ao botão
  var menuRadial = document.querySelector("[data-menu-radial]");
  if (menuRadial) {
    menuRadial.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && menuRadial.open) {
        menuRadial.open = false;
        menuRadial.querySelector("summary").focus();
      }
    });
  }
})();
