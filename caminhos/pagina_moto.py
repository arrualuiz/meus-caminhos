"""A página da moto: a chuva antes de sair, a gasolina, os km e se a moto está compensando.

A chuva é emprestada do Quem acerta o tempo: os pontos, os horários e a regra da capa vêm do tempo.py de lá, e o
navegador busca a previsão na hora no Open-Meteo. O estudo da previsão fica naquele projeto.
"""

import importlib.util
import json
from html import escape
from pathlib import Path

TEMPO = Path.home() / "dev/projetos/quem-acerta-o-tempo/tempo.py"
SITE_DO_TEMPO = "https://quem-acerta-o-tempo.vercel.app"


def _tempo():
    if not TEMPO.exists():
        return None
    try:
        spec = importlib.util.spec_from_file_location("tempo_emprestado", TEMPO)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return {"url": mod.url_moto(), "pontos": [{"id": k, "nome": p["nome"]} for k, p in mod.PONTOS_MOTO.items()],
                "fases": mod.FASES, "modelos": mod.MODELOS_MOTO, "prob": mod.CAPA_PROB, "mm": mod.CAPA_MM}
    except Exception as e:  # noqa: BLE001  (se o outro projeto mudar, a página sai sem a chuva)
        print(f"chuva: não consegui ler o Quem acerta o tempo ({e})")
        return None


def _n(x, casas=0):
    return f"{x:,.{casas}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _rs(x, casas=2):
    return "R$ " + _n(x, casas)


def _dia(d):
    return d.strftime("%d/%m")


def _quando(d, hoje):
    n = (d - hoje).days
    return "hoje" if n <= 0 else "amanhã" if n == 1 else f"{_dia(d)} (em {n} dias)"


MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def _numero(rotulo, valor, nota=""):
    return f'<div class="numero"><span>{rotulo}</span><b>{valor}</b><small>{nota}</small></div>'


def _anos(meses):
    out = {}
    for m in meses:
        a = out.setdefault(m["mes"][:4], {"km": 0, "valor": 0, "dias": 0})
        a["km"] += m["km"] or 0
        a["valor"] += m["valor"]
        a["dias"] += m["dias"]
    return out


