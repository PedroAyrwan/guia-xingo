const GRUPOS = {
  passeios:   { nome: "Passeios", icone: "i-passeios",   cor: "--c-passeios" },
  comer:      { nome: "Comer",    icone: "i-comer",      cor: "--c-comer" },
  hospedagem: { nome: "Dormir",   icone: "i-hospedagem", cor: "--c-hospedagem" },
  cidade:     { nome: "Cidade",   icone: "i-cidade",     cor: "--c-cidade" },
};

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const ic = (id, cls = "") => `<svg class="ic ${cls}"><use href="#${id}"/></svg>`;
const corVar = (g) => `var(${GRUPOS[g]?.cor || "--c-cidade"})`;
const corHex = (g) => getComputedStyle(document.documentElement).getPropertyValue(GRUPOS[g]?.cor || "--c-cidade").trim();

let DADOS = { locais: [], posts: [] };
let LOCAL_POR_ID = {};
let POST_POR_SC = {};
let mapa = null;

/* ---------------- utilidades ---------------- */
function tempoRelativo(iso) {
  const d = new Date(iso);
  const min = Math.floor((Date.now() - d) / 60000);
  if (min < 60) return `há ${Math.max(1, min)} min`;
  if (min < 1440) return `há ${Math.floor(min / 60)}h`;
  const dias = Math.floor(min / 1440);
  if (dias === 1) return "ontem";
  if (dias < 7) return `há ${dias} dias`;
  return d.toLocaleDateString("pt-BR", { day: "numeric", month: "short" });
}
const dataCompleta = (iso) => new Date(iso).toLocaleString("pt-BR", { weekday: "long", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });

function avatar(foto, nome, grupo, tam = "") {
  return `<span class="avatar ${tam}" style="--c:${corVar(grupo)}">${
    foto ? `<img ${srcImg(foto)} alt="" loading="lazy">` : esc((nome || "?").charAt(0))}</span>`;
}
function nota(l) {
  return l.nota ? `<span class="nota">${ic("i-estrela", "cheio")}<b>${l.nota.toFixed(1).replace(".", ",")}</b> (${l.avaliacoes})</span>` : "";
}
const linkIG = (h) => `https://www.instagram.com/${encodeURIComponent(h)}/`;
// "2026-12-14" -> Date local (sem fuso)
const diaLocal = (iso) => { const [a, m, d] = iso.split("-").map(Number); return new Date(a, m - 1, d); };
const dataEvento = (e) => {
  if (!e || !e.data_inicio) return "";
  const fmt = (iso) => diaLocal(iso).toLocaleDateString("pt-BR", { weekday: "short", day: "numeric", month: "short" }).replace(/\./g, "");
  let t = fmt(e.data_inicio);
  if (e.data_fim && e.data_fim !== e.data_inicio) t += ` a ${fmt(e.data_fim)}`;
  if (e.hora) t += ` · ${e.hora.replace(":00", "h").replace(":", "h")}`;
  return t.charAt(0).toUpperCase() + t.slice(1);
};
const linkRota = (l) => `https://www.google.com/maps/search/?api=1&query=${l.lat},${l.lng}`;

/* ---------------- feed ---------------- */
function tagEvento(p, estilo = "") {
  if (p.evento) return `<span class="tag-evento confirmado"${estilo}>${ic("i-evento")}${esc(p.evento.data_inicio ? dataEvento({ data_inicio: p.evento.data_inicio }) : "Evento")}</span>`;
  return p.possivel_evento ? `<span class="tag-evento"${estilo}>${ic("i-evento")}Evento?</span>` : "";
}

function cardPost(p) {
  return `
    <article class="post" data-post="${esc(p.shortcode)}" tabindex="0">
      <div class="post-cab">
        ${avatar(p.foto, p.local, p.grupo)}
        <div class="quem">
          <div class="nome">${esc(p.local)}</div>
          <div class="meta">@${esc(p.perfil)} · ${tempoRelativo(p.data)}</div>
        </div>
        ${tagEvento(p)}
      </div>
      ${p.img ? `<div class="post-img"><img ${srcImg(p.img)} alt="" loading="lazy">${p.video ? `<span class="play">${ic("i-play", "cheio")}</span>` : ""}</div>` : ""}
      ${p.legenda ? `<p class="post-txt">${esc(p.legenda)}</p>` : ""}
    </article>`;
}

