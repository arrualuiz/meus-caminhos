"""Contas de distância e os tipos básicos (ponto de GPS)."""

import math
from dataclasses import dataclass

RAIO_TERRA = 6371000.0


@dataclass
class Ponto:
    t: float            # segundos desde 1970 (UTC)
    lat: float
    lon: float
    prec: float | None = None   # precisão informada pelo GPS, em metros
    vel: float | None = None    # velocidade informada pelo GPS, em m/s


def dist(lat1, lon1, lat2, lon2):
    """Distância em metros entre dois pontos (haversine)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * RAIO_TERRA * math.asin(math.sqrt(min(1.0, a)))


def dist_pontos(a, b):
    return dist(a.lat, a.lon, b.lat, b.lon)


def para_metros(lat, lon, lat0):
    """Projeção plana simples (boa para alguns quilômetros): devolve (x, y) em metros."""
    x = math.radians(lon) * RAIO_TERRA * math.cos(math.radians(lat0))
    y = math.radians(lat) * RAIO_TERRA
    return x, y


def dist_ponto_segmento(lat, lon, a_lat, a_lon, b_lat, b_lon):
    """Distância em metros de um ponto até o segmento AB."""
    px, py = para_metros(lat, lon, lat)
    ax, ay = para_metros(a_lat, a_lon, lat)
    bx, by = para_metros(b_lat, b_lon, lat)
    dx, dy = bx - ax, by - ay
    comp2 = dx * dx + dy * dy
    if comp2 == 0:
        return math.hypot(px - ax, py - ay)
    u = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / comp2))
    return math.hypot(px - (ax + u * dx), py - (ay + u * dy))


def dist_ao_caminho(lat, lon, pontos):
    """Menor distância em metros entre um lugar e o caminho (lista de Ponto)."""
    if len(pontos) == 1:
        return dist(lat, lon, pontos[0].lat, pontos[0].lon)
    melhor = float("inf")
    for a, b in zip(pontos, pontos[1:]):
        d = dist_ponto_segmento(lat, lon, a.lat, a.lon, b.lat, b.lon)
        if d < melhor:
            melhor = d
    return melhor


def caixa(pontos, folga_m=0.0):
    """(sul, oeste, norte, leste) que cobre os pontos, com folga em metros."""
    s = min(p.lat for p in pontos)
    n = max(p.lat for p in pontos)
    w = min(p.lon for p in pontos)
    e = max(p.lon for p in pontos)
    dlat = folga_m / 111_320
    dlon = folga_m / (111_320 * max(0.1, math.cos(math.radians((s + n) / 2))))
    return s - dlat, w - dlon, n + dlat, e + dlon
