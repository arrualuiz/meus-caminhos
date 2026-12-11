"""Quanto tempo leva agora, com o trânsito ao vivo da TomTom.

A chave fica em ~/.config/meus-caminhos/tomtom.key, fora do git e fora da página: quem fala com a TomTom é este
PC. Os pontos enviados ficam a uns 500 m de casa e do trabalho (dados/moto/transito.json), e os minutos desse
pedacinho, medidos nas minhas gravações, entram na conta. A TomTom calcula como carro.
"""

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from .geo import dist_pontos

CHAVE = Path.home() / ".config/meus-caminhos/tomtom.key"
URL = "https://api.tomtom.com/maps/orbis/routing/calculateRoute/{a}:{b}/json?"
FUSO = ZoneInfo("America/Sao_Paulo")
FOLGA_M = 500
CACHE_S = 180
_guardado = {}


def guardar_chave(chave):
    CHAVE.parent.mkdir(parents=True, exist_ok=True)
    CHAVE.touch(mode=0o600)
    CHAVE.chmod(0o600)
    CHAVE.write_text(chave.strip() + "\n")


def pontos_da_viagem(pontos):
    """De uma viagem gravada: os pontos a 500 m das pontas e os segundos gastos antes do primeiro e depois do último."""
    ini = next(p for p in pontos if dist_pontos(pontos[0], p) >= FOLGA_M)
    fim = next(p for p in reversed(pontos) if dist_pontos(pontos[-1], p) >= FOLGA_M)
    return {"de": [round(ini.lat, 4), round(ini.lon, 4)], "para": [round(fim.lat, 4), round(fim.lon, 4)],
            "extra_s": round(ini.t - pontos[0].t + pontos[-1].t - fim.t)}


def _pedir(ponto, chave, **extra):
    args = {"apiVersion": 2, "traffic": "live", "travelMode": "car", "key": chave, **extra}
    a, b = (",".join(map(str, ponto[k])) for k in ("de", "para"))
    try:
        with urllib.request.urlopen(URL.format(a=a, b=b) + urllib.parse.urlencode(args), timeout=15) as r:
            return json.loads(r.read())["routes"][0]["summary"]
    except urllib.error.HTTPError as e:  # a mensagem nunca leva a URL, que tem a chave
        motivo = {401: "a chave não foi aceita", 403: "a chave não foi aceita ou não tem o Routing ligado",
                  429: "acabou a cota de agora"}.get(e.code, f"erro {e.code}")
        raise RuntimeError(f"TomTom: {motivo}") from None
    except (urllib.error.URLError, TimeoutError):
        raise RuntimeError("TomTom: sem resposta, confere a internet") from None


def proximo_expediente(agora, entrada):
    h, m = map(int, entrada.split(":"))
    alvo = agora.replace(hour=h, minute=m, second=0, microsecond=0)
    while alvo <= agora or alvo.weekday() >= 5:
        alvo += timedelta(days=1)
    return alvo


def calcular(pasta, agora=None, pedir=_pedir):
    """{trecho, minutos, atraso, chegada, sair_ate}: o trajeto deste horário e até quando sair para chegar às 8h30."""
    agora = agora or datetime.now(FUSO)
    if not CHAVE.exists():
        raise RuntimeError("Falta a chave da TomTom: python3 meus_caminhos.py chave")
    chave = CHAVE.read_text().strip()
    pontos = json.loads((Path(pasta) / "transito.json").read_text())
    trecho = "ida" if agora.hour < 13 else "volta"
    p = pontos[trecho]
    s = pedir(p, chave)
    total = s["travelTimeInSeconds"] + p["extra_s"]
    out = {"trecho": trecho, "minutos": round(total / 60), "atraso": round(s.get("trafficDelayInSeconds", 0) / 60),
           "chegada": (agora + timedelta(seconds=total)).strftime("%Hh%M")}
    entrada = json.loads((Path(pasta) / "config.json").read_text()).get("entrada")
    if entrada:
        alvo = proximo_expediente(agora, entrada)
        ida = pontos["ida"]
        ate = pedir(ida, chave, arriveAt=(alvo - timedelta(seconds=ida["extra_s"])).isoformat())
        seg = ate["travelTimeInSeconds"] + ida["extra_s"]
        dia = "hoje" if alvo.date() == agora.date() else "amanhã" if alvo.date() == agora.date() + timedelta(1) \
            else alvo.strftime("%d/%m")
        out["sair_ate"] = f"{dia}, até {(alvo - timedelta(seconds=seg)).strftime('%Hh%M')}"
        out["entrada"] = alvo.strftime("%Hh%M")
    out["waze"] = "https://www.waze.com/ul?" + urllib.parse.urlencode(
        {"ll": ",".join(map(str, p["para"])), "navigate": "yes"})
    return out


def calcular_com_cache(pasta):
    """A página recarrega à vontade: a TomTom só é consultada a cada 3 minutos."""
    if _guardado and time.monotonic() - _guardado["t"] < CACHE_S:
        return _guardado["d"]
    d = calcular(pasta)
    _guardado.update(t=time.monotonic(), d=d)
    return d
