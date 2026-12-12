import json
import tempfile
import unittest
from pathlib import Path

from caminhos import analise, exemplo, semaforos, versoes
from caminhos.geo import Ponto
from caminhos.ler import ler_csv, ler_gpx, limpar
from caminhos.viagens import Parada, Viagem, achar_paradas, separar_viagens, velocidades


def reta(t0, n, passo=2.0, vel=12.0, lat0=-25.43, lon0=-49.27, parar_em=None, parar_por=0):
    """Pontos andando para o norte; para parar_por segundos no ponto parar_em."""
    pts, t, y = [], t0, 0.0
    for i in range(n):
        if i == parar_em:
            fim = t + parar_por
            while t < fim:
                pts.append(Ponto(t, lat0 + y / 111_320, lon0))
                t += passo
        y += vel * passo
        pts.append(Ponto(t, lat0 + y / 111_320, lon0))
        t += passo
    return pts


class TestLer(unittest.TestCase):
    def test_csv_do_gpslogger(self):
        with tempfile.TemporaryDirectory() as d:
            arq = Path(d) / "a.csv"
            arq.write_text("time,lat,lon,elevation,accuracy,bearing,speed\n"
                           "2026-12-09T10:00:00.000Z,-25.43,-49.27,900,5,0,3.2\n"
                           "2026-12-09T10:00:02.000Z,-25.4301,-49.27,900,80,0,3.1\n")
            pts = limpar(ler_csv(arq))
            self.assertEqual(len(pts), 1)  # o segundo tem precisão ruim
            self.assertAlmostEqual(pts[0].vel, 3.2)

    def test_gpx(self):
        with tempfile.TemporaryDirectory() as d:
            arq = Path(d) / "a.gpx"
            arq.write_text('<?xml version="1.0"?><gpx xmlns="http://www.topografix.com/GPX/1/1"><trk><trkseg>'
                           '<trkpt lat="-25.43" lon="-49.27"><time>2026-12-09T10:00:00Z</time></trkpt>'
                           '<trkpt lat="-25.4301" lon="-49.27"><time>2026-12-09T10:00:02Z</time></trkpt>'
                           '</trkseg></trk></gpx>')
            pts = ler_gpx(arq)
            self.assertEqual(len(pts), 2)
            self.assertEqual(pts[1].t - pts[0].t, 2)

    def test_salto_de_gps_sai(self):
        pts = reta(0, 5)
        pts.insert(3, Ponto(pts[2].t + 1, -25.0, -49.0))
        self.assertEqual(len(limpar(pts)), 5)


class TestParadas(unittest.TestCase):
    def test_uma_parada_de_40_s(self):
        pts = reta(0, 100, parar_em=50, parar_por=40)
        v = Viagem(pts, velocidades(pts))
        paradas = achar_paradas(v)
        self.assertEqual(len(paradas), 1)
        self.assertAlmostEqual(paradas[0].duracao, 40, delta=6)

    def test_fila_vira_uma_parada(self):
        pts = reta(0, 100, parar_em=50, parar_por=30)
        # andar 2 pontos devagar e parar de novo
        meio = pts[60]
        extra = [Ponto(meio.t + k * 2, meio.lat, meio.lon) for k in range(1, 11)]
        pts = pts[:61] + extra + [Ponto(p.t + 20, p.lat, p.lon) for p in pts[61:]]
        v = Viagem(pts, velocidades(pts))
        self.assertTrue(len(achar_paradas(v)) <= 2)

    def test_buraco_separa_viagens(self):
        a = reta(0, 100)
        b = reta(a[-1].t + 3600, 100)
        self.assertEqual(len(separar_viagens(a + b)), 2)


class TestVersoes(unittest.TestCase):
    def test_mesmo_caminho_e_parecido(self):
        a = Viagem(reta(0, 100), [])
        b = Viagem(reta(0, 100, lon0=-49.27003), [])  # 3 m ao lado
        c = Viagem(reta(0, 100, lon0=-49.28), [])     # 1 km ao lado
        self.assertGreater(versoes.parecido(versoes.celulas(a), versoes.celulas(b)), 0.9)
        self.assertLess(versoes.parecido(versoes.celulas(a), versoes.celulas(c)), 0.1)


