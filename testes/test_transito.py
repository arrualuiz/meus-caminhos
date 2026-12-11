import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from caminhos import transito


class TestTransito(unittest.TestCase):
    def test_chegada_e_ate_quando_sair(self):
        pedidos = []

        def pedir(ponto, chave, **extra):
            pedidos.append(extra)
            return {"travelTimeInSeconds": 1500, "trafficDelayInSeconds": 120}

        with tempfile.TemporaryDirectory() as d:
            pasta = Path(d)
            p = {"de": [0, 0], "para": [1, 1], "extra_s": 120}
            (pasta / "transito.json").write_text(json.dumps({"ida": p, "volta": p}))
            (pasta / "config.json").write_text(json.dumps({"entrada": "8:30"}))
            (pasta / "chave").write_text("x")
            with mock.patch.object(transito, "CHAVE", pasta / "chave"):
                c = transito.calcular(pasta, datetime(2026, 12, 11, 7, 50, tzinfo=transito.FUSO), pedir)
        self.assertEqual((c["trecho"], c["minutos"], c["chegada"], c["atraso"]), ("ida", 27, "08h17", 2))
        self.assertEqual(c["sair_ate"], "hoje, até 08h03")
        self.assertEqual(pedidos[1]["arriveAt"], "2026-12-11T08:28:00-03:00")

    def test_fim_de_semana_vai_para_segunda(self):
        sexta = datetime(2026, 12, 11, 9, 0, tzinfo=transito.FUSO)
        self.assertEqual(transito.proximo_expediente(sexta, "8:30").day, 14)
