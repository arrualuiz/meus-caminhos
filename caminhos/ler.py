"""Lê os arquivos do GPSLogger (CSV ou GPX) e limpa os pontos ruins."""

import csv
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

from .geo import Ponto, dist_pontos

PRECISAO_MAXIMA = 35.0      # metros; ponto pior que isso é descartado
VELOCIDADE_IMPOSSIVEL = 55.0  # m/s (~200 km/h): salto de GPS


def ler_tempo(texto):
    texto = texto.strip()
    if not texto:
        return None
    try:
        n = float(texto)
        return n / 1000 if n > 1e11 else n
    except ValueError:
        pass
    dt = datetime.fromisoformat(texto.replace("Z", "+00:00"))
    return dt.timestamp()  # sem fuso: entende como hora deste PC


def _numero(texto):
    if texto is None:
        return None
    texto = texto.strip()
    if not texto:
        return None
    try:
        return float(texto)
    except ValueError:
        return None


def _coluna(colunas, *nomes):
    for n in nomes:
        if n in colunas:
            return colunas[n]
    return None


def ler_csv(caminho):
    pontos = []
    with open(caminho, newline="", encoding="utf-8-sig") as f:
        leitor = csv.DictReader(f)
        colunas = {c.strip().lower(): c for c in (leitor.fieldnames or [])}
        c_lat = _coluna(colunas, "lat", "latitude")
        c_lon = _coluna(colunas, "lon", "lng", "longitude")
        c_t = _coluna(colunas, "time", "timestamp_ms", "timestamp", "date time", "data")
        c_prec = _coluna(colunas, "accuracy", "acc", "accuracy(m)", "precisao")
        c_vel = _coluna(colunas, "speed", "speed(m/s)", "velocidade")
        if not (c_lat and c_lon and c_t):
            raise ValueError(f"{caminho}: não achei as colunas de latitude, longitude e hora")
        for linha in leitor:
            lat, lon = _numero(linha.get(c_lat)), _numero(linha.get(c_lon))
            t = ler_tempo(linha.get(c_t) or "")
            if lat is None or lon is None or t is None:
                continue
            pontos.append(Ponto(t, lat, lon,
                                _numero(linha.get(c_prec)) if c_prec else None,
                                _numero(linha.get(c_vel)) if c_vel else None))
    return pontos


def _local(tag):
    return tag.rsplit("}", 1)[-1].lower()


def ler_gpx(caminho):
    pontos = []
    for _, el in ET.iterparse(caminho):
        if _local(el.tag) != "trkpt":
            continue
        dados = {_local(f.tag): (f.text or "") for f in el.iter()}
        t = ler_tempo(dados.get("time", ""))
        if t is not None:
            pontos.append(Ponto(t, float(el.get("lat")), float(el.get("lon")),
                                _numero(dados.get("accuracy")), _numero(dados.get("speed"))))
        el.clear()
    return pontos


def ler_pasta(pasta):
    """Todos os .csv e .gpx da pasta (e subpastas), juntos e em ordem de hora."""
    pontos = []
    for arq in sorted(Path(pasta).rglob("*")):
        sufixo = arq.suffix.lower()
        if sufixo == ".csv":
            pontos += ler_csv(arq)
        elif sufixo == ".gpx":
            pontos += ler_gpx(arq)
    return limpar(pontos)


def limpar(pontos):
    """Tira ponto repetido, ponto impreciso e salto impossível."""
    pontos = sorted(pontos, key=lambda p: p.t)
    limpos = []
    for p in pontos:
        if p.prec is not None and p.prec > PRECISAO_MAXIMA:
            continue
        if limpos:
            ant = limpos[-1]
            dt = p.t - ant.t
            if dt <= 0:
                continue
            if dt < 120 and dist_pontos(ant, p) / dt > VELOCIDADE_IMPOSSIVEL:
                continue
        limpos.append(p)
    return limpos