class TestExemploDePontaAPonta(unittest.TestCase):
    """Os trajetos inventados têm gabarito: a análise precisa acertar as versões e as paradas."""

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        pasta = Path(cls.dir.name)
        cls.n = exemplo.gerar(pasta)
        cls.gabarito = json.loads((pasta / "gabarito.json").read_text())
        from caminhos.ler import ler_pasta
        cls.viagens = separar_viagens(ler_pasta(pasta / "brutos"))
        sinal = semaforos.agrupar(json.loads((pasta / "semaforos.json").read_text()))
        semaforos.ligar(cls.viagens, sinal)
        versoes.nomear_lugares(cls.viagens, pasta / "lugares.json")
        versoes.separar_versoes(cls.viagens)
        cls.dados = analise.analisar(cls.viagens, sinal)

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def test_achou_todas_as_viagens(self):
        self.assertEqual(len(self.viagens), self.n)

    def test_dois_lugares_e_dois_trajetos(self):
        self.assertEqual(len(self.dados["trajetos"]), 2)

    def test_versoes_batem_com_o_gabarito(self):
        for v, g in zip(sorted(self.viagens, key=lambda x: x.inicio), self.gabarito):
            self.assertAlmostEqual(v.inicio, g["inicio"], delta=60)
        # mesma versão de verdade <=> mesma versão encontrada (as letras podem trocar)
        pares = {}
        for v, g in zip(sorted(self.viagens, key=lambda x: x.inicio), self.gabarito):
            chave = (v.origem, v.destino, g["versao"])
            pares.setdefault(chave, set()).add(v.versao)
        for chave, achadas in pares.items():
            self.assertEqual(len(achadas), 1, chave)

    def test_paradas_batem_com_o_gabarito(self):
        achadas = sum(sum(1 for p in v.paradas if p.sinaleiro is not None) for v in self.viagens)
        verdade = sum(g["paradas"] for g in self.gabarito)
        self.assertAlmostEqual(achadas, verdade, delta=max(2, verdade * 0.1))

    def test_recomenda_a_rua_rapida(self):
        for t in self.dados["trajetos"]:
            rapida = {v.versao for v, g in zip(sorted(self.viagens, key=lambda x: x.inicio), self.gabarito)
                      if (v.origem, v.destino) == (t["origem"], t["destino"]) and g["versao"] == "A"}
            self.assertEqual({t["melhor"]}, rapida)


if __name__ == "__main__":
    unittest.main()


class TestCruzamentoGrande(unittest.TestCase):
    def test_parada_vale_pelo_no_mais_perto_e_nao_pelo_centro(self):
        # três nós em fila, a 20 m um do outro: o centro fica no do meio; paro 30 m depois do último
        m = 1 / 111_320
        nos = [{"type": "node", "id": i, "lat": -25.43 + i * 20 * m, "lon": -49.27} for i in range(3)]
        sin = semaforos.agrupar({"elements": nos})
        self.assertEqual(len(sin), 1)
        v = Viagem(reta(0, 80, lat0=-25.43 - 100 * m), [])
        v.paradas = [Parada(0, 40, -25.43 + 70 * m, -49.27)]  # 50 m do centro, 30 m do último nó
        semaforos.ligar([v], sin)
        self.assertEqual(v.paradas[0].sinaleiro, 0)

    def test_sinaleiro_cadastrado_a_mao(self):
        with tempfile.TemporaryDirectory() as d:
            arq = Path(d) / "sinaleiros_extras.json"
            arq.write_text(json.dumps([{"nome": "Rua A × Rua B", "lat": -25.4, "lon": -49.2}]))
            sin = semaforos.com_extras([semaforos.Sinaleiro(0, -25.5, -49.3, "X")], arq)
        self.assertEqual([(s.id, s.nome) for s in sin], [(0, "X"), (1, "Rua A × Rua B (cadastrado por mim)")])