function renderFeed(filtro = "todos") {
  const posts = DADOS.posts.filter((p) =>
    filtro === "todos" ? true : filtro === "evento" ? p.possivel_evento : p.grupo === filtro);
  $("#feed").innerHTML = posts.length ? posts.map(cardPost).join("") : `<p class="vazio">Nada por aqui ainda.</p>`;

  // carrossel só no "Tudo": agenda da IA (próximos eventos) ou, sem IA, os possíveis eventos
  const agenda = (DADOS.agenda || []).map((sc) => POST_POR_SC[sc]).filter(Boolean);
  const eventos = agenda.length ? agenda : DADOS.posts.filter((p) => p.possivel_evento);
  $("#titulo-destaques").textContent = agenda.length ? "Próximos eventos" : "Pode ter evento";
  $("#destaques").hidden = filtro !== "todos" || !eventos.length;
  $("#titulo-feed").textContent = filtro === "todos" ? "Últimas novidades" : `${posts.length} posts`;
  $("#carrossel").innerHTML = eventos.map((p) => `
    <button class="dest" data-post="${esc(p.shortcode)}">
      <div class="dest-img">${p.img ? `<img ${srcImg(p.img)} alt="" loading="lazy">` : ""}
        ${p.evento && p.evento.data_inicio ? `<span class="dest-data">${esc(dataEvento(p.evento))}</span>` : ""}</div>
      <div class="dest-txt">
        ${p.evento && p.evento.titulo ? `<div class="dest-titulo">${esc(p.evento.titulo)}</div>` : ""}
        <div class="dest-local">${avatar(p.foto, p.local, p.grupo, "p")}<span>${esc(p.local)}</span></div>
        ${p.evento ? "" : `<div class="dest-legenda">${esc(p.legenda)}</div>`}
      </div>
    </button>`).join("");
}

/* ---------------- lugares ---------------- */
function renderLugares() {
  const grupo = $(".chip.ativo[data-grupo]").dataset.grupo;
  const termo = $("#busca").value.trim().toLowerCase();
  const lista = DADOS.locais
    .filter((l) => grupo === "todos" || l.grupo === grupo)
    .filter((l) => !termo || l.nome.toLowerCase().includes(termo) || l.tipo.toLowerCase().includes(termo))
    .sort((a, b) => b.avaliacoes - a.avaliacoes || a.nome.localeCompare(b.nome));
  $("#contagem").textContent = `${lista.length} lugares`;
  $("#lista").innerHTML = lista.length ? lista.map((l) => `
    <li><button class="lugar" data-lugar="${esc(l.id)}">
      ${avatar(l.foto, l.nome, l.grupo)}
      <span class="meio">
        <span class="nome">${esc(l.nome)}</span>
        <span class="info" style="display:block">${esc([l.tipo, l.preco && `R$ ${l.preco}`].filter(Boolean).join(" · ") || GRUPOS[l.grupo].nome)}</span>
        ${nota(l)}
      </span>
      ${ic("i-seta")}
    </button></li>`).join("") : `<li class="vazio">Nenhum lugar encontrado.</li>`;
}

/* ---------------- mapa ---------------- */
function iniciarMapa() {
  if (mapa) { mapa.invalidateSize(); return; }
  mapa = L.map("mapa", { zoomControl: true, attributionControl: true }).setView([-9.65, -37.79], 13);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: "© OpenStreetMap" }).addTo(mapa);
  const pontos = [];
  DADOS.locais.filter((l) => l.lat && l.lng).forEach((l) => {
    const m = L.circleMarker([l.lat, l.lng], {
      radius: 10, color: "#fff", weight: 2.5, fillColor: corHex(l.grupo), fillOpacity: 1,
    }).addTo(mapa);
    m.on("click", (e) => { L.DomEvent.stopPropagation(e); abrirPainel(l); });
    pontos.push([l.lat, l.lng]);
  });
  mapa.on("click", () => ($("#painel").hidden = true));
  if (pontos.length) mapa.fitBounds(pontos, { padding: [40, 40], maxZoom: 14 });
  $("#legenda-mapa").innerHTML = Object.values(GRUPOS).map((g) => `<span style="--c:var(${g.cor})">${g.nome}</span>`).join("");
}

