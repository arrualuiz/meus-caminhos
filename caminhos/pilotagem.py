"""Como eu piloto: a velocidade do GPS contra o limite de cada rua, os radares e as reduzidas para pegar o verde.

O limite e os radares vêm do OpenStreetMap (baixados uma vez, como os sinaleiros). A velocidade é a do GPS, que é a
de verdade: o velocímetro da moto costuma marcar um pouco a mais.
"""

import json
import math
from datetime import datetime
from statistics import median

from .geo import dist, dist_ao_caminho
from .semaforos import baixar_osm

ATE_A_RUA = 15        # m entre o ponto do GPS e a rua
MESMA_DIRECAO = 30    # graus entre o meu rumo e o da rua
PERTO_DO_RADAR = 25   # m
TOLERANCIA_RADAR = 7  # km/h: o que o radar desconta até 100 km/h
ANDANDO = 15          # km/h: abaixo disso não conto (fila, saída de sinaleiro)
CELULA = 0.002        # graus, para achar as ruas perto sem olhar todas


def _consulta(s, w, n, e):
    return (f'[out:json][timeout:120];way["highway"]["maxspeed"]({s:.4f},{w:.4f},{n:.4f},{e:.4f});out tags geom;'
            f'node["highway"="speed_camera"]({s:.4f},{w:.4f},{n:.4f},{e:.4f});out body;')


def baixar(pontos, pasta_cache):
    return baixar_osm(_consulta, "vias", pontos, pasta_cache)


URL_PREFEITURA = "https://transito.curitiba.pr.gov.br/fiscalizacaoeletronica"


def baixar_prefeitura(arquivo, dias=30):
    """A lista oficial de radares e lombadas da prefeitura, com as coordenadas. Baixa de novo a cada 30 dias."""
    import html
    import re
    import time
    import urllib.request
    from pathlib import Path
    arquivo = Path(arquivo)
    if arquivo.exists() and time.time() - arquivo.stat().st_mtime < dias * 86400:
        return
    pedido = urllib.request.Request(URL_PREFEITURA, headers={"User-Agent": "Mozilla/5.0 meus-caminhos"})
    pagina = urllib.request.urlopen(pedido, timeout=60).read().decode("utf-8", "ignore")
    out = []
    for it in pagina.split('<div class="item-lista">')[1:]:
        def campo(k):
            m = re.search(r'lbl' + k + r'_\d+">(.*?)</span>', it, re.S)
            return html.unescape(m[1].strip()) if m else ""
        m = re.search(r"verNoMapa\(&#39;(-?[\d.]+)&#39;,&#39;(-?[\d.]+)&#39;", it)
        if m:
            tipos = [x for x in re.findall(r"class='(icone-[a-z-]+|icn-[a-z-]+\d*)'", it) if x != "icone-discreto"]
            out.append({"rua": campo("Local"), "id": campo("Identificacao"), "trecho": campo("Trecho"),
                        "lat": float(m[1]), "lon": float(m[2]), "tipos": tipos})
    if len(out) > 100:  # a página mudou de jeito? então fica a lista antiga
        arquivo.write_text(json.dumps(out, ensure_ascii=False))


def _limite(txt):
    try:
        return int(str(txt).split()[0])
    except (ValueError, IndexError):
        return None


def rumo(lat1, lon1, lat2, lon2):
    dy = lat2 - lat1
    dx = (lon2 - lon1) * math.cos(math.radians(lat1))
    return math.degrees(math.atan2(dx, dy)) % 360


def _angulo(a, b):
    d = abs(a - b) % 360
    return min(d, 360 - d)


