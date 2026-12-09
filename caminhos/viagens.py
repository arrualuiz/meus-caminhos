"""Corta a gravação em viagens e acha as paradas de cada uma."""

from dataclasses import dataclass, field

from .geo import dist_pontos

BURACO = 300           # s sem ponto = terminou uma viagem
ESTACIONADO = 300      # s parado no mesmo lugar = moto estacionada
RAIO_ESTACIONADO = 50  # m
DISTANCIA_MINIMA = 500  # m para contar como viagem
DURACAO_MINIMA = 120   # s

LIMIAR_PARADO = 1.4    # m/s (~5 km/h): abaixo disso estou parado
PARADA_MINIMA = 8      # s
JUNTA_PARADAS = 8      # s andando entre duas paradas que viram uma só (fila do sinaleiro)
JUNTA_DISTANCIA = 60   # m


@dataclass
class Parada:
    inicio: float
    fim: float
    lat: float          # onde eu estava quando a parada acabou (mais perto do sinaleiro)
    lon: float
    sinaleiro: int | None = None

    @property
    def duracao(self):
        return self.fim - self.inicio


@dataclass
class Viagem:
    pontos: list
    vel: list
    paradas: list = field(default_factory=list)
    origem: str = ""
    destino: str = ""
    versao: str = ""
    sinaleiros_no_caminho: list = field(default_factory=list)

    @property
    def inicio(self):
        return self.pontos[0].t

    @property
    def fim(self):
        return self.pontos[-1].t

    @property
    def duracao(self):
        return self.fim - self.inicio

    @property
    def distancia(self):
        return sum(dist_pontos(a, b) for a, b in zip(self.pontos, self.pontos[1:]))

    @property
    def tempo_parado(self):
        return sum(p.duracao for p in self.paradas)

    @property
    def tempo_sinaleiro(self):
        return sum(p.duracao for p in self.paradas if p.sinaleiro is not None)


def velocidades(pontos):
    """Velocidade de cada ponto: a do GPS quando tem, senão a calculada pelos vizinhos."""
    n = len(pontos)
    vel = []
    for i, p in enumerate(pontos):
        if p.vel is not None:
            vel.append(p.vel)
            continue
        a, b = pontos[max(0, i - 1)], pontos[min(n - 1, i + 1)]
        dt = b.t - a.t
        vel.append(dist_pontos(a, b) / dt if dt > 0 else 0.0)
    return vel


def _trechos_estacionado(pontos):
    """Intervalos [i, j] em que fiquei mais de ESTACIONADO segundos no mesmo lugar."""
    trechos = []
    i, n = 0, len(pontos)
    while i < n:
        j = i
        while j + 1 < n and dist_pontos(pontos[i], pontos[j + 1]) <= RAIO_ESTACIONADO:
            j += 1
        if pontos[j].t - pontos[i].t >= ESTACIONADO:
            trechos.append((i, j))
            i = j + 1
        else:
            i += 1
    return trechos


def _aparar(pontos, vel):
    """Tira o tempo parado no começo e no fim (esquentando a moto, tirando o capacete)."""
    ini, fim = 0, len(pontos) - 1
    while ini < fim and vel[ini] < LIMIAR_PARADO:
        ini += 1
    while fim > ini and vel[fim] < LIMIAR_PARADO:
        fim -= 1
    return pontos[ini:fim + 1], vel[ini:fim + 1]


def separar_viagens(pontos):
    blocos, atual = [], []
    for p in pontos:
        if atual and p.t - atual[-1].t > BURACO:
            blocos.append(atual)
            atual = []
        atual.append(p)
    if atual:
        blocos.append(atual)

    pedacos = []
    for bloco in blocos:
        ini = 0
        for i, j in _trechos_estacionado(bloco):
            pedacos.append(bloco[ini:i + 1])
            ini = j
        pedacos.append(bloco[ini:])

    viagens = []
    for pedaco in pedacos:
        if len(pedaco) < 3:
            continue
        pts, vel = _aparar(pedaco, velocidades(pedaco))
        if len(pts) < 3:
            continue
        v = Viagem(pts, vel)
        if v.distancia >= DISTANCIA_MINIMA and v.duracao >= DURACAO_MINIMA:
            v.paradas = achar_paradas(v)
            viagens.append(v)
    return viagens


def achar_paradas(viagem):
    pts, vel = viagem.pontos, viagem.vel
    corridas, ini = [], None
    for i, v in enumerate(vel):
        if v < LIMIAR_PARADO:
            if ini is None:
                ini = i
        elif ini is not None:
            corridas.append((ini, i - 1))
            ini = None
    if ini is not None:
        corridas.append((ini, len(vel) - 1))

    # fila do sinaleiro: paro, ando uns metros, paro de novo = uma parada só
    juntas = []
    for a, b in corridas:
        if juntas:
            pa, pb = juntas[-1]
            if (pts[a].t - pts[pb].t <= JUNTA_PARADAS
                    and dist_pontos(pts[pb], pts[a]) <= JUNTA_DISTANCIA):
                juntas[-1] = (pa, b)
                continue
        juntas.append((a, b))

    paradas = []
    for a, b in juntas:
        if pts[b].t - pts[a].t >= PARADA_MINIMA:
            paradas.append(Parada(pts[a].t, pts[b].t, pts[b].lat, pts[b].lon))
    return paradas
