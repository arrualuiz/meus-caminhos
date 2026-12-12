"""Sinaleiros do OpenStreetMap: baixa uma vez, guarda no cache e liga as paradas a eles."""

import json
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from .geo import caixa, dist, dist_ao_caminho

# o principal cai às vezes (502, 504): tento os outros na ordem
OVERPASS = ["https://overpass-api.de/api/interpreter",
            "https://overpass.private.coffee/api/interpreter",
            "https://overpass.kumi.systems/api/interpreter"]
JUNTA_NOS = 35          # m: nós de sinaleiro do mesmo cruzamento viram um só
PARADA_NO_SINALEIRO = 45  # m entre o fim da parada e o sinaleiro
PASSOU_PELO_SINALEIRO = 25  # m entre o caminho e o sinaleiro
NAO_E_RUA = {"busway", "footway", "cycleway", "path", "pedestrian", "steps", "service"}


@dataclass
class Sinaleiro:
    id: int
    lat: float
    lon: float
    nome: str
    nos: list = field(default_factory=list)  # [(lat, lon)] de cada nó do cruzamento


def _consulta(s, w, n, e):
    return (f'[out:json][timeout:90];'
            f'node["highway"="traffic_signals"]({s:.4f},{w:.4f},{n:.4f},{e:.4f})->.s;'
            f'.s out body;way(bn.s)["highway"]["name"];out body;')


def baixar(pontos, pasta_cache):
    """Baixa (ou lê do cache) os sinaleiros da região dos pontos. Devolve o JSON do Overpass."""
    return baixar_osm(_consulta, "semaforos", pontos, pasta_cache)


def baixar_osm(consulta, prefixo, pontos, pasta_cache):
    """Pergunta ao Overpass sobre a região dos pontos (só o retângulo, nunca os trajetos) e guarda no cache."""
    s, w, n, e = caixa(pontos, folga_m=500)
    # arredonda para o cache servir de novo quando os trajetos forem parecidos
    s, w = (int(s * 100) - 1) / 100, (int(w * 100) - 1) / 100
    n, e = (int(n * 100) + 1) / 100, (int(e * 100) + 1) / 100
    pasta_cache = Path(pasta_cache)
    pasta_cache.mkdir(parents=True, exist_ok=True)

    for arq in pasta_cache.glob(f"{prefixo}_*.json"):
        cs, cw, cn, ce = (float(x) for x in arq.stem.split("_")[1:5])
        if cs <= s and cw <= w and cn >= n and ce >= e:
            return json.loads(arq.read_text())

    corpo = urllib.parse.urlencode({"data": consulta(s, w, n, e)}).encode()
    erros = []
    for url in OVERPASS:
        pedido = urllib.request.Request(url, data=corpo, headers={"User-Agent": "meus-caminhos/0.1"})
        try:
            with urllib.request.urlopen(pedido, timeout=180) as r:
                dados = json.load(r)
            break
        except (OSError, ValueError) as erro:
            erros.append(f"{url}: {erro}")
    else:
        raise RuntimeError("Não consegui baixar do OpenStreetMap. Tente mais tarde ou use --sem-internet.\n"
                           + "\n".join(erros))
    (pasta_cache / f"{prefixo}_{s}_{w}_{n}_{e}.json").write_text(json.dumps(dados))
    return dados


def agrupar(dados):
    """Junta os nós do mesmo cruzamento e dá nome pelas ruas (Rua A × Rua B)."""
    nos = [el for el in dados.get("elements", []) if el.get("type") == "node"]
    ruas_do_no = {}
    for el in dados.get("elements", []):
        if el.get("type") == "way":
            tags = el.get("tags", {})
            nome = tags.get("name")
            if tags.get("highway") in NAO_E_RUA or (nome or "").lower().startswith("canaleta"):
                continue
            for no in el.get("nodes", []):
                ruas_do_no.setdefault(no, set()).add(nome)

    grupos = []  # [lat, lon, quantos, ruas, nós]
    for no in nos:
        for g in grupos:
            if dist(g[0], g[1], no["lat"], no["lon"]) <= JUNTA_NOS:
                k = g[2]
                g[0] = (g[0] * k + no["lat"]) / (k + 1)
                g[1] = (g[1] * k + no["lon"]) / (k + 1)
                g[2] += 1
                g[3] |= ruas_do_no.get(no["id"], set())
                g[4].append((no["lat"], no["lon"]))
                break
        else:
            grupos.append([no["lat"], no["lon"], 1, set(ruas_do_no.get(no["id"], set())), [(no["lat"], no["lon"])]])

    sinaleiros = []
    for i, (lat, lon, _, ruas, nos_do_grupo) in enumerate(grupos):
        nome = " × ".join(sorted(r for r in ruas if r)) or "Sinaleiro sem nome no mapa"
        sinaleiros.append(Sinaleiro(i, lat, lon, nome, nos_do_grupo))
    return sinaleiros


def com_extras(sinaleiros, arquivo):
    """Os sinaleiros que o OpenStreetMap ainda não tem e eu vi na rua: dados/sinaleiros_extras.json,
    uma lista de {"nome", "lat", "lon"}."""
    if not Path(arquivo).exists():
        return sinaleiros
    extras = json.loads(Path(arquivo).read_text(encoding="utf-8"))
    return sinaleiros + [Sinaleiro(len(sinaleiros) + i, e["lat"], e["lon"], f"{e['nome']} (cadastrado por mim)")
                         for i, e in enumerate(extras)]


def ligar(viagens, sinaleiros):
    """Marca em cada parada o sinaleiro onde ela foi e em cada viagem os sinaleiros por onde passou."""
    for v in viagens:
        s, w, n, e = caixa(v.pontos, folga_m=60)
        perto = [x for x in sinaleiros if s <= x.lat <= n and w <= x.lon <= e]
        for p in v.paradas:
            melhor, menor = None, PARADA_NO_SINALEIRO
            for x in perto:
                # até o nó mais perto: num cruzamento grande, o centro do grupo pode ficar a 60 m da faixa
                d = min(dist(p.lat, p.lon, la, lo) for la, lo in (x.nos or [(x.lat, x.lon)]))
                if d <= menor:
                    melhor, menor = x.id, d
            p.sinaleiro = melhor
        v.sinaleiros_no_caminho = [x.id for x in perto
                                   if dist_ao_caminho(x.lat, x.lon, v.pontos) <= PASSOU_PELO_SINALEIRO]
        # parou num sinaleiro = passou por ele, mesmo que o GPS tenha cortado a esquina
        for p in v.paradas:
            if p.sinaleiro is not None and p.sinaleiro not in v.sinaleiros_no_caminho:
                v.sinaleiros_no_caminho.append(p.sinaleiro)
