// O trânsito ao vivo no celular: a mesma conta do caminhos/transito.py, rodando na Vercel.
// A chave da TomTom, os pontos e o segredo da página são variáveis do projeto na Vercel, nunca ficam aqui.
const URL_TOMTOM = 'https://api.tomtom.com/maps/orbis/routing/calculateRoute/';
const SP = -3 * 3600e3;  // o Brasil não tem horário de verão desde 2019
const local = ms => new Date(ms + SP);  // os getUTC* deste objeto dão a hora de Curitiba
const dois = n => String(n).padStart(2, '0');
const hora = ms => `${dois(local(ms).getUTCHours())}h${dois(local(ms).getUTCMinutes())}`;
const dia = ms => local(ms).toISOString().slice(0, 10);

export function proximoExpediente(agora, entrada) {
  const [h, m] = entrada.split(':').map(Number), l = local(agora);
  let alvo = Date.UTC(l.getUTCFullYear(), l.getUTCMonth(), l.getUTCDate(), h, m) - SP;
  while (alvo <= agora || [0, 6].includes(local(alvo).getUTCDay())) alvo += 864e5;
  return alvo;
}

async function pedir(p, extra = {}) {
  const q = new URLSearchParams({apiVersion: '2', traffic: 'live', travelMode: 'car', key: process.env.TOMTOM_KEY, ...extra});
  const r = await fetch(`${URL_TOMTOM}${p.de.join(',')}:${p.para.join(',')}/json?${q}`, {signal: AbortSignal.timeout(8000)});
  if (!r.ok) throw new Error(`TomTom ${r.status}`);
  return (await r.json()).routes[0].summary;
}

export async function calcular(agora, {pontos, entrada}, consulta = pedir) {
  const trecho = local(agora).getUTCHours() < 13 ? 'ida' : 'volta', p = pontos[trecho], ida = pontos.ida;
  const alvo = proximoExpediente(agora, entrada);
  const chegar = new Date(alvo - ida.extra_s * 1e3 + SP).toISOString().slice(0, 19) + '-03:00';
  const [s, ate] = await Promise.all([consulta(p), consulta(ida, {arriveAt: chegar})]);
  const total = s.travelTimeInSeconds + p.extra_s, seg = ate.travelTimeInSeconds + ida.extra_s;
  const quando = dia(alvo) === dia(agora) ? 'hoje' : dia(alvo) === dia(agora + 864e5) ? 'amanhã' : dia(alvo).slice(8) + '/' + dia(alvo).slice(5, 7);
  return {trecho, minutos: Math.round(total / 60), atraso: Math.round((s.trafficDelayInSeconds || 0) / 60),
          chegada: hora(agora + total * 1e3), entrada: hora(alvo), sair_ate: `${quando}, até ${hora(alvo - seg * 1e3)}`,
          waze: `https://www.waze.com/ul?ll=${p.para.join('%2C')}&navigate=yes`};
}

export default async function handler(req, res) {
  res.setHeader('Cache-Control', 'no-store');
  const segredo = process.env.MOTO_SEGREDO;
  if (!segredo || req.headers['x-moto'] !== segredo) return res.status(403).json({erro: 'Sem acesso.'});
  try {
    res.status(200).json(await calcular(Date.now(), JSON.parse(process.env.MOTO_PONTOS)));
  } catch (e) {
    console.error(e.message);
    res.status(503).json({erro: 'Não consegui ver o trânsito agora.'});
  }
}