class Vias:
    def __init__(self, dados):
        self.grade, self.radares = {}, []
        for el in dados.get("elements", []):
            if el.get("type") == "way" and "geometry" in el:
                lim = _limite(el["tags"].get("maxspeed"))
                if not lim:
                    continue
                g = el["geometry"]
                mao_unica = el["tags"].get("oneway") in ("yes", "1")
                for a, b in zip(g, g[1:]):
                    seg = (a["lat"], a["lon"], b["lat"], b["lon"], lim, el["tags"].get("name", "sem nome"),
                           rumo(a["lat"], a["lon"], b["lat"], b["lon"]), mao_unica)
                    for c in self._celulas(a["lat"], a["lon"], b["lat"], b["lon"]):
                        self.grade.setdefault(c, []).append(seg)
            elif el.get("type") == "node" and el.get("tags", {}).get("highway") == "speed_camera":
                self.radares.append({"lat": el["lat"], "lon": el["lon"],
                                     "limite": _limite(el["tags"].get("maxspeed"))})
        for r in self.radares:
            r["rua"], r["limite"] = self._rua_do_radar(r)
            r["rua_osm"] = r["rua"]

    def _perto(self, lat, lon, ate):
        from .geo import dist_ponto_segmento
        i, j = int(lat // CELULA), int(lon // CELULA)
        out = []
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                for seg in self.grade.get((i + di, j + dj), []):
                    d = dist_ponto_segmento(lat, lon, *seg[:4])
                    if d <= ate:
                        out.append((d, seg))
        return sorted(out, key=lambda x: x[0])

    def _rua_do_radar(self, r):
        """A rua do radar: a que passa em cima dele; se ele estiver ao lado, a mais perto com o mesmo limite.
        Sem isso, o radar de 60 da transversal (ou da marginal) virava radar de 60 na Linha Verde, que é 70."""
        em_cima = self._perto(r["lat"], r["lon"], 6)
        if em_cima:
            seg = em_cima[0][1]
            return seg[5], r["limite"] or seg[4]
        mesmo = [s for _, s in self._perto(r["lat"], r["lon"], 40) if r["limite"] and s[4] == r["limite"]]
        return (mesmo[0][5], r["limite"]) if mesmo else (None, None)

    def com_prefeitura(self, arquivo):
        """Os radares de velocidade da lista oficial da prefeitura (dados/cache/fiscalizacao_prefeitura.json, baixada de
        transito.curitiba.pr.gov.br/fiscalizacaoeletronica), no lugar dos do OpenStreetMap, que tinham radar que não
        existe. Os da mesma rua a menos de 40 m (um por faixa ou sentido) viram um só."""
        from pathlib import Path
        if not Path(arquivo).exists():
            return self
        novos = []
        for o in json.loads(Path(arquivo).read_text(encoding="utf-8")):
            if "icone-velocidade" not in o["tipos"]:
                continue
            limite = next((int(x.rsplit("-", 1)[1]) for x in o["tipos"] if x.startswith("icn-velocidade-")), None)
            perto = self._perto(o["lat"], o["lon"], 30)
            rua_osm = perto[0][1][5] if perto else None
            limite = limite or (perto[0][1][4] if perto else None)
            if any(n["rua"] == o["rua"] and dist(n["lat"], n["lon"], o["lat"], o["lon"]) < 40 for n in novos):
                continue
            novos.append({"lat": o["lat"], "lon": o["lon"], "limite": limite, "rua": o["rua"], "rua_osm": rua_osm,
                          "onde": o["id"]})
        self.radares = novos
        return self

    def com_extras(self, arquivo, ignorados=None):
        """Radares que eu vi na rua e o mapa não tem (dados/radares_extras.json: rua, lat, lon, limite) e os que o
        mapa tem e eu conferi que não existem (dados/radares_ignorados.json: lat, lon)."""
        from pathlib import Path
        if ignorados and Path(ignorados).exists():
            fora = json.loads(Path(ignorados).read_text(encoding="utf-8"))
            self.radares = [r for r in self.radares
                            if not any(dist(r["lat"], r["lon"], f["lat"], f["lon"]) <= 15 for f in fora)]
        if Path(arquivo).exists():
            for r in json.loads(Path(arquivo).read_text(encoding="utf-8")):
                self.radares.append({"lat": r["lat"], "lon": r["lon"], "limite": r["limite"],
                                     "rua": r["rua"], "onde": r.get("onde", "")})
        return self

    @staticmethod
    def _celulas(la1, lo1, la2, lo2):
        i1, i2 = sorted((int(la1 // CELULA), int(la2 // CELULA)))
        j1, j2 = sorted((int(lo1 // CELULA), int(lo2 // CELULA)))
        return [(i, j) for i in range(i1, i2 + 1) for j in range(j1, j2 + 1)]

    def rua(self, lat, lon, direcao, ate=ATE_A_RUA):
        """O trecho de rua com limite mais perto, na mesma direção em que eu ia. Com duas ruas coladas (a Linha Verde
        e a marginal dela), vale a de limite maior: na dúvida, a favor do piloto."""
        from .geo import dist_ponto_segmento
        i, j = int(lat // CELULA), int(lon // CELULA)
        perto = []
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                for seg in self.grade.get((i + di, j + dj), []):
                    if direcao is not None:
                        ang = _angulo(direcao, seg[6])
                        if ang > MESMA_DIRECAO and (seg[7] or ang < 180 - MESMA_DIRECAO):
                            continue
                    d = dist_ponto_segmento(lat, lon, *seg[:4])
                    if d <= ate:
                        perto.append((-seg[4], d, seg))
        return min(perto, key=lambda x: x[:2])[2] if perto else None


def _kmh(v):
    """Velocidade de cada ponto em km/h, a mediana de 3 para tirar o pulo do GPS."""
    bruto = [x * 3.6 for x in v.vel]
    return [median(bruto[max(0, i - 1):i + 2]) for i in range(len(bruto))]


def _rumos(pts):
    out = []
    for i in range(len(pts)):
        a, b = pts[max(0, i - 2)], pts[min(len(pts) - 1, i + 2)]
        out.append(rumo(a.lat, a.lon, b.lat, b.lon) if dist(a.lat, a.lon, b.lat, b.lon) > 4 else None)
    return out


def reduzidas(v, sinaleiros, kmh, rumos):
    """Sinaleiros em que eu não parei, mas cheguei rápido, reduzi para menos de 20 km/h e passei."""
    out = []
    parei = {p.sinaleiro for p in v.paradas}
    pts = v.pontos
    for s in sinaleiros:
        if s.id not in v.sinaleiros_no_caminho or s.id in parei:
            continue
        k = min(range(len(pts)), key=lambda i: dist(pts[i].lat, pts[i].lon, s.lat, s.lon))
        tk = pts[k].t
        antes = [kmh[i] for i in range(len(pts)) if tk - 25 <= pts[i].t <= tk - 8]
        perto = [kmh[i] for i in range(len(pts)) if tk - 10 <= pts[i].t <= tk + 3]
        ra = [r for i, r in enumerate(rumos) if r is not None and tk - 20 <= pts[i].t <= tk - 8]
        rd = [r for i, r in enumerate(rumos) if r is not None and tk + 5 <= pts[i].t <= tk + 15]
        reto = ra and rd and _angulo(median(ra), median(rd)) <= 50  # virar a esquina (uns 90°) também faz reduzir; a Visconde do Rio Branco entorta 40° na Manoel Ribas
        if reto and antes and perto and max(antes) >= 30 and 5 <= min(perto) < 20:
            out.append(s.id)
    return out


def analisar(viagens, vias, sinaleiros):
    nomes = {s.id: s.nome for s in sinaleiros}
    por_rua, por_radar, por_viagem, red_por_sinal = {}, {}, [], {}
    for v in viagens:
        kmh, rumos, pts = _kmh(v), _rumos(v.pontos), v.pontos
        tempo = acima = dez = 0.0
        difs = []
        for i in range(1, len(pts)):
            dt = pts[i].t - pts[i - 1].t
            if dt > 10 or kmh[i] < ANDANDO or rumos[i] is None:
                continue
            seg = vias.rua(pts[i].lat, pts[i].lon, rumos[i])
            if not seg:
                continue
            lim, nome = seg[4], seg[5]
            tempo += dt
            difs.append(kmh[i] - lim)
            acima += dt if kmh[i] > lim else 0
            dez += dt if kmh[i] > lim + 10 else 0
            r = por_rua.setdefault((nome, lim), {"rua": nome, "limite": lim, "viagens": set(), "max": 0, "tempo": 0,
                                                 "acima": 0})
            r["viagens"].add(id(v))
            r["max"] = max(r["max"], kmh[i])
            r["tempo"] += dt
            r["acima"] += dt if kmh[i] > lim else 0
        radares = []
        for j, rad in enumerate(vias.radares):
            if not rad["limite"] or dist_ao_caminho(rad["lat"], rad["lon"], pts) > PERTO_DO_RADAR:
                continue
            perto = [i for i, p in enumerate(pts) if dist(p.lat, p.lon, rad["lat"], rad["lon"]) <= 30]
            k = min(perto, key=lambda i: dist(pts[i].lat, pts[i].lon, rad["lat"], rad["lon"]), default=None)
            minha = vias.rua(pts[k].lat, pts[k].lon, rumos[k], 30) if k is not None and rumos[k] is not None else None
            if not minha or minha[5] != rad.get("rua_osm", rad["rua"]):  # radar da rua que eu só cruzei
                continue
            perto = [kmh[i] for i in perto]
            vel = round(max(perto))
            radares.append({"rua": rad["rua"], "limite": rad["limite"], "vel": vel})
            rad.setdefault("onde", "")
            por_radar.setdefault(j, dict(rad, passagens=[]))["passagens"].append(vel)
        red = reduzidas(v, sinaleiros, kmh, rumos)
        for s in red:
            red_por_sinal[s] = red_por_sinal.get(s, 0) + 1
        por_viagem.append({
            "inicio": datetime.fromtimestamp(v.inicio).strftime("%d/%m %H:%M"), "origem": v.origem, "destino": v.destino,
            "medido_min": round(tempo / 60, 1),
            "acima_pct": round(100 * acima / tempo) if tempo else None,
            "dez_pct": round(100 * dez / tempo) if tempo else None,
            "dif_mediana": round(median(difs)) if difs else None,
            "radares": radares, "reduzidas": [nomes[s] for s in red],
        })
    ruas = [dict(r, viagens=len(r["viagens"]), max=round(r["max"]),
                 acima_pct=round(100 * r["acima"] / r["tempo"]) if r["tempo"] else 0, tempo=round(r["tempo"]))
            for r in por_rua.values() if r["tempo"] >= 20]
    ruas.sort(key=lambda r: -(r["max"] - r["limite"]))
    lista_radares = []
    for r in por_radar.values():
        maior = max(r["passagens"])
        lista_radares.append({"rua": r["rua"] + (f" ({r['onde']})" if r.get("onde") else ""), "lat": r["lat"], "lon": r["lon"], "limite": r["limite"],
                              "passagens": len(r["passagens"]), "maior": maior, "mediana": round(median(r["passagens"])),
                              "multaria": maior > r["limite"] + TOLERANCIA_RADAR})
    lista_radares.sort(key=lambda r: r["limite"] - r["maior"])
    medido = sum(x["medido_min"] for x in por_viagem)
    def media(k):
        vals = [(x[k], x["medido_min"]) for x in por_viagem if x[k] is not None]
        return round(sum(a * b for a, b in vals) / sum(b for _, b in vals)) if vals else None
    return {"viagens": por_viagem, "ruas": ruas[:25], "radares": lista_radares, "reduzidas": red_por_sinal,
            "resumo": {"medido_min": round(medido), "acima_pct": media("acima_pct"), "dez_pct": media("dez_pct"),
                       "dif_mediana": media("dif_mediana"), "radares": sum(len(x["radares"]) for x in por_viagem),
                       "radares_multaria": sum(1 for x in por_viagem for r in x["radares"]
                                               if r["vel"] > r["limite"] + TOLERANCIA_RADAR),
                       "reduzidas": sum(red_por_sinal.values())}}
