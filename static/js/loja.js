/*
  Arcana Crochet — store behaviors.
  Everything here is progressive enhancement: without JavaScript the pages still work
  (forms submit normally, the variation picker becomes a <select>).
  No inline JS/CSS because of the Content-Security-Policy.
*/
(() => {
  "use strict";

  document.documentElement.classList.add("js");

  const $ = (seletor, raiz = document) => raiz.querySelector(seletor);
  const $$ = (seletor, raiz = document) => Array.from(raiz.querySelectorAll(seletor));
  const reais = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
  const brl = (centavos) => reais.format(centavos / 100);
  const lerJSON = (id) => {
    const el = document.getElementById(id);
    return el ? JSON.parse(el.textContent) : null;
  };

  /* --- Carousels ------------------------------------------------------- */
  function iniciarCarrosseis(raiz = document) {
    $$("[data-carrossel]", raiz).forEach((carrossel) => {
      if (carrossel.dataset.pronto) return;
      carrossel.dataset.pronto = "1";
      const trilho = $("[data-trilho]", carrossel);
      const anterior = $("[data-anterior]", carrossel);
      const proximo = $("[data-proximo]", carrossel);
      if (!trilho || !anterior || !proximo) return;

      const atualizar = () => {
        const fim = trilho.scrollWidth - trilho.clientWidth - 2;
        anterior.disabled = trilho.scrollLeft <= 2;
        proximo.disabled = trilho.scrollLeft >= fim;
        const semRolagem = trilho.scrollWidth <= trilho.clientWidth + 2;
        anterior.parentElement.hidden = semRolagem;
      };
      const rolar = (direcao) =>
        trilho.scrollBy({ left: direcao * trilho.clientWidth * 0.9, behavior: "smooth" });

      anterior.addEventListener("click", () => rolar(-1));
      proximo.addEventListener("click", () => rolar(1));
      trilho.addEventListener("scroll", atualizar, { passive: true });
      window.addEventListener("resize", atualizar);
      atualizar();
    });
  }

  /* --- Product gallery ------------------------------------------------- */
  function iniciarGaleria() {
    const galeria = $("[data-galeria]");
    if (!galeria) return;
    const slides = $$("[data-slide]", galeria);
    const miniaturas = $$("[data-miniatura]", galeria);

    const mostrar = (indice) => {
      slides.forEach((slide, i) => {
        slide.classList.toggle("ativo", i === indice);
        if (i !== indice && slide.tagName === "VIDEO") slide.pause();
      });
      miniaturas.forEach((botao) =>
        botao.setAttribute("aria-current", String(Number(botao.dataset.miniatura) === indice))
      );
    };
    miniaturas.forEach((botao) =>
      botao.addEventListener("click", () => mostrar(Number(botao.dataset.miniatura)))
    );

    // Swipe on the main photo
    let inicioX = null;
    const principal = $(".galeria__principal", galeria);
    principal?.addEventListener("touchstart", (e) => (inicioX = e.touches[0].clientX), { passive: true });
    principal?.addEventListener("touchend", (e) => {
      if (inicioX === null || slides.length < 2) return;
      const delta = e.changedTouches[0].clientX - inicioX;
      inicioX = null;
      if (Math.abs(delta) < 40) return;
      const atual = slides.findIndex((s) => s.classList.contains("ativo"));
      mostrar((atual + (delta < 0 ? 1 : -1) + slides.length) % slides.length);
    });
  }

  /* --- Prices (same rules as apps/core/precos.py) --------------------- */
  function calcularPrecos(centavos, regras) {
    const pix = Math.round((centavos * (100 - regras.pix)) / 100);
    let vezes = 1;
    for (let n = regras.parcelas; n >= 1; n--) {
      if (centavos / n >= regras.minima) {
        vezes = n;
        break;
      }
    }
    const opcoes = [];
    for (let n = 1; n <= vezes; n++) opcoes.push([n, Math.ceil(centavos / n)]);
    return { pix, vezes, parcela: Math.ceil(centavos / vezes), opcoes };
  }

  /* --- Variation picker (color and size) ------------------------------- */
  function iniciarSeletorVariacao() {
    const form = $("[data-compra]");
    const variacoes = lerJSON("dados-variacoes");
    const regras = lerJSON("regras-preco");
    if (!form || !variacoes || !regras) return;

    const select = $("[data-select-variacao]", form);
    const amostras = $("[data-seletor-amostras]", form);
    const simples = $("[data-seletor-simples]", form);
    const cores = $$("[data-cor]", form);
    const tamanhos = $$("[data-tamanho]", form);
    const quantidade = $("#quantidade", form);
    const botoes = $$("[data-botao-comprar]", form);
    const estoque = $("[data-estoque]", form);

    if (amostras && simples && (cores.length || tamanhos.length)) {
      amostras.hidden = false;
      simples.hidden = true;
    }

    const disponivel = (v) => regras.sobEncomenda || v.disponivel > 0;
    const escolhido = (lista) => lista.find((r) => r.checked)?.value ?? "";

    const atualizarPrecos = (centavos) => {
      const p = calcularPrecos(centavos, regras);
      const set = (sel, texto) => $$(sel, form).forEach((el) => (el.textContent = texto));
      set("[data-preco]", brl(centavos));
      set("[data-preco-pix]", brl(p.pix));
      set(
        "[data-parcelas]",
        p.vezes === 1 ? "à vista no cartão" : `${p.vezes}x de ${brl(p.parcela)} sem juros`
      );
      const lista = $("[data-lista-parcelas]", form);
      if (lista) {
        lista.replaceChildren(
          ...p.opcoes.map(([n, valor]) => {
            const li = document.createElement("li");
            li.textContent = `${n}x de ${brl(valor)} sem juros`;
            return li;
          })
        );
      }
    };

    const mensagemEstoque = (v) => {
      if (!estoque || regras.sobEncomenda) return;
      let texto;
      let icone = "#i-pacote";
      if (!v || v.disponivel <= 0) {
        texto = "Esta opção está esgotada no momento.";
        icone = "#i-fechar";
      } else if (v.disponivel === 1) {
        texto = "Peça única: só existe esta.";
        icone = "#i-brilho";
      } else if (v.disponivel <= 3) {
        texto = `Últimas ${v.disponivel} unidades, pronta para enviar.`;
      } else {
        texto = "Pronta para enviar.";
      }
      estoque.innerHTML = "";
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      svg.setAttribute("class", "icone text-turquesa");
      svg.setAttribute("aria-hidden", "true");
      const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
      use.setAttribute("href", icone);
      svg.append(use);
      const span = document.createElement("span");
      span.textContent = texto;
      estoque.append(svg, span);
    };

    const aplicar = () => {
      const cor = escolhido(cores);
      const tamanho = escolhido(tamanhos);
      const nomeCor = $("[data-nome-cor]", form);
      if (nomeCor) nomeCor.textContent = cor;

      // Sizes with no stock for the chosen color are struck through
      tamanhos.forEach((radio) => {
        const existe = variacoes.some(
          (v) => (!cor || v.cor === cor) && v.tamanho === radio.value && disponivel(v)
        );
        radio.disabled = !existe;
      });
      if (tamanhos.length && $$("[data-tamanho]:checked:disabled", form).length) {
        const livre = tamanhos.find((r) => !r.disabled);
        if (livre) livre.checked = true;
      }

      const v = variacoes.find(
        (x) =>
          (!cores.length || x.cor === escolhido(cores)) &&
          (!tamanhos.length || x.tamanho === escolhido(tamanhos))
      );
      if (v && select) select.value = v.id;
      const pode = Boolean(v && disponivel(v));
      botoes.forEach((b) => (b.disabled = !pode));
      if (quantidade) {
        quantidade.max = regras.sobEncomenda ? 10 : Math.max(1, v?.disponivel ?? 1);
        if (Number(quantidade.value) > Number(quantidade.max)) quantidade.value = quantidade.max;
        quantidade.dispatchEvent(new Event("input"));
      }
      if (v) atualizarPrecos(v.preco);
      mensagemEstoque(v);
    };

    [...cores, ...tamanhos].forEach((r) => r.addEventListener("change", aplicar));
    if (cores.length || tamanhos.length) aplicar();
  }

  /* --- Quantity (+/-) -------------------------------------------------- */
  function iniciarQuantidades() {
    $$("[data-quantidade]").forEach((caixa) => {
      const input = $("input", caixa);
      const menos = $("[data-menos]", caixa);
      const mais = $("[data-mais]", caixa);
      const limitar = () => {
        const min = Number(input.min || 1);
        const max = Number(input.max || 99);
        let valor = Math.round(Number(input.value) || min);
        valor = Math.min(max, Math.max(min, valor));
        input.value = valor;
        menos.disabled = valor <= min;
        mais.disabled = valor >= max;
      };
      menos.addEventListener("click", () => {
        input.value = Number(input.value) - 1;
        limitar();
      });
      mais.addEventListener("click", () => {
        input.value = Number(input.value) + 1;
        limitar();
      });
      input.addEventListener("change", limitar);
      input.addEventListener("input", () => {
        menos.disabled = Number(input.value) <= Number(input.min || 1);
        mais.disabled = Number(input.value) >= Number(input.max || 99);
      });
      limitar();
    });
  }

  /* --- CEP: input mask and address autofill (ViaCEP) ------------------- */
  const mascararCep = (valor) => {
    const n = valor.replace(/\D/g, "").slice(0, 8);
    return n.length > 5 ? `${n.slice(0, 5)}-${n.slice(5)}` : n;
  };

  function iniciarCep(raiz = document) {
    $$("[data-cep-mascara], [data-cep]", raiz).forEach((input) => {
      if (input.dataset.cepPronto) return;
      input.dataset.cepPronto = "1";
      input.value = mascararCep(input.value);
      input.addEventListener("input", () => (input.value = mascararCep(input.value)));
    });

    $$("[data-endereco]", raiz).forEach((bloco) => {
      const cep = $("[data-cep]", bloco);
      const status = $("[data-cep-status]", bloco);
      if (!cep || bloco.dataset.viacep) return;
      bloco.dataset.viacep = "1";
      const campo = (nome) => $(`[name$="${nome}"]`, bloco);
      let ultimo = "";

      cep.addEventListener("input", async () => {
        const numeros = cep.value.replace(/\D/g, "");
        if (numeros.length !== 8 || numeros === ultimo) return;
        ultimo = numeros;
        if (status) status.textContent = "Buscando endereço…";
        try {
          const resposta = await fetch(`https://viacep.com.br/ws/${numeros}/json/`);
          const dados = await resposta.json();
          if (dados.erro) throw new Error("CEP não encontrado");
          const preencher = (nome, valor) => {
            const el = campo(nome);
            if (el && valor && !el.value) el.value = valor;
          };
          preencher("logradouro", dados.logradouro);
          preencher("bairro", dados.bairro);
          preencher("cidade", dados.localidade);
          const uf = campo("uf");
          if (uf && dados.uf) uf.value = dados.uf;
          if (status) status.textContent = "Endereço encontrado. Confira e complete o número.";
          campo("numero")?.focus();
        } catch {
          if (status) status.textContent = "Não achamos esse CEP. Preencha o endereço manualmente.";
        }
      });
    });
  }

  /* --- Copy (Pix code, tracking) -------------------------------------- */
  function iniciarCopiar() {
    $$("[data-copiar]").forEach((botao) => {
      botao.addEventListener("click", async () => {
        const alvo = $(botao.dataset.copiar);
        if (!alvo) return;
        try {
          await navigator.clipboard.writeText(alvo.value || alvo.textContent);
        } catch {
          alvo.select?.();
          document.execCommand?.("copy");
        }
        const original = botao.lastChild.textContent;
        botao.lastChild.textContent = "Copiado";
        setTimeout(() => (botao.lastChild.textContent = original), 2000);
      });
    });
  }

  /* --- Menus ----------------------------------------------------------- */
  function iniciarMenus() {
    const menu = $("[data-menu-mobile]");
    if (menu) {
      const fechar = () => menu.removeAttribute("open");
      $("[data-menu-fundo]", menu)?.addEventListener("click", fechar);
      $("[data-fechar-menu]", menu)?.addEventListener("click", fechar);
      menu.addEventListener("toggle", () =>
        document.body.classList.toggle("overflow-hidden", menu.open)
      );
    }
    const submenus = $$("[data-submenu]");
    submenus.forEach((d) =>
      d.addEventListener("toggle", () => {
        if (d.open) submenus.forEach((outro) => outro !== d && outro.removeAttribute("open"));
      })
    );
    document.addEventListener("click", (e) => {
      submenus.forEach((d) => !d.contains(e.target) && d.removeAttribute("open"));
    });
    document.addEventListener("keydown", (e) => {
      if (e.key !== "Escape") return;
      submenus.forEach((d) => d.removeAttribute("open"));
      menu?.removeAttribute("open");
    });

    // Listing filters start collapsed on phones
    const filtros = $("[data-filtros]");
    if (filtros && window.matchMedia("(max-width: 1023px)").matches) {
      filtros.removeAttribute("open");
    }
    // The checkout summary starts collapsed on phones
    const resumo = $("[data-resumo-checkout]");
    if (resumo && window.matchMedia("(max-width: 1023px)").matches) {
      resumo.removeAttribute("open");
    }
  }

  /* --- Checkout: address choice ---------------------------------------- */
  function iniciarEntrega() {
    const formEndereco = $("[data-form-endereco]");
    if (!formEndereco) return;
    const radios = $$('input[name="endereco"][type="radio"]');
    radios.forEach((radio) =>
      radio.addEventListener("change", () => {
        const novo = radio.value === "novo";
        formEndereco.classList.toggle("js-escondido", !novo);
        if (novo) {
          formEndereco.querySelector("input")?.focus();
          return;
        }
        // A saved address was picked: recompute shipping for its CEP
        const form = radio.form;
        const acao = document.createElement("input");
        acao.type = "hidden";
        acao.name = "acao";
        acao.value = "atualizar";
        form.append(acao);
        form.submit();
      })
    );
  }

  /* --- Header: compact after scrolling down ---------------------------- */
  function iniciarTopoCompacto() {
    const topo = document.querySelector("[data-encolhe]");
    if (!topo) return;
    // Phone search button: only shown while compact (the search row is hidden then).
    const abrir = topo.querySelector("[data-abrir-busca]");
    const campo = topo.querySelector(".busca input");
    let compacto = false;
    let agendado = false;
    const aplicar = (valor) => {
      compacto = valor;
      topo.classList.toggle("topo--compacto", valor);
      if (abrir) abrir.hidden = !valor;
    };
    // Two thresholds so the header doesn't flicker while its own height changes.
    const atualizar = () => {
      agendado = false;
      const y = window.scrollY;
      const deve = y > 120 ? true : y < 40 ? false : compacto;
      if (deve !== compacto) aplicar(deve);
    };
    window.addEventListener(
      "scroll",
      () => {
        if (!agendado) {
          agendado = true;
          requestAnimationFrame(atualizar);
        }
      },
      { passive: true },
    );
    atualizar();

    if (abrir && campo) {
      abrir.addEventListener("click", () => {
        window.scrollTo({ top: 0 });
        aplicar(false);
        campo.focus();
      });
    }
  }

  /* --- Panel: photo upload, shrunk and one at a time ------------------- */
  // Lambda rejects requests over 6 MB, and a phone photo alone can be 5 MB. Each photo
  // is shrunk to 2000 px on its longer side (a few hundred KB) and sent on its own.
  // Without JavaScript the form still posts normally.
  const FOTO_LADO_MAX = 2000;

  async function reduzirFoto(arquivo) {
    if (!arquivo.type.startsWith("image/") || arquivo.type === "image/gif") return arquivo;
    let imagem;
    try {
      imagem = await createImageBitmap(arquivo, { imageOrientation: "from-image" });
    } catch {
      return arquivo; // a format this browser can't decode: send it as it is
    }
    const escala = Math.min(1, FOTO_LADO_MAX / Math.max(imagem.width, imagem.height));
    const tela = document.createElement("canvas");
    tela.width = Math.round(imagem.width * escala);
    tela.height = Math.round(imagem.height * escala);
    tela.getContext("2d").drawImage(imagem, 0, 0, tela.width, tela.height);
    imagem.close();
    const blob = await new Promise((ok) => tela.toBlob(ok, "image/jpeg", 0.85));
    if (!blob || blob.size >= arquivo.size) return arquivo;
    const nome = arquivo.name.replace(/\.[^.]+$/, "") + ".jpg";
    return new File([blob], nome, { type: "image/jpeg" });
  }

  function iniciarEnvioFotos() {
    document.querySelectorAll("form[data-enviar-fotos]").forEach((form) => {
      const campo = form.querySelector('input[type="file"]');
      const progresso = form.querySelector("[data-fotos-progresso]");
      const botao = form.querySelector('button[type="submit"]');
      if (!campo || !window.fetch || !window.createImageBitmap) return;

      form.addEventListener("submit", async (evento) => {
        const arquivos = [...campo.files];
        if (!arquivos.length) return; // let the browser show "required"
        evento.preventDefault();
        botao.disabled = true;
        progresso.classList.remove("text-alerta");
        let enviadas = 0;
        try {
          for (const [i, original] of arquivos.entries()) {
            progresso.textContent = `Enviando foto ${i + 1} de ${arquivos.length}…`;
            const dados = new FormData(form);
            dados.delete(campo.name);
            dados.append(campo.name, await reduzirFoto(original));
            const cabecalhos = { "X-Fotos-Lote": String(arquivos.length) };
            if (i === arquivos.length - 1) cabecalhos["X-Fotos-Ultima"] = "1";
            const resposta = await fetch(form.action, {
              method: "POST",
              body: dados,
              headers: cabecalhos,
              credentials: "same-origin",
            });
            const corpo = await resposta.json().catch(() => ({}));
            if (!resposta.ok) {
              throw new Error(
                corpo.erro ||
                  (resposta.status === 413
                    ? "A foto ficou grande demais para enviar."
                    : "Não foi possível enviar a foto."),
              );
            }
            enviadas += 1;
          }
          window.location.reload();
        } catch (erro) {
          const feitas = enviadas ? ` ${enviadas} de ${arquivos.length} já foram enviadas.` : "";
          progresso.textContent = `${erro.message}${feitas}`;
          progresso.classList.add("text-alerta");
          botao.disabled = false;
        }
      });
    });
  }

  /* --- Panel: piece colors and extra variation rows ------------------- */
  // Common crochet yarn colors, so the swatch fills itself from the name.
  const CORES = {
    amarelo: "#e9c84a", "amarelo mostarda": "#c9a227", mostarda: "#c9a227",
    azul: "#3f6fa8", "azul bebê": "#a9c8e8", "azul bebe": "#a9c8e8", "azul marinho": "#1f2f57",
    marinho: "#1f2f57", "azul petróleo": "#1f5c63", "azul petroleo": "#1f5c63",
    turquesa: "#2e9a9c", verde: "#4a8a4e", "verde água": "#8fd1c1", "verde agua": "#8fd1c1",
    "verde musgo": "#5d6b3a", "verde oliva": "#7a7a3a", "verde menta": "#a8dcc3", menta: "#a8dcc3",
    vermelho: "#c0392b", vinho: "#6d1f2f", bordô: "#6d1f2f", bordo: "#6d1f2f",
    rosa: "#e79ab2", "rosa bebê": "#f4c6d4", "rosa bebe": "#f4c6d4", "rosa antigo": "#d8a1a4",
    pink: "#e0457b", lilás: "#b7a3d6", lilas: "#b7a3d6", roxo: "#6e4a9e", lavanda: "#c4b5e0",
    laranja: "#e67e3a", terracota: "#c8775a", coral: "#f08a73", salmão: "#f2a28a", salmao: "#f2a28a",
    marrom: "#7a5034", caramelo: "#b5793e", bege: "#e3d3b5", nude: "#e2c4a8", areia: "#d9c7a3",
    cru: "#efe6d2", creme: "#f6efd9", "off white": "#f5f1e6", branco: "#ffffff",
    cinza: "#9aa0a6", "cinza claro": "#cfd3d6", grafite: "#4a4f55", preto: "#1d1d1d",
    dourado: "#c9a54a", prata: "#c0c4c8",
  };
  const normalizarCor = (texto) => texto.trim().toLowerCase().replace(/\s+/g, " ");

  function iniciarCores(raiz = document) {
    raiz.querySelectorAll("input[data-cor-hex]").forEach((texto) => {
      if (texto.dataset.pronto) return;
      texto.dataset.pronto = "1";
      const linha = texto.closest("[data-variacao]");
      const nome = linha && linha.querySelector("input[data-cor-nome]");
      // A swatch the browser opens as a color picker; the hex field stays as the
      // value that's sent, out of sight.
      const amostra = document.createElement("input");
      amostra.type = "color";
      amostra.className = "seletor-cor";
      amostra.title = "Ajustar o tom da bolinha";
      amostra.setAttribute("aria-label", "Tom da bolinha");
      amostra.value = /^#[0-9a-f]{6}$/i.test(texto.value) ? texto.value : "#ffffff";
      amostra.dataset.vazia = texto.value ? "" : "1";
      texto.hidden = true;
      texto.before(amostra);
      amostra.addEventListener("input", () => {
        texto.value = amostra.value;
        amostra.dataset.vazia = "";
        texto.dataset.manual = "1";
      });
      if (nome) {
        nome.addEventListener("input", () => {
          if (texto.dataset.manual) return; // a tone picked by hand wins
          const hex = CORES[normalizarCor(nome.value)];
          texto.value = hex || "";
          amostra.value = hex || "#ffffff";
          amostra.dataset.vazia = hex ? "" : "1";
        });
      }
    });
  }

  function iniciarVariacoes() {
    const botao = document.querySelector("[data-adicionar-variacao]");
    const modelo = document.querySelector("template[data-variacao-modelo]");
    const lista = document.querySelector("[data-variacoes]");
    const total = document.querySelector('input[name$="-TOTAL_FORMS"][name^="variacoes"]');
    if (!botao || !modelo || !lista || !total) return;
    botao.hidden = false;
    botao.addEventListener("click", () => {
      const indice = Number(total.value);
      const html = modelo.innerHTML.replaceAll("__prefix__", String(indice));
      const novo = document.createRange().createContextualFragment(html).firstElementChild;
      lista.append(novo);
      total.value = String(indice + 1);
      iniciarCores(novo);
      novo.querySelector("input:not([type=hidden])")?.focus();
    });
  }

  function iniciar(raiz = document) {
    iniciarCarrosseis(raiz);
    iniciarCep(raiz);
  }

  document.addEventListener("DOMContentLoaded", () => {
    iniciar();
    iniciarGaleria();
    iniciarSeletorVariacao();
    iniciarQuantidades();
    iniciarCopiar();
    iniciarMenus();
    iniciarEntrega();
    iniciarTopoCompacto();
    iniciarEnvioFotos();
    iniciarCores();
    iniciarVariacoes();
  });

  // Content swapped in by HTMX (filters, bag) gets the behaviors too
  document.addEventListener("htmx:afterSettle", (e) => iniciar(e.target));
})();
