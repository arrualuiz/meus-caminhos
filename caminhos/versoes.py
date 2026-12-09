"""Lugares (de onde saio e aonde chego) e as versões de cada trajeto."""

import json
import math
from pathlib import Path

from .geo import dist, para_metros

RAIO_LUGAR = 300        # m
TAMANHO_CELULA = 60     # m
PARECIDO = 0.7          # 70% do caminho em comum = mesma versão


def nomear_lugares(viagens, arquivo):
    """Liga o começo e o fim de cada viagem a um lugar do lugares.json (cria os que faltam).

    O arquivo é meu: troco "Lugar 1" por "Casa", "Trabalho" etc. e a próxima análise usa o nome novo.
    """
    arquivo = Path(arquivo)
    lugares = json.loads(arquivo.read_text()) if arquivo.exists() else []

    def achar(lat, lon):
        melhor, menor = None, RAIO_LUGAR
        for lugar in lugares:
            d = dist(lat, lon, lugar["lat"], lugar["lon"])
            if d <= menor:
                melhor, menor = lugar, d
        if melhor is None:
            melhor = {"nome": f"Lugar {len(lugares) + 1}", "lat": round(lat, 5), "lon": round(lon, 5)}
            lugares.append(melhor)
        return melhor["nome"]

    for v in viagens:
        v.origem = achar(v.pontos[0].lat, v.pontos[0].lon)
        v.destino = achar(v.pontos[-1].lat, v.pontos[-1].lon)

    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(json.dumps(lugares, ensure_ascii=False, indent=2) + "\n")
    return lugares


def celulas(viagem):
    """O caminho como um conjunto de quadradinhos de 60 m."""
    lat0 = viagem.pontos[0].lat
    cels = set()
    anterior = None
    for p in viagem.pontos:
        x, y = para_metros(p.lat, p.lon, lat0)
        if anterior:
            ax, ay = anterior
            passos = max(1, int(math.hypot(x - ax, y - ay) // (TAMANHO_CELULA / 2)))
            for k in range(1, passos + 1):
                f = k / passos
                cels.add((int((ax + f * (x - ax)) // TAMANHO_CELULA),
                          int((ay + f * (y - ay)) // TAMANHO_CELULA)))
        else:
            cels.add((int(x // TAMANHO_CELULA), int(y // TAMANHO_CELULA)))
        anterior = (x, y)
    return cels


def _vizinhanca(cels):
    return {(x + dx, y + dy) for x, y in cels for dx in (-1, 0, 1) for dy in (-1, 0, 1)}


def parecido(a, b):
    """Quanto dos dois caminhos é comum (0 a 1), com folga de um quadradinho para o erro do GPS."""
    if not a or not b:
        return 0.0
    return min(len(a & _vizinhanca(b)) / len(a), len(b & _vizinhanca(a)) / len(b))


def separar_versoes(viagens):
    """Dentro de cada trajeto (origem → destino), junta as viagens que fizeram o mesmo caminho."""
    grupos = {}
    for v in viagens:
        grupos.setdefault((v.origem, v.destino), []).append(v)

    for lista in grupos.values():
        versoes = []  # cada uma: lista de (viagem, celulas)
        for v in sorted(lista, key=lambda x: x.inicio):
            c = celulas(v)
            melhor, maior = None, PARECIDO
            for versao in versoes:
                s = max(parecido(c, cv) for _, cv in versao)
                if s >= maior:
                    melhor, maior = versao, s
            if melhor is None:
                versoes.append([(v, c)])
            else:
                melhor.append((v, c))
        versoes.sort(key=len, reverse=True)
        for i, versao in enumerate(versoes):
            for v, _ in versao:
                v.versao = chr(ord("A") + i) if i < 26 else f"V{i + 1}"
    return grupos
