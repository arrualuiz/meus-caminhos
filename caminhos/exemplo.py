"""Gera trajetos de EXEMPLO (inventados) para testar o programa sem ter gravado nada.

Uma cidade em grade: Casa no canto de baixo, Trabalho 3 km a leste e 2 km ao norte.
Versão A: leste e depois norte. Versão B: norte e depois leste. A versão B tem sinaleiros mais lentos.
"""

import csv
import json
import math
import random
from datetime import datetime, timedelta
from pathlib import Path

BASE_LAT, BASE_LON = -25.4300, -49.2700
QUADRA = 500  # m entre sinaleiros


def _latlon(x, y):
    lat = BASE_LAT + y / 111_320
    lon = BASE_LON + x / (111_320 * math.cos(math.radians(BASE_LAT)))
    return lat, lon


# chance de pegar vermelho e espera máxima (s) dos sinaleiros de cada rua
RUA_RAPIDA = (0.35, 40)
RUA_LENTA = (0.75, 90)


def _rota(versao, ida):
    """Lista de cantos (x, y) e o tipo de sinaleiro de cada trecho."""
    if versao == "A":
        cantos, tipos = [(0, 0), (3000, 0), (3000, 2000)], [RUA_RAPIDA, RUA_RAPIDA]
    else:
        cantos, tipos = [(0, 0), (0, 2000), (3000, 2000)], [RUA_LENTA, RUA_LENTA]
    if not ida:
        cantos, tipos = cantos[::-1], tipos[::-1]
    return cantos, tipos


def _simular(inicio, versao, ida, rnd, passo=2.0):
    """Pontos (t, x, y, vel) de uma viagem: anda a ~45 km/h e para em alguns sinaleiros."""
    cantos, tipos = _rota(versao, ida)
    t = inicio
    pontos = []
    for (x0, y0), (x1, y1), (chance, espera_max) in zip(cantos, cantos[1:], tipos):
        comp = math.hypot(x1 - x0, y1 - y0)
        ux, uy = (x1 - x0) / comp, (y1 - y0) / comp
        s = 0.0
        prox_sinal = QUADRA
        while s < comp:
            v = rnd.uniform(10, 14)
            novo = min(comp, s + v * passo)
            if s < prox_sinal <= novo and prox_sinal < comp:
                if rnd.random() < chance:
                    # chega na faixa do sinaleiro e espera o verde
                    t += (prox_sinal - s) / v
                    s = prox_sinal
                    fim = t + rnd.uniform(12, espera_max)
                    while t < fim:
                        pontos.append((t, x0 + ux * s, y0 + uy * s, 0.0))
                        t += passo
                    prox_sinal += QUADRA
                    continue
                prox_sinal += QUADRA
            s = novo
            pontos.append((t, x0 + ux * s, y0 + uy * s, v))
            t += passo
    return pontos


def _semaforos_overpass():
    """Os sinaleiros da cidade de exemplo, no mesmo formato que o OpenStreetMap devolve."""
    elementos, nid = [], 1
    ruas = {}
    for i in range(7):
        for j in range(5):
            x, y = i * QUADRA, j * QUADRA
            if not (j == 0 or j == 4 or i == 0 or i == 6):
                continue
            lat, lon = _latlon(x, y)
            elementos.append({"type": "node", "id": nid, "lat": lat, "lon": lon,
                              "tags": {"highway": "traffic_signals"}})
            ruas.setdefault(f"Rua Exemplo {j + 1}", []).append(nid)
            ruas.setdefault(f"Avenida Exemplo {i + 1}", []).append(nid)
            nid += 1
    for k, (nome, nos) in enumerate(ruas.items()):
        elementos.append({"type": "way", "id": 1000 + k, "nodes": nos,
                          "tags": {"highway": "primary", "name": nome}})
    return {"elements": elementos}


def gerar(pasta, dias=12, semente=7):
    """Escreve um CSV por dia (como o GPSLogger), o semaforos.json e o gabarito.json (a verdade, para os testes).

    Devolve quantas viagens gerou.
    """
    pasta = Path(pasta)
    (pasta / "brutos").mkdir(parents=True, exist_ok=True)
    rnd = random.Random(semente)
    gabarito = []
    dia0 = datetime(2026, 11, 2)
    for d in range(dias):
        dia = dia0 + timedelta(days=d)
        if dia.weekday() >= 5:
            continue
        linhas = []
        for ida, hora in ((True, 7.5), (False, 17.8)):
            saida = dia + timedelta(hours=hora + rnd.uniform(-0.4, 0.4))
            versao = rnd.choice("AB")
            pts = _simular(saida.timestamp(), versao, ida, rnd)
            for t, x, y, v in pts:
                lat, lon = _latlon(x + rnd.gauss(0, 3), y + rnd.gauss(0, 3))
                linhas.append((t, lat, lon, v))
            parado = sum(1 for a, b in zip(pts, pts[1:]) if a[3] == 0 and b[3] != 0)
            gabarito.append({"inicio": saida.timestamp(), "ida": ida, "versao": versao,
                             "paradas": parado})
        with open(pasta / "brutos" / f"{dia:%Y%m%d}.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["time", "lat", "lon", "accuracy", "speed"])
            for i, (t, lat, lon, v) in enumerate(linhas):
                quando = datetime.fromtimestamp(t).astimezone().isoformat(timespec="seconds")
                # metade dos dias sem a velocidade do GPS, para testar a velocidade calculada
                vel = f"{v:.1f}" if d % 2 == 0 else ""
                w.writerow([quando, f"{lat:.6f}", f"{lon:.6f}", "5", vel])
    (pasta / "semaforos.json").write_text(json.dumps(_semaforos_overpass()))
    (pasta / "gabarito.json").write_text(json.dumps(gabarito, indent=1))
    return len(gabarito)
