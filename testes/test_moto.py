import json
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path

from caminhos import moto


class TestMoto(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self.tmp.name)
        (self.pasta / "config.json").write_text(json.dumps({"tanque_litros": 12, "preco_gasolina_sem_nota": 5}))
        (self.pasta / "abastecimentos.csv").write_text(
            "data,valor,litros,km,cheio\n2026-01-01,40,8,1000,1\n2026-01-05,10,2,,0\n2026-01-11,30,6,1400,1\n"
            "2026-01-21,40,8,1800,1\n")

    def tearDown(self):
        self.tmp.cleanup()

    def calcular(self, dia):
        return moto.calcular(self.pasta, hoje=dia, financeiro=self.pasta)

    def test_consumo_soma_o_abastecimento_parcial(self):
        d = self.calcular(date(2026, 1, 21))
        self.assertEqual(d["trechos"], 2)      # 400 km com 2 + 6 litros e 400 km com 8 litros
        self.assertAlmostEqual(d["kml"], 50)

    def test_autonomia(self):
        d = self.calcular(date(2026, 1, 26))   # 40 km por dia, 5 dias depois do tanque cheio
        self.assertAlmostEqual(d["ritmo"], 40)
        self.assertAlmostEqual(d["rodado"], 200)
        self.assertAlmostEqual(d["resta"], 400)
        self.assertEqual(d["seca_em"], date(2026, 2, 5))

    def test_le_o_financeiro_sem_repetir_o_que_anotei(self):
        c = sqlite3.connect(self.pasta / "painel.sqlite")
        c.execute("create table lancamentos (data, descricao, valor, categoria)")
        c.execute("create table meses (conta, quando, valor)")
        c.executemany("insert into meses values ('1ª - Completar Tanque da Moto', ?, ?)",
                      [("2026-01-21", 40.0), ("2026-01-30", 45.0), ("2026-01-31", 10.0)])
        c.execute("insert into lancamentos values ('2026-02-02', 'POSTO X', -45.0, 'Gas stations')")
        c.commit()
        c.close()
        d = self.calcular(date(2026, 2, 3))
        novos = [a for a in d["abast"] if a["dia"] > date(2026, 1, 21)]
        self.assertEqual([(a["dia"], a["valor"]) for a in novos], [(date(2026, 2, 2), 45.0)])  # data do banco; lanche fora


if __name__ == "__main__":
    unittest.main()