def montar(d, segredo=None):
    """segredo: só na versão da Vercel (que vai trancada); é o que libera o trânsito ao vivo no celular."""
    hoje, cfg = d["hoje"], d["cfg"]
    pct = d["resta"] / d["autonomia"] * 100
    custo_gas = d["preco"] / d["kml"]
    custo_pecas = d["pecas12"] / d["km12"] if d["km12"] else 0
    # o seguro é por ano, não por km: divide pelos km do ano inteiro
    km_ano = d["km12"] / d["dias12"] * 365 if d["dias12"] else 0
    custo = custo_gas + custo_pecas + (d["seguro12"] / km_ano if km_ano else 0)
    carro = d["preco"] / cfg["carro_km_por_litro"]
    leitura = d["leitura"]
    velha = leitura is None or (hoje - leitura[0]).days > 30

    avisos = ""
    if velha:
        avisos = (f'<div class="aviso"><b>Falta o hodômetro.</b> A última leitura é de '
                  f'{leitura[0].strftime("%d/%m/%Y")} ({_n(leitura[1])} km). Os km depois dela são estimados pela '
                  'gasolina que paguei.</div>' if leitura else '<div class="aviso"><b>Falta o hodômetro.</b></div>')

    anos = "".join(f"<tr><td>{a}</td><td class=n>{_n(v['km'])}</td><td class=n>{_rs(v['valor'], 0)}</td>"
                   f"<td class=n>{v['dias']}</td></tr>" for a, v in sorted(_anos(d["meses"]).items(), reverse=True))
    meses = "".join(
        f"<tr><td>{MESES[int(m['mes'][5:]) - 1]}/{m['mes'][2:4]}</td>"
        f"<td class=n>{'' if m['km'] is None else ('≈ ' if m['estimado'] else '') + _n(m['km'])}</td>"
        f"<td class=n>{m['vezes']}</td><td class=n>{_rs(m['valor'], 0)}</td></tr>" for m in d["meses"])
    abast = "".join(
        f"<tr><td>{a['dia'].strftime('%d/%m/%y')}</td><td class=n>{_rs(a['valor'])}</td>"
        f"<td class=n>{'≈ ' if a['estimado'] else ''}{_n(a['litros'], 1)}</td>"
        f"<td class=n>{_n(a['km']) if a['km'] else ''}</td></tr>" for a in reversed(d["abast"][-12:]))
    u = d["ultimo"]
    tempo = json.dumps(_tempo(), ensure_ascii=False).replace("</", "<\\/")
    km_hoje = f"≈ {_n(round(d['km_hoje'], -2))}" if d["km_hoje"] else "?"

    corpo = f"""
<h1>Minha moto</h1>
<p class="fraco">{escape(cfg['moto'])} · números de {hoje.strftime('%d/%m/%Y')}</p>

<section class="cartao" id="chuva"><h2>Antes de sair</h2><div id="chuva-corpo" class="fraco">Buscando a previsão…</div>
<small><a href="{SITE_DO_TEMPO}">Quem acerta o tempo</a> tem a previsão completa.</small></section>

<section class="cartao" id="transito" hidden><h2>Saindo agora</h2><div id="transito-corpo" class="fraco">Vendo o trânsito…</div></section>

<section><h2>Gasolina</h2>
<div class="cartao destaque"><div>Abastecer por volta de <b>{_quando(d['abastecer_em'], hoje)}</b></div>
<div class="tanque" role="img" aria-label="Tanque em {_n(pct)} por cento"><i style="width:{pct:.0f}%"></i></div>
<div class="fraco">Tanque em uns {_n(pct)}% · ainda dá uns {_n(round(d['resta'], -1))} km · seca por volta de {_quando(d['seca_em'], hoje)}</div>
<div class="fraco">Último tanque cheio: {_dia(u['dia'])}, {_rs(u['valor'])}. É uma estimativa, o marcador da moto manda.</div></div>
<div class="numeros">
{_numero('Abasteço a cada', f"{_n(d['intervalo'])} dias" if d['intervalo'] else '?', f"ou uns {_n(round(d['base_km'], -1))} km")}
{_numero('Costumo pagar', _rs(d['valor_tipico'], 0), f"litro a {_rs(d['preco'])} na última nota")}
{_numero('Consumo', f"{_n(d['kml'], 1)} km/l", f"medido em {d['trechos']} tanques de 2025")}
</div></section>

<section><h2>Quilometragem</h2>{avisos}
<div class="numeros">
{_numero('Hodômetro hoje', km_hoje, 'km, estimado')}
{_numero('Por dia', f"{_n(d['ritmo'])} km", 'nos últimos 100 dias, estimado')}
{_numero('Por mês', f"{_n(round(d['ritmo'] * 30, -1))} km", 'neste ritmo')}
{_numero('Por ano', f"{_n(round(km_ano, -2))} km", 'pelos últimos 12 meses')}
</div></section>

<section><h2>Está compensando?</h2>
<div class="cartao"><p><b>Sim, na gasolina:</b> cada km sai por {_rs(custo_gas)} de gasolina. Num carro que faz
{_n(cfg['carro_km_por_litro'])} km/l sairia por {_rs(carro)}. Em um ano, a diferença é de uns
<b>{_rs(round((carro - custo_gas) * km_ano, -1), 0)}</b>.</p>
<p>Somando as peças, a oficina e o seguro, o km sai por {_rs(custo)}. Um dia como os de hoje ({_n(d['ritmo'])} km) custa
{_rs(custo * d['ritmo'])}; a ida e a volta de ônibus custariam {_rs(2 * cfg['onibus_passagem'])}.</p>
<p class="fraco">Últimos 12 meses: {_rs(d['gas12'], 0)} de gasolina, {_rs(d['pecas12'], 0)} de peças e oficina e
{_rs(d['seguro12'], 0)} de seguro. Não entram IPVA, licenciamento, pneus pagos por fora e quanto a moto desvaloriza. O consumo do carro e a passagem são
valores que eu pus no config.json.</p></div></section>

<section><h2>Por ano</h2><div class="cartao rolar"><table><tr><th>Ano<th class=n>km<th class=n>Gasolina<th class=n>Dias com dado</tr>{anos}</table></div>
<h2>Por mês</h2><div class="cartao rolar"><table><tr><th>Mês<th class=n>km<th class=n>Vezes no posto<th class=n>Gasolina</tr>{meses}</table>
<small class="fraco">≈ é estimado pela gasolina. O resto vem do hodômetro.</small></div>
<h2>Últimos abastecimentos</h2><div class="cartao rolar"><table><tr><th>Dia<th class=n>Valor<th class=n>Litros<th class=n>Hodômetro</tr>{abast}</table></div></section>

<p><a href="relatorio.html">Meus caminhos: os trajetos e os sinaleiros</a></p>
<script>const T = {tempo}, SEGREDO = {json.dumps(segredo)};
{JS}</script>"""
    return CABECA + f"<main>{corpo}</main></body></html>"


CABECA = """<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex"><title>Minha moto</title><style>
:root{--fundo:#f7f7f5;--cartao:#fff;--texto:#1d1d1f;--fraco:#64646a;--linha:#e3e3e0;--link:#0b63bd;--cheio:#1a7f37;--av:#fff4d6;--avt:#5c4400}
@media(prefers-color-scheme:dark){:root{--fundo:#141416;--cartao:#1e1e21;--texto:#ececef;--fraco:#a2a2aa;--linha:#323236;--link:#5aa9ff;--cheio:#4cc36d;--av:#3a3010;--avt:#f3dd9a}}
*{box-sizing:border-box}body{margin:0;font:16px/1.5 system-ui,sans-serif;background:var(--fundo);color:var(--texto)}
main{max-width:760px;margin:0 auto;padding:20px 16px 56px}h1{font-size:26px;margin:0}h2{font-size:19px;margin:28px 0 10px}
p{margin:6px 0}.fraco,small{color:var(--fraco)}small{font-size:13px}a{color:var(--link)}
.cartao,.numero{background:var(--cartao);border:1px solid var(--linha);border-radius:10px;padding:14px}
.cartao h2{margin-top:0}.destaque b{font-size:22px}.numeros{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-top:10px}
.numero span,.numero small{display:block}.numero b{font-size:22px;font-variant-numeric:tabular-nums}
.tanque{height:12px;border:1px solid var(--linha);border-radius:6px;margin:10px 0;overflow:hidden}.tanque i{display:block;height:100%;background:var(--cheio)}
.aviso{background:var(--av);color:var(--avt);padding:10px 14px;border-radius:8px}.rolar{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--linha)}
th{font-size:13px;color:var(--fraco)}.n{text-align:right}.trecho{padding:8px 0;border-bottom:1px solid var(--linha);color:var(--texto)}.trecho:last-child{border:0}
</style></head><body>"""