function abrirPainel(l) {
  const p = $("#painel");
  p.innerHTML = `
    <button class="cartao-local" data-lugar="${esc(l.id)}" style="border:0;padding:0">
      ${avatar(l.foto, l.nome, l.grupo)}
      <span class="meio"><span class="nome" style="display:block">${esc(l.nome)}</span>
      <span class="info">${esc(l.tipo)}</span> ${nota(l)}</span>
      ${ic("i-seta")}
    </button>
    <div class="botoes">
      <button class="btn" data-lugar="${esc(l.id)}">Ver lugar</button>
      <a class="btn forte" href="${linkRota(l)}" target="_blank" rel="noopener">${ic("i-rota")}Como chegar</a>
    </div>`;
  p.hidden = false;
}

/* ---------------- tela de detalhe ---------------- */
function cartaoEvento(e) {
  if (!e) return "";
  const linhas = [
    e.data_inicio && [ "i-evento", dataEvento(e) ],
    !e.data_inicio && e.hora && [ "i-relogio", e.hora ],
    e.local && [ "i-pin", e.local ],
    e.preco && [ "i-dinheiro", e.preco ],
  ].filter(Boolean);
  return `
    <div class="cartao-evento">
      <div class="ce-selo">${ic("i-evento")}Evento</div>
      ${e.titulo ? `<h2 class="ce-titulo">${esc(e.titulo)}</h2>` : ""}
      ${e.resumo ? `<p class="ce-resumo">${esc(e.resumo)}</p>` : ""}
      ${linhas.length ? `<div class="dados">${linhas.map(([i, t]) => `<div>${ic(i)}<span>${esc(t)}</span></div>`).join("")}</div>` : ""}
      <p class="ce-aviso">Informações lidas do post por IA — confira no Instagram.</p>
    </div>`;
}

function telaPost(sc) {
  const p = DADOS.posts.find((x) => x.shortcode === sc);
  if (!p) return null;
  const l = LOCAL_POR_ID[p.local_id];
  const outros = DADOS.posts.filter((x) => x.perfil === p.perfil && x.shortcode !== sc && x.img);
  return {
    titulo: p.local,
    html: `
      ${p.img ? `<div class="det-img"><img ${srcImg(p.img)} alt=""></div>` : ""}
      <div class="det-inner">
        <div class="det-sec">
          ${cartaoEvento(p.evento)}
          <div class="det-data">${ic("i-relogio")}Postado ${esc(dataCompleta(p.data))}${!p.evento && p.possivel_evento ? ` · ${tagEvento(p, ' style="margin:0"')}` : ""}</div>
          <p class="det-legenda">${esc(p.legenda) || "<i>Sem legenda.</i>"}</p>
          <div class="botoes">
            <a class="btn ig" href="${esc(p.url)}" target="_blank" rel="noopener">${ic("i-instagram")}${p.video ? "Ver vídeo" : "Abrir no Instagram"}</a>
          </div>
        </div>
        <div class="det-sec">
          <h3 class="det-titulo-sec">Quem postou</h3>
          <button class="cartao-local" ${l ? `data-lugar="${esc(l.id)}"` : ""}>
            ${avatar(p.foto, p.local, p.grupo)}
            <span class="meio"><span class="nome" style="display:block">${esc(p.local)}</span>
            <span class="info">@${esc(p.perfil)}${l?.tipo ? ` · ${esc(l.tipo)}` : ""}</span></span>
            ${l ? ic("i-seta") : ""}
          </button>
        </div>
        ${outros.length ? `
        <div class="det-sec">
          <h3 class="det-titulo-sec">Mais de @${esc(p.perfil)}</h3>
          <div class="grade">${outros.slice(0, 9).map((o) => `<button data-post="${esc(o.shortcode)}" aria-label="Abrir post"><img ${srcImg(o.img)} alt="" loading="lazy"></button>`).join("")}</div>
        </div>` : ""}
      </div>`,
  };
}

