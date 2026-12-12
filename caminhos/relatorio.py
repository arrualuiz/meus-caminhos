"""Escreve o relatório em HTML (um arquivo só, abre no navegador)."""

import json
from pathlib import Path

MODELO = r"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="referrer" content="strict-origin-when-cross-origin">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Meus caminhos de moto</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<style>
  :root { --fundo:#f7f7f5; --cartao:#fff; --texto:#1d1d1f; --fraco:#6b6b70; --linha:#e3e3e0; --destaque:#0b6bcb; --bom:#1a7f37; }
  @media (prefers-color-scheme: dark) {
    :root { --fundo:#141416; --cartao:#1e1e21; --texto:#ececef; --fraco:#9a9aa2; --linha:#323236; --destaque:#5aa9ff; --bom:#4cc36d; }
  }
  * { box-sizing:border-box; }
  body { margin:0; font:15px/1.5 system-ui, sans-serif; background:var(--fundo); color:var(--texto); }
  main { max-width:1100px; margin:0 auto; padding:24px 16px 64px; }
  h1 { font-size:26px; margin:0 0 4px; }
  h2 { font-size:19px; margin:36px 0 12px; }
  h3 { font-size:16px; margin:0 0 8px; }
  .fraco { color:var(--fraco); }
  .aviso { background:#fff4d6; color:#5c4400; padding:10px 14px; border-radius:8px; margin:12px 0; }
  .numeros { display:grid; grid-template-columns:repeat(auto-fit, minmax(150px, 1fr)); gap:12px; margin-top:16px; }
  .numero, .cartao { background:var(--cartao); border:1px solid var(--linha); border-radius:10px; padding:14px; }
  .numero b { display:block; font-size:24px; font-variant-numeric:tabular-nums; }
  .cartao { margin-bottom:14px; }
  #mapa { height:460px; border-radius:10px; border:1px solid var(--linha); }
  table { width:100%; border-collapse:collapse; font-variant-numeric:tabular-nums; }
  th, td { text-align:left; padding:6px 8px; border-bottom:1px solid var(--linha); vertical-align:top; }
  th { font-weight:600; color:var(--fraco); font-size:13px; }
  td.n, th.n { text-align:right; }
  .estourou td { color:#b00020; font-weight:600; }
  .melhor td { color:var(--bom); font-weight:600; }
  .rolar { overflow-x:auto; }
  .bolinha { display:inline-block; width:10px; height:10px; border-radius:50%; margin-right:6px; }
  select { font:inherit; padding:4px 8px; }
</style>
</head>
<body>
<main>
  <h1>Meus caminhos de moto</h1>
  <div class="fraco" id="periodo"></div>
  <div id="aviso"></div>
  <div class="numeros" id="numeros"></div>

  <h2>Mapa</h2>
  <p class="fraco">Cada cor é uma versão do trajeto. Os círculos vermelhos são os sinaleiros (maior = mais tempo perdido) e os pontos cinza são paradas fora de sinaleiro. Os pontos azuis são radares.
  Trajeto: <select id="filtro"></select></p>
  <div id="mapa"></div>

  <h2>Qual caminho é melhor</h2>
  <div id="trajetos"></div>

  <h2>Os sinaleiros que mais me seguram</h2>
  <div class="cartao rolar"><table id="sinaleiros"></table></div>

  <div id="pilotagem"></div>

  <h2>Todas as viagens</h2>
  <div class="cartao rolar"><table id="viagens"></table></div>
</main>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
const RELATO = __DADOS__;
const EXEMPLO = __EXEMPLO__;
const CORES = ["#0b6bcb", "#e8710a", "#7b3fbf", "#1a7f37", "#c2185b", "#00838f"];
const cor = v => CORES[(v.charCodeAt(0) - 65) % CORES.length];

function el(tag, attrs = {}, ...filhos) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") e.className = v; else if (k === "style") e.style.cssText = v; else e.setAttribute(k, v);
  }
  for (const f of filhos) e.append(f instanceof Node ? f : document.createTextNode(String(f)));
  return e;
}
function tabela(t, cab, linhas, numericas = []) {
  t.replaceChildren();
  t.append(el("tr", {}, ...cab.map((c, i) => el("th", numericas.includes(i) ? { class: "n" } : {}, c))));
  for (const l of linhas) {
    const tr = el("tr", l.classe ? { class: l.classe } : {});
    l.celulas.forEach((c, i) => tr.append(el("td", numericas.includes(i) ? { class: "n" } : {}, c)));
    t.append(tr);
  }
}
const min = m => m >= 60 ? `${Math.floor(m / 60)}h${String(Math.round(m % 60)).padStart(2, "0")}` : `${m} min`;

const r = RELATO.resumo;
document.getElementById("periodo").textContent = r.viagens ? `De ${r.de} a ${r.ate}` : "Nenhuma viagem ainda.";
if (EXEMPLO) document.getElementById("aviso").append(el("div", { class: "aviso" },
  "Dados de EXEMPLO, inventados para testar o programa. Não são viagens de verdade."));
for (const [rot, val] of [["viagens", r.viagens], ["rodados", `${r.km} km`], ["em cima da moto", `${r.horas} h`],
                          ["parado em sinaleiro", min(r.sinaleiro_min)], ["do tempo no sinaleiro", `${r.sinaleiro_pct}%`]]) {
  document.getElementById("numeros").append(el("div", { class: "numero" }, el("b", {}, val), el("span", { class: "fraco" }, rot)));
}

const caixaTrajetos = document.getElementById("trajetos");
for (const t of RELATO.trajetos) {
  const c = el("div", { class: "cartao" });
  c.append(el("h3", {}, `${t.origem} → ${t.destino}`), el("p", {}, `${t.viagens} viagens. ${t.motivo}`));
  const tb = el("table");
  tabela(tb, ["Versão", "Viagens", "Mediana", "Melhor", "Pior", "No sinaleiro", "Parado", "Km", "Sinaleiros", "Só nesta versão"],
    t.versoes.map(v => ({
      classe: v.versao === t.melhor ? "melhor" : "",
      celulas: [el("span", {}, el("span", { class: "bolinha", style: `background:${cor(v.versao)}` }), v.versao),
                v.viagens, min(v.mediana_min), min(v.melhor_min), min(v.pior_min), min(v.sinaleiro_min),
                min(v.parado_min), v.km, v.sinaleiros, v.so_nesta.join("; ") || "—"],
    })), [1, 2, 3, 4, 5, 6, 7, 8]);
  c.append(el("div", { class: "rolar" }, tb));
  const faixas = [...new Set(t.versoes.flatMap(v => Object.keys(v.por_faixa)))];
  if (t.versoes.length > 1 && faixas.length > 1) {
    const tf = el("table");
    tabela(tf, ["Horário de saída", ...t.versoes.map(v => `Versão ${v.versao}`)],
      faixas.map(f => ({ celulas: [f, ...t.versoes.map(v => v.por_faixa[f] != null ? min(v.por_faixa[f]) : "—")] })),
      t.versoes.map((_, i) => i + 1));
    c.append(el("p", { class: "fraco", style: "margin-top:14px" }, "Por horário de saída (mediana):"), el("div", { class: "rolar" }, tf));
  }
  caixaTrajetos.append(c);
}

const comReduzi = RELATO.pilotagem != null;
tabela(document.getElementById("sinaleiros"),
  ["Sinaleiro", "Passei", "Parei", "% parei", "Espera típica", "Maior espera", "Tempo total", ...(comReduzi ? ["Reduzi pro verde"] : [])],
  RELATO.sinaleiros.slice(0, 30).map(s => ({ celulas: [s.nome, s.passagens, s.paradas, `${s.parou_pct}%`,
    `${s.espera_mediana_s} s`, `${s.espera_max_s} s`, min(s.total_min), ...(comReduzi ? [s.reduzi || "—"] : [])] })), [1, 2, 3, 4, 5, 6, 7]);

const P = RELATO.pilotagem;
if (P) {
  const caixa = document.getElementById("pilotagem"), pr = P.resumo;
  const abaixo = pr.dif_mediana <= 0 ? `${-pr.dif_mediana} km/h abaixo` : `${pr.dif_mediana} km/h acima`;
  caixa.append(el("h2", {}, "Como eu piloto"),
    el("p", { class: "fraco" }, `Velocidade do GPS contra o limite de cada rua e os radares do OpenStreetMap, em ${min(pr.medido_min)} de rua com limite conhecido (só conta andando a 15 km/h ou mais). O velocímetro da moto costuma marcar um pouco mais que o GPS.`));
  const nums = el("div", { class: "numeros" });
  for (const [rot, val] of [["do limite, na mediana", abaixo], ["do tempo acima do limite", `${pr.acima_pct}%`],
                            ["do tempo 10 km/h acima ou mais", `${pr.dez_pct}%`], ["radares no caminho", pr.radares],
                            ["vezes que reduzi pro verde", pr.reduzidas]])
    nums.append(el("div", { class: "numero" }, el("b", {}, val), el("span", { class: "fraco" }, rot)));
  caixa.append(nums);
  if (P.radares.length) {
    const t = el("table");
    tabela(t, ["Radar", "Limite", "Passei", "Minha maior", "Mediana", "Folga"], P.radares.map(r => ({
      classe: r.multaria ? "estourou" : "",
      celulas: [r.rua, `${r.limite} km/h`, r.passagens, `${r.maior} km/h`, `${r.mediana} km/h`,
                r.maior > r.limite ? `${r.maior - r.limite} acima${r.multaria ? " (passa da tolerância de 7)" : ""}` : `${r.limite - r.maior} abaixo`] })),
      [1, 2, 3, 4]);
    caixa.append(el("h3", { style: "margin-top:18px" }, "Radares"), el("div", { class: "cartao rolar" }, t));
  }
  const tr = el("table");
  tabela(tr, ["Rua", "Limite", "Minha maior", "Tempo acima", "Viagens"], P.ruas.map(r => ({
    celulas: [r.rua, `${r.limite} km/h`, `${r.max} km/h`, `${r.acima_pct}%`, r.viagens] })), [1, 2, 3, 4]);
  // o que importa são os radares; o resto fica fechado
  caixa.append(el("details", { style: "margin-top:18px" }, el("summary", {}, "Ruas sem radar em que passo do limite"),
    el("div", { class: "cartao rolar" }, tr)));
}

tabela(document.getElementById("viagens"),
  ["Saída", "Trajeto", "Versão", "Duração", "Km", "Parado", "No sinaleiro", "Paradas (sinaleiro)"],
  RELATO.viagens.slice().reverse().map(v => ({ celulas: [v.inicio, `${v.origem} → ${v.destino}`, v.versao,
    min(v.duracao_min), v.km, min(v.parado_min), min(v.sinaleiro_min), `${v.paradas} (${v.paradas_sinaleiro})`] })),
  [3, 4, 5, 6, 7]);

const filtro = document.getElementById("filtro");
filtro.append(el("option", { value: "" }, "todos"));
for (const t of RELATO.trajetos) filtro.append(el("option", { value: `${t.origem} → ${t.destino}` }, `${t.origem} → ${t.destino}`));

if (window.L && RELATO.viagens.length) {
  const mapa = L.map("mapa");
  if (location.protocol === "file:")  // aberto como arquivo, o OpenStreetMap bloqueia o fundo do mapa
    document.getElementById("mapa").insertAdjacentHTML("beforebegin", '<div class="aviso">O fundo do mapa não aparece com a página aberta como arquivo. Rode <b>python3 meus_caminhos.py abrir</b> e use <a href="http://localhost:8765/relatorio.html">este endereço</a>.</div>');
  else
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    { maxZoom: 19, attribution: "&copy; OpenStreetMap" }).addTo(mapa);
  const camada = L.layerGroup().addTo(mapa);
  const sinal = L.layerGroup().addTo(mapa);
  const maiorTotal = Math.max(1, ...RELATO.sinaleiros.map(s => s.total_min));
  for (const s of RELATO.sinaleiros) {
    if (!s.paradas) continue;
    L.circleMarker([s.lat, s.lon], { radius: 5 + 15 * Math.sqrt(s.total_min / maiorTotal), color: "#d32f2f", weight: 1, fillOpacity: 0.5 })
      .bindPopup(el("div", {}, el("b", {}, s.nome), el("br"),
        `Parei ${s.paradas} de ${s.passagens} vezes; espera típica ${s.espera_mediana_s} s; total ${min(s.total_min)}`)).addTo(sinal);
  }
  if (RELATO.pilotagem) for (const r of RELATO.pilotagem.radares)
    L.circleMarker([r.lat, r.lon], { radius: 5, color: r.multaria ? "#b00020" : "#1565c0", weight: 2, fillOpacity: 0.9 })
      .bindPopup(`Radar de ${r.limite} km/h · ${r.rua}<br>minha maior: ${r.maior} km/h`).addTo(sinal);
  function desenhar() {
    camada.clearLayers();
    const qual = filtro.value;
    const limites = [];
    for (const v of RELATO.viagens) {
      if (qual && `${v.origem} → ${v.destino}` !== qual) continue;
      L.polyline(v.caminho, { color: cor(v.versao), weight: 3, opacity: 0.55 })
        .bindTooltip(`${v.inicio} · versão ${v.versao} · ${min(v.duracao_min)}`).addTo(camada);
      for (const [la, lo, s, noSinal] of v.pontos_parada) if (!noSinal)
        L.circleMarker([la, lo], { radius: 3, color: "#777", weight: 1, fillOpacity: 0.6 }).bindTooltip(`parada de ${s} s`).addTo(camada);
      limites.push(...v.caminho);
    }
    if (limites.length) mapa.fitBounds(limites, { padding: [20, 20] });
  }
  filtro.addEventListener("change", desenhar);
  desenhar();
} else if (!window.L) {
  document.getElementById("mapa").replaceChildren(el("p", { class: "fraco", style: "padding:16px" }, "Sem internet: o mapa não carregou, mas as tabelas abaixo estão completas."));
}
</script>
</body>
</html>
"""


def escrever(dados, arquivo, exemplo=False):
    arquivo = Path(arquivo)
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    js = json.dumps(dados, ensure_ascii=False).replace("</", "<\\/")
    html = MODELO.replace("__DADOS__", js).replace("__EXEMPLO__", "true" if exemplo else "false")
    arquivo.write_text(html, encoding="utf-8")
    return arquivo