JS = r"""
const alvo = document.getElementById('chuva-corpo');
const agora = () => new Date(new Date().toLocaleString('en-US', {timeZone: 'America/Sao_Paulo'}));
const iso = d => `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
function trecho(porPonto, dia, fases) {
  let pior = {n: -1, pmax: 0}, temps = [];
  for (const [ponto, ini, fim] of fases) {
    const h = porPonto[ponto]; let votos = 0, pmax = 0;
    for (const m of Object.keys(T.modelos)) {
      let prob = 0, mm = 0;
      h.time.forEach((t, i) => {
        if (t.slice(0, 10) !== dia) return;
        const hora = +t.slice(11, 13), v = (h['temperature_2m_' + m] || [])[i];
        if (hora >= ini && hora <= Math.ceil(fim) && v != null) temps.push(v);
        if (hora > ini && hora <= Math.ceil(fim)) {
          prob = Math.max(prob, (h['precipitation_probability_' + m] || [])[i] || 0);
          mm += (h['precipitation_' + m] || [])[i] || 0;
        }
      });
      if (prob >= T.prob || mm >= T.mm) votos++;
      pmax = Math.max(pmax, prob);
    }
    const n = votos >= 2 ? 2 : votos === 1 || pmax >= 30 ? 1 : 0;
    if (n > pior.n) pior = {n, pmax: Math.max(pior.pmax, pmax)}; else pior.pmax = Math.max(pior.pmax, pmax);
  }
  return temps.length ? {...pior, min: Math.min(...temps)} : null;
}
async function chuva() {
  if (!T) { alvo.textContent = 'Sem a previsão: não achei o projeto Quem acerta o tempo quando montei a página.'; return; }
  try {
    const r = await fetch(T.url, {cache: 'no-store'});
    if (!r.ok) throw new Error(r.status);
    const lista = await r.json(), porPonto = {};
    T.pontos.forEach((p, i) => porPonto[p.id] = lista[i].hourly);
    const d = agora(), amanha = new Date(d); amanha.setDate(d.getDate() + 1);
    const linhas = [];
    for (const [dia, nome] of [[d, 'hoje'], [amanha, 'amanhã']])
      for (const [chave, rotulo] of [['ida', 'Ida'], ['volta', 'Volta']]) {
        const fases = T.fases[chave], ini = fases[0][1], fim = fases[fases.length - 1][2];
        if (nome === 'hoje' && d.getHours() >= fim) continue;
        const x = trecho(porPonto, iso(dia), fases);
        if (x && linhas.length < 2) linhas.push(`<div class="trecho"><b>${rotulo} de ${nome}, ${ini}h às ${fim}h:</b> ` +
          ['sem capa', 'talvez, leva a capa', 'leva a capa'][x.n] + ` · chuva até ${Math.round(x.pmax)}% · ${Math.round(x.min)} °C</div>`);
      }
    alvo.innerHTML = linhas.join('') || 'A previsão veio sem os horários da moto.';
  } catch (e) { alvo.textContent = 'Não consegui buscar a previsão agora. Confere a internet e recarrega.'; }
}
chuva();
async function transito() {
  const noPc = location.hostname === 'localhost';
  if (!noPc && !SEGREDO) return;
  const c = document.getElementById('transito-corpo');
  document.getElementById('transito').hidden = false;
  try {
    const d = await (await (noPc ? fetch('chegada.json') : fetch('/api/chegada', {headers: {'x-moto': SEGREDO}}))).json();
    if (d.erro) { c.textContent = d.erro; return; }
    c.innerHTML = `<div class="trecho"><b>${d.trecho === 'ida' ? 'Ida' : 'Volta'}: ${d.minutos} min</b>, chegando às <b>${d.chegada}</b>` +
      (d.atraso > 0 ? ` · ${d.atraso} min de trânsito` : '') + '</div>' +
      (d.sair_ate ? `<div class="trecho">Para entrar às ${d.entrada}: sair <b>${d.sair_ate}</b></div>` : '') +
      `<small>Conta de carro, pela TomTom. <a href="${d.waze}">Abrir no Waze</a></small>`;
  } catch (e) { c.textContent = 'Não consegui ver o trânsito agora.'; }
}
transito();
"""


def escrever(dados, saida):
    saida = Path(saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(montar(dados), encoding="utf-8")
    return saida