function telaLugar(id) {
  const l = LOCAL_POR_ID[id];
  if (!l) return null;
  const g = GRUPOS[l.grupo];
  const posts = l.instagram ? DADOS.posts.filter((x) => x.perfil === l.instagram && x.img) : [];
  const botoes = [
    l.instagram && `<a class="btn ig" href="${linkIG(l.instagram)}" target="_blank" rel="noopener">${ic("i-instagram")}Instagram</a>`,
    l.lat && l.lng && `<a class="btn forte" href="${linkRota(l)}" target="_blank" rel="noopener">${ic("i-rota")}Como chegar</a>`,
  ].filter(Boolean).join("");
  const dados = [
    l.nota && `<div>${ic("i-estrela", "cheio")}<span><b>${l.nota.toFixed(1).replace(".", ",")}</b> no Google · ${l.avaliacoes} avaliações</span></div>`,
    l.preco && `<div>${ic("i-dinheiro")}<span>R$ ${esc(l.preco)} por pessoa</span></div>`,
    l.obs && !l.obs.startsWith("candidatos") && `<div>${ic("i-pin")}<span>${esc(l.obs)}</span></div>`,
  ].filter(Boolean).join("");
  return {
    titulo: l.nome,
    html: `
      <div class="det-inner">
        <div class="det-cab">
          ${avatar(l.foto, l.nome, l.grupo, "g")}
          <h2>${esc(l.nome)}</h2>
          <span class="selo" style="--c:${corVar(l.grupo)}">${ic(g.icone)}${esc(l.tipo || g.nome)}</span>
          ${l.instagram ? `<span class="info">@${esc(l.instagram)}</span>` : ""}
        </div>
        ${botoes ? `<div class="det-sec"><div class="botoes" style="margin:0">${botoes}</div></div>` : ""}
        ${dados ? `<div class="det-sec"><div class="dados">${dados}</div></div>` : ""}
        <div class="det-sec">
          <h3 class="det-titulo-sec">Posts recentes</h3>
          ${posts.length
            ? `<div class="grade">${posts.map((o) => `<button data-post="${esc(o.shortcode)}" aria-label="Abrir post"><img ${srcImg(o.img)} alt="" loading="lazy">${o.video ? `<span class="play" style="top:6px;right:6px;width:24px;height:24px">${ic("i-play", "cheio")}</span>` : ""}</button>`).join("")}</div>`
            : `<p class="vazio" style="padding:16px 0">${l.instagram ? "Nenhum post coletado nos últimos 30 dias." : "Este lugar não tem Instagram."}</p>`}
        </div>
      </div>`,
  };
}

function mostrarDetalhe() {
  const [tipo, id] = decodeURIComponent(location.hash.slice(1)).split("/");
  const tela = tipo === "post" ? telaPost(id) : tipo === "lugar" ? telaLugar(id) : null;
  const det = $("#detalhe");
  if (!tela) {
    det.hidden = true;
    document.body.classList.remove("travado");
    return;
  }
  $("#detalhe-titulo").textContent = tela.titulo;
  $("#detalhe-corpo").innerHTML = tela.html;
  $("#detalhe-corpo").scrollTop = 0;
  det.hidden = false;
  document.body.classList.add("travado");
}

let navegouDentro = false;
function irPara(hash) {
  navegouDentro = true;
  location.hash = hash;
}
function voltar() {
  if (navegouDentro && history.length > 1) history.back();
  else { history.replaceState(null, "", location.pathname); mostrarDetalhe(); }
}

/* ---------------- navegação ---------------- */
function abrirAba(nome) {
  const jaAtiva = $(`#aba-${nome}`).classList.contains("ativa");
  $$(".aba").forEach((s) => s.classList.toggle("ativa", s.id === `aba-${nome}`));
  $$(".aba-btn").forEach((b) => b.classList.toggle("ativo", b.dataset.aba === nome));
  $("#painel").hidden = true;
  if (nome === "mapa") setTimeout(iniciarMapa, 0);
  window.scrollTo({ top: 0, behavior: jaAtiva ? "smooth" : "auto" });
}

// cliques: qualquer elemento com data-post / data-lugar abre a tela de detalhe
document.addEventListener("click", (e) => {
  const alvo = e.target.closest("[data-post],[data-lugar]");
  if (!alvo || e.target.closest("a")) return;
  if (alvo.dataset.post) irPara(`post/${alvo.dataset.post}`);
  else irPara(`lugar/${alvo.dataset.lugar}`);
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && e.target.matches(".post")) e.target.click();
  if (e.key === "Escape" && !$("#detalhe").hidden) voltar();
});
$("#detalhe-voltar").addEventListener("click", voltar);
window.addEventListener("hashchange", mostrarDetalhe);

$$(".aba-btn").forEach((b) => b.addEventListener("click", () => abrirAba(b.dataset.aba)));
$$("[data-filtro]").forEach((b) => b.addEventListener("click", () => {
  $$("[data-filtro]").forEach((x) => x.classList.toggle("ativo", x === b));
  renderFeed(b.dataset.filtro);
  window.scrollTo({ top: 0 });
}));
$$("[data-grupo]").forEach((b) => b.addEventListener("click", () => {
  $$("[data-grupo]").forEach((x) => x.classList.toggle("ativo", x === b));
  renderLugares();
}));
$("#busca").addEventListener("input", renderLugares);

/* ---------------- chat com IA ---------------- */
// A IA recebe um resumo dos dados do guia (lugares, notas, preços, eventos, posts recentes)
// e responde só com base nisso. Config (url do backend + token de acesso) vem dentro dos
// dados criptografados; a chave da IA nunca chega ao navegador.
const chat = { historico: [], ocupado: false };

function contextoGuia() {
  const hoje = new Date();
  const locais = DADOS.locais.map((l) => [
    l.id, l.nome, GRUPOS[l.grupo]?.nome || l.grupo, l.tipo,
    l.nota ? `${String(l.nota).replace(".", ",")}★ (${l.avaliacoes} aval.)` : "sem nota",
    l.preco ? `R$ ${l.preco}` : "",
    l.obs, l.instagram ? "@" + l.instagram : "",
  ].filter(Boolean).join(" | ")).join("\n");
  const eventos = (DADOS.agenda || []).map((sc) => POST_POR_SC[sc]).filter(Boolean).map((p) => {
    const e = p.evento;
    return `- ${e.titulo || "Evento"} | ${dataEvento(e)} | ${e.local || "?"} | ${e.preco || "preço não informado"} | por ${p.local} (lugar ${p.local_id || "?"}, post ${p.shortcode})`;
  }).join("\n") || "(nenhum evento futuro encontrado)";
  const posts = DADOS.posts.slice(0, 30).map((p) =>
    `- [${p.data.slice(0, 10)}] ${p.local} (post ${p.shortcode}): ${(p.legenda || "").replace(/\s+/g, " ").slice(0, 220)}`).join("\n");
  return `Você é o assistente do guia "Cânions do Xingó", de Canindé de São Francisco (Sergipe), \
região dos cânions do rio São Francisco. Hoje é ${hoje.toLocaleDateString("pt-BR", { weekday: "long", day: "numeric", month: "long", year: "numeric" })}.

Regras:
- Responda em português do Brasil, curto e direto (é lido no celular): no máximo ~8 linhas ou uma lista curta.
- Use SOMENTE os dados abaixo. Se não souber (ex.: preço exato, horário), diga que não tem a informação e sugira ver o Instagram do lugar.
- "Custo-benefício": combine nota alta + muitas avaliações + faixa de preço menor. Explique em 1 linha por quê.
- Ao citar um lugar, escreva como link markdown: [Nome do lugar](#lugar/ID). Ao citar um post/evento: [texto](#post/CODIGO).
- Sempre que uma informação vier de um evento ou post, cite o link do post de onde ela saiu (#post/CODIGO). \
Ao sugerir olhar o Instagram de alguém, cite o lugar com link (#lugar/ID).
- Não invente lugares, telefones nem endereços.

LUGARES (id | nome | grupo | tipo | nota Google | faixa de preço | observação | instagram):
${locais}

PRÓXIMOS EVENTOS (lidos dos posts por IA):
${eventos}

POSTS RECENTES DO INSTAGRAM:
${posts}`;
}

// markdown mínimo e seguro: escapa tudo, depois liga **negrito**, listas e links internos
function mdSeguro(txt) {
  let h = esc(txt);
  h = h.replace(/\[([^\]]+)\]\((#(?:lugar|post)\/[A-Za-z0-9_\-]+)\)/g, '<a href="$2">$1</a>');
  h = h.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  h = h.split("\n").map((l) => /^\s*[-*•]\s+/.test(l) ? `<li>${l.replace(/^\s*[-*•]\s+/, "")}</li>` : l).join("\n");
  h = h.replace(/(<li>.*<\/li>\n?)+/g, (m) => `<ul>${m.replace(/\n/g, "")}</ul>`);
  return h.replace(/\n/g, "<br>");
}

// Postagens relacionadas à pergunta: busca simples por palavras (sem acento) em todos os posts
const semAcento = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
const PALAVRAS_VAZIAS = new Set(("a o as os um uma uns umas de da do das dos em no na nos nas por para pra pro com sem " +
  "que qual quais quando onde como e ou se tem ter ha algum alguma alguns algumas mes dia hoje amanha semana " +
  "esse essa este esta isso aqui la canind caninde sao francisco xingo voce me eu quero queria saber tipo " +
  "lugar lugares melhor bom boa mais muito vivo ver dica dicas " +
  "janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro").split(" "));
const GENERICOS = new Set(["evento", "festa"]); // só contam junto de um assunto específico
const SINONIMOS = {
  musica: ["musica", "show", "ao vivo", "banda", "forro", "pagode", "sertanejo", "voz e violao", "dj", "arrocha", "cantor", "seresta", "louvor"],
  show: ["show", "musica", "ao vivo", "banda", "forro", "cantor"],
  festa: ["festa", "evento", "show", "comemora", "festival", "programac"],
  evento: ["evento", "festa", "show", "programac", "festival", "campeonato"],
  comer: ["comer", "comida", "almoco", "jantar", "restaurante", "prato", "cardapio", "peixe", "tilapia"],
  peixe: ["peixe", "tilapia", "pescad", "camar"],
  passeio: ["passeio", "catamara", "lancha", "trilha", "canion", "barco", "mergulho"],
  promocao: ["promoc", "desconto", "cortesia", "gratis", "oferta"],
};
function postsRelacionados(pergunta, excluir, max = 6) {
  // cada palavra da pergunta vira um grupo de termos; o post pontua por grupo encontrado
  const palavras = semAcento(pergunta).match(/[a-z0-9]{3,}/g) || [];
  const grupos = new Map();
  for (const w of palavras) {
    if (PALAVRAS_VAZIAS.has(w)) continue;
    const chave = Object.keys(SINONIMOS).find((k) => w.startsWith(k.slice(0, 5)));
    const nome = chave || w;
    if (!grupos.has(nome)) grupos.set(nome, chave ? SINONIMOS[chave] : [w.length > 5 ? w.slice(0, -1) : w]);
  }
  const especificos = [...grupos.keys()].filter((g) => !GENERICOS.has(g));
  if (!grupos.size) return [];
  const hoje = new Date().toISOString().slice(0, 10);
  return DADOS.posts
    .filter((p) => p.img && !excluir.has(p.shortcode))
    .map((p) => {
      const txt = semAcento(`${p.legenda} ${p.evento?.titulo || ""} ${p.evento?.resumo || ""} ${p.local}`);
      const achou = (g) => grupos.get(g).some((t) => txt.includes(t));
      const nEsp = especificos.filter(achou).length;
      if (especificos.length && !nEsp) return { p, n: 0 };
      const nGen = [...grupos.keys()].filter((g) => GENERICOS.has(g) && achou(g)).length;
      const futuro = (p.evento?.data_fim || p.evento?.data_inicio || "") >= hoje;
      const n = nEsp * 2 + nGen;
      return { p, n: n + (n && futuro ? 0.5 : 0) };
    })
    .filter((x) => x.n > 0)
    .sort((a, b) => b.n - a.n || b.p.data.localeCompare(a.p.data))
    .slice(0, max).map((x) => x.p);
}
function htmlRelacionados(posts) {
  if (!posts.length) return "";
  return `<div class="relacionados"><div class="fontes-tit">Postagens relacionadas</div><div class="rel-faixa">${posts.map((p) => `
    <a class="rel" href="#post/${esc(p.shortcode)}">
      <img ${srcImg(p.img)} alt="" loading="lazy">
      <span>${esc(p.local)}</span>
    </a>`).join("")}</div></div>`;
}

// "De onde veio isso": cartões dos posts e perfis citados na resposta da IA
function fontesChat(txt) {
  const citados = (tipo) => [...new Set([...txt.matchAll(new RegExp(`#${tipo}\\/([A-Za-z0-9_\\-]+)`, "g"))].map((m) => m[1]))];
  const posts = citados("post").map((sc) => POST_POR_SC[sc]).filter(Boolean).slice(0, 3);
  const perfis = new Set(posts.map((p) => p.perfil));
  const lugares = citados("lugar").map((id) => LOCAL_POR_ID[id])
    .filter((l) => l?.instagram && !perfis.has(l.instagram)).slice(0, 3);
  if (!posts.length && !lugares.length) return "";
  const cartaoPost = (p) => `
    <div class="fonte">
      <a class="f-img" href="#post/${esc(p.shortcode)}" aria-label="Abrir post">${p.img ? `<img ${srcImg(p.img)} alt="" loading="lazy">` : ic("i-instagram")}</a>
      <a class="f-meio" href="#post/${esc(p.shortcode)}">
        <b>${esc(p.evento?.titulo || p.local)}</b>
        <small>Post de @${esc(p.perfil)} · ${esc(dataCompleta(p.data))}</small>
      </a>
      <a class="f-ig" href="${esc(p.url)}" target="_blank" rel="noopener" aria-label="Abrir no Instagram">${ic("i-instagram")}</a>
    </div>`;
  const cartaoPerfil = (l) => `
    <a class="fonte perfil" href="${esc(linkIG(l.instagram))}" target="_blank" rel="noopener">
      <span class="f-img">${ic("i-instagram")}</span>
      <span class="f-meio"><b>${esc(l.nome)}</b><small>@${esc(l.instagram)} no Instagram</small></span>
    </a>`;
  return `<div class="fontes"><div class="fontes-tit">De onde veio</div>${posts.map(cartaoPost).join("")}${lugares.map(cartaoPerfil).join("")}</div>`;
}

function bolha(papel, html) {
  $("#chat-boas-vindas").hidden = true;
  const el = document.createElement("div");
  el.className = `msg ${papel}`;
  el.innerHTML = html;
  $("#chat").appendChild(el);
  rolarChat();
  return el;
}
function rolarChat() { window.scrollTo({ top: document.body.scrollHeight }); }

async function perguntar(texto) {
  texto = texto.trim();
  if (!texto || chat.ocupado) return;
  const cfg = DADOS.chat;
  bolha("eu", esc(texto));
  const resp = bolha("ia", `<span class="digitando"><i></i><i></i><i></i></span>`);
  if (!cfg || !cfg.url || !cfg.token) {
    resp.innerHTML = "O chat ainda não foi configurado neste site.";
    return;
  }
  chat.ocupado = true;
  $("#chat-form").classList.add("ocupado");
  chat.historico.push({ role: "user", content: texto });
  let saida = "";
  try {
    // backend próprio (servidor-chat/): a chave da IA fica só no servidor
    const r = await fetch(cfg.url, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${cfg.token}` },
      body: JSON.stringify({ contexto: contextoGuia(), mensagens: chat.historico.slice(-10) }),
    });
    if (r.status === 429) { chat.historico.pop(); resp.textContent = "Muitas perguntas seguidas. Espere alguns minutos e tente de novo."; return; }
    if (!r.ok) throw new Error(`HTTP ${r.status}: ${(await r.text()).slice(0, 200)}`);
    const leitor = r.body.getReader();
    const dec = new TextDecoder();
    let buf = "";
    for (;;) {
      const { value, done } = await leitor.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      const linhas = buf.split("\n");
      buf = linhas.pop();
      for (const l of linhas) {
        if (!l.startsWith("data:")) continue;
        const dado = l.slice(5).trim();
        if (dado === "[DONE]") continue;
        try {
          const pedaco = JSON.parse(dado).choices?.[0]?.delta?.content;
          if (pedaco) { saida += pedaco; resp.innerHTML = mdSeguro(saida); rolarChat(); }
        } catch { /* linha incompleta ou comentário do servidor */ }
      }
    }
    if (!saida) throw new Error("resposta vazia");
    chat.historico.push({ role: "assistant", content: saida });
    resp.insertAdjacentHTML("beforeend", fontesChat(saida));
    const citados = new Set([...saida.matchAll(/#post\/([A-Za-z0-9_\-]+)/g)].map((m) => m[1]));
    resp.insertAdjacentHTML("beforeend", htmlRelacionados(postsRelacionados(texto, citados)));
    rolarChat();
  } catch (e) {
    chat.historico.pop();
    resp.classList.add("erro");
    resp.textContent = "Não consegui responder agora. Tente de novo em instantes.";
    console.warn("chat IA:", e);
  } finally {
    chat.ocupado = false;
    $("#chat-form").classList.remove("ocupado");
  }
}

const campoChat = $("#chat-texto");
function ajustarAltura() { campoChat.style.height = "auto"; campoChat.style.height = Math.min(campoChat.scrollHeight, 120) + "px"; }
campoChat.addEventListener("input", ajustarAltura);
campoChat.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("#chat-form").requestSubmit(); }
});
$("#chat-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const t = campoChat.value;
  campoChat.value = ""; ajustarAltura();
  perguntar(t);
});
$("#sugestoes").addEventListener("click", (e) => {
  const b = e.target.closest(".sugestao");
  if (b) perguntar(b.textContent);
});

/* ---------------- imagens criptografadas ---------------- */
// No site publicado, dados e imagens vão criptografados (AES-GCM). As imagens chegam
// como "cripto:img/x.jpg"; aqui são baixadas (.bin), abertas e viram blob: URL.
let CHAVE = null;
const PIXEL = "data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw==";
function srcImg(path) {
  return String(path).startsWith("cripto:")
    ? `src="${PIXEL}" data-cripto="${esc(path.slice(7))}"`
    : `src="${esc(path)}"`;
}
const blobs = new Map();
async function abrirArquivo(path) {
  const buf = new Uint8Array(await (await fetch(path + ".bin")).arrayBuffer());
  return crypto.subtle.decrypt({ name: "AES-GCM", iv: buf.slice(0, 12) }, CHAVE, buf.slice(12));
}
function urlImagem(path) {
  if (!blobs.has(path)) {
    blobs.set(path, abrirArquivo(path).then((b) => URL.createObjectURL(new Blob([b], { type: "image/jpeg" }))));
  }
  return blobs.get(path);
}
const olhoImg = "IntersectionObserver" in window ? new IntersectionObserver((itens) => {
  itens.forEach((it) => {
    if (!it.isIntersecting) return;
    olhoImg.unobserve(it.target);
    const img = it.target;
    urlImagem(img.dataset.cripto).then((u) => { img.src = u; }).catch(() => {});
  });
}, { rootMargin: "600px" }) : null;
new MutationObserver(() => {
  $$("img[data-cripto]:not([data-vigiado])").forEach((img) => {
    img.dataset.vigiado = "1";
    if (olhoImg) olhoImg.observe(img);
    else urlImagem(img.dataset.cripto).then((u) => { img.src = u; }).catch(() => {});
  });
}).observe(document.body, { childList: true, subtree: true });

/* ---------------- senha ---------------- */
const b64 = {
  de: (t) => Uint8Array.from(atob(t), (c) => c.charCodeAt(0)),
  para: (u) => btoa(String.fromCharCode(...new Uint8Array(u))),
};
async function derivarChave(senha, info) {
  const base = await crypto.subtle.importKey("raw", new TextEncoder().encode(senha), "PBKDF2", false, ["deriveKey"]);
  return crypto.subtle.deriveKey(
    { name: "PBKDF2", salt: b64.de(info.salt), iterations: info.iter, hash: "SHA-256" },
    base, { name: "AES-GCM", length: 256 }, true, ["decrypt"]);
}
async function abrirDados(chave) {
  CHAVE = chave;
  return JSON.parse(new TextDecoder().decode(await abrirArquivo("dados")));
}
async function carregarCriptografado(info) {
  const LS = "xingo-chave-" + info.salt.slice(0, 8);
  // chave lembrada neste aparelho (não precisa digitar de novo)
  try {
    const salva = localStorage.getItem(LS);
    if (salva) {
      const k = await crypto.subtle.importKey("raw", b64.de(salva), "AES-GCM", true, ["decrypt"]);
      return await abrirDados(k);
    }
  } catch { try { localStorage.removeItem(LS); } catch {} }

  const tela = $("#cadeado"), form = $("#cadeado-form"), campo = $("#cadeado-senha"), erro = $("#cadeado-erro");
  tela.hidden = false;
  setTimeout(() => campo.focus(), 50);
  return new Promise((resolve) => {
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      erro.textContent = "";
      form.classList.add("carregando");
      try {
        const k = await derivarChave(campo.value, info);
        const d = await abrirDados(k);
        try { localStorage.setItem(LS, b64.para(await crypto.subtle.exportKey("raw", k))); } catch {}
        tela.hidden = true;
        resolve(d);
      } catch {
        erro.textContent = "Senha errada. Tente de novo.";
        campo.select();
      } finally {
        form.classList.remove("carregando");
      }
    });
  });
}

/* ---------------- início ---------------- */
async function carregarDados() {
  // site publicado tem cripto.json (dados com senha); local usa data.json direto
  const c = await fetch("cripto.json");
  if (c.ok) {
    if (!window.crypto || !crypto.subtle) throw new Error("navegador sem criptografia (precisa de https)");
    return carregarCriptografado(await c.json());
  }
  const r = await fetch("data.json");
  if (!r.ok) throw new Error("sem dados");
  return r.json();
}
carregarDados()
  .then((d) => {
    DADOS = d;
    LOCAL_POR_ID = Object.fromEntries(d.locais.map((l) => [l.id, l]));
    POST_POR_SC = Object.fromEntries(d.posts.map((p) => [p.shortcode, p]));
    renderFeed();
    renderLugares();
    mostrarDetalhe(); // se abriu com link direto (#post/... ou #lugar/...)
  })
  .catch(() => { $("#feed").innerHTML = `<p class="vazio">Não consegui carregar os dados.</p>`; });
