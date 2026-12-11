"""Os números da moto: abastecimentos, consumo, autonomia, km por mês e custo.

Três fontes, todas no PC:
- dados/moto/*.csv: a aba GASOLINA da planilha (2025) e o que eu anoto pelo `abastecer` e pelo `km`;
- o banco do financeiro (só leitura): as linhas "Completar Tanque da Moto" e as compras de oficina e peças;
- as notas fiscais do financeiro (só leitura): o preço do litro.

Sem hodômetro, o km é estimado pela gasolina: valor ÷ preço do litro × km por litro.
"""

import csv
import json
import sqlite3
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from statistics import median

FINANCEIRO = Path.home() / "dev/projetos/financeiro/dados"
VALOR_MINIMO = 25    # R$: abaixo disso, no posto, é lanche (a mesma regra do financeiro)
VALOR_CHEIO = 40     # R$: a partir disso eu considero que completei o tanque
JANELA_RITMO = 100   # dias para medir quantos km faço por dia hoje
PECAS = ("RIF MOTOS", "KAN KAN", "MOTOPECAS", "Arrumar a Moto")
SEGURO = "COONECTA"   # o seguro da moto
FORA = ("PISTA", "ROTA AEROPORTO", "JACOMAR", "PICHETH")  # pedágio, carro, mercado e a gasolina que paguei pra Bia


def _d(s):
    return date.fromisoformat(s[:10])


def _ler(arq):
    if not Path(arq).exists():
        return []
    with open(arq, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _num(x):
    return float(x) if x not in (None, "") else None


def _consulta(banco, sql, args=()):
    """Só leitura: o banco é do financeiro. Sem ele, a página sai só com os CSV."""
    if not Path(banco).exists():
        return []
    c = sqlite3.connect(f"file:{banco}?mode=ro", uri=True)
    try:
        return c.execute(sql, args).fetchall()
    except sqlite3.OperationalError as e:
        print(f"financeiro: não consegui ler {Path(banco).name} ({e})")
        return []
    finally:
        c.close()


def precos(financeiro=FINANCEIRO):
    """[(dia, R$ por litro)] pelas notas, já com o desconto."""
    por_dia = defaultdict(lambda: [0.0, 0.0])
    for dia, qtd, pago in _consulta(Path(financeiro) / "notas.sqlite", """
            select n.emissao, i.qtd, coalesce(i.valor_pago, i.valor) from itens i join notas n using(chave)
            where i.descricao like '%GASOLINA%' and i.qtd > 0"""):
        por_dia[_d(dia)][0] += qtd
        por_dia[_d(dia)][1] += pago
    return sorted((d, v / q) for d, (q, v) in por_dia.items())


def preco_no_dia(dia, lista, padrao):
    antes = [p for d, p in lista if d <= dia]
    return antes[-1] if antes else padrao


def _do_financeiro(financeiro):
    """[(dia, valor)] do que eu pus em "Completar Tanque" na CONTABIL, mais o que o banco viu depois disso."""
    banco = Path(financeiro) / "painel.sqlite"
    postos = [(_d(d), -v) for d, desc, v in _consulta(banco, """
                  select data, descricao, valor from lancamentos
                  where categoria = 'Gas stations' and valor < 0 order by data""")
              if not any(f in desc.upper() for f in FORA)]
    achados = []
    for quando, valor in _consulta(banco, """
            select quando, valor from meses where conta like '%Completar Tanque da Moto' and quando is not null
            and valor >= ? order by quando""", (VALOR_MINIMO,)):
        dia = _d(quando)
        # a data da planilha às vezes ficou a do mês anterior: vale a da compra de mesmo valor mais perto
        iguais = [d for d, v in postos if abs(v - valor) < 0.01 and abs((d - dia).days) <= 45]
        achados.append((min(iguais, key=lambda d: abs((d - dia).days)) if iguais else dia, valor))
    if achados:
        ultimo = max(d for d, _ in achados)
        achados += [(d, v) for d, v in postos if d > ultimo and VALOR_CHEIO <= v <= 90]
    return achados


def abastecimentos(pasta, cfg, financeiro=FINANCEIRO):
    lista_precos = precos(financeiro)
    out = []
    for l in _ler(Path(pasta) / "abastecimentos.csv"):
        valor, dia = _num(l["valor"]), _d(l["data"])
        litros = _num(l["litros"])
        out.append({"dia": dia, "valor": valor, "km": _num(l["km"]), "cheio": l["cheio"] == "1",
                    "litros": litros or valor / preco_no_dia(dia, lista_precos, cfg["preco_gasolina_sem_nota"]),
                    "estimado": litros is None})
    anotados = list(out)
    por_dia = defaultdict(float)
    for dia, valor in _do_financeiro(financeiro):
        if not any(abs((a["dia"] - dia).days) <= 1 and abs(a["valor"] - valor) < 1 for a in anotados):
            por_dia[dia] += valor
    for dia, valor in por_dia.items():
        preco = preco_no_dia(dia, lista_precos, cfg["preco_gasolina_sem_nota"])
        out.append({"dia": dia, "valor": valor, "km": None, "cheio": valor >= VALOR_CHEIO,
                    "litros": valor / preco, "estimado": True})
    return sorted(out, key=lambda a: a["dia"])


def consumo(abast):
    """km por litro, de tanque cheio a tanque cheio com o hodômetro anotado."""
    trechos, litros, ini = [], 0.0, None
    for a in abast:
        if ini is not None:
            litros += a["litros"]
        if a["cheio"] and a["km"]:
            if ini is not None and a["km"] > ini:
                trechos.append((a["km"] - ini, litros))
            ini, litros = a["km"], 0.0
    if not trechos:
        return None, []
    # a mediana, porque um abastecimento que esqueci de anotar infla o trecho inteiro (o de 02/10/2025 deu 66 km/l)
    return median(k / l for k, l in trechos), trechos


def _pecas(financeiro):
    banco = Path(financeiro) / "painel.sqlite"
    onde = " or ".join("descricao like ?" for _ in PECAS)
    likes = [f"%{p}%" for p in PECAS]
    out = [(_d(d), -v) for d, v in _consulta(
        banco, f"select data, valor from lancamentos where valor < 0 and ({onde})", likes)]
    out += [(_d(d), v) for d, v in _consulta(
        banco, "select quando, valor from meses where conta like '%Arrumar a Moto%' and quando is not null and valor > 0")]
    return out


def _seguro(financeiro):
    return [(_d(d), -v) for d, v in _consulta(
        Path(financeiro) / "painel.sqlite",
        "select data, valor from lancamentos where valor < 0 and descricao like ?", (f"%{SEGURO}%",))]


def km_por_mes(leituras, abast, kml, hoje):
    """{aaaa-mm: (km, estimado)}: dia a dia entre duas leituras do hodômetro; depois da última, pela gasolina."""
    por_dia = {}
    for (d0, k0), (d1, k1) in zip(leituras, leituras[1:]):
        n = (d1 - d0).days
        for i in range(n):
            por_dia[d0 + timedelta(i)] = ((k1 - k0) / n, False)
    fim = leituras[-1][0] if leituras else (abast[0]["dia"] if abast else hoje)
    cheios = [a["dia"] for a in abast if a["cheio"]]
    marcos = [d for d in cheios if d > fim]
    base = max([d for d in cheios if d <= fim], default=fim)
    for marco in marcos:  # o que pus agora é o que gastei desde o tanque cheio anterior
        km = kml * sum(a["litros"] for a in abast if base < a["dia"] <= marco)
        n = max((marco - base).days, 1)
        for i in range(n):
            por_dia.setdefault(base + timedelta(i), (km / n, True))
        base = marco
    out = {}
    for d, (km, est) in por_dia.items():
        m = d.isoformat()[:7]
        t = out.get(m, (0.0, False, 0))
        out[m] = (t[0] + km, t[1] or est, t[2] + 1)
    return out, por_dia


def calcular(pasta, hoje=None, financeiro=FINANCEIRO):
    hoje = hoje or date.today()
    pasta = Path(pasta)
    cfg = json.loads((pasta / "config.json").read_text(encoding="utf-8"))
    abast = [a for a in abastecimentos(pasta, cfg, financeiro) if a["dia"] <= hoje]
    kml, trechos = consumo(abast)
    if not abast or kml is None:
        return None
    anotadas = {(_d(l["data"]), float(l["km"])) for l in _ler(pasta / "km.csv")}
    anotadas |= {(a["dia"], a["km"]) for a in abast if a["km"]}
    leituras = []
    for d, k in sorted(anotadas):  # uma por dia, e o hodômetro nunca volta
        if leituras and leituras[-1][0] == d:
            leituras[-1] = (d, k)
        elif not leituras or k >= leituras[-1][1]:
            leituras.append((d, k))

    meses, por_dia = km_por_mes(leituras, abast, kml, hoje)
    recentes = [km for d, (km, _) in por_dia.items() if (hoje - d).days <= JANELA_RITMO]
    ritmo = sum(recentes) / len(recentes) if recentes else 0.0

    cheios = [a for a in abast if a["cheio"]]
    ultimo = cheios[-1]
    intervalos = [(b["dia"] - a["dia"]).days for a, b in zip(cheios, cheios[1:]) if b["dia"] > a["dia"]]
    base_km = median(a["litros"] for a in cheios) * kml   # quanto eu costumo rodar até abastecer
    depois = [(d, k) for d, k in leituras if d >= ultimo["dia"]]
    if len(depois) >= 2:
        rodado = depois[-1][1] - depois[0][1] + ritmo * (hoje - depois[-1][0]).days
    else:
        rodado = ritmo * (hoje - ultimo["dia"]).days
    autonomia = cfg["tanque_litros"] * kml
    extra = sum(a["litros"] for a in abast if a["dia"] > ultimo["dia"]) * kml
    resta = max(autonomia + extra - rodado, 0)

    def em(km):
        return hoje + timedelta(days=round(km / ritmo)) if ritmo else None

    ultima = leituras[-1] if leituras else None
    km_hoje = ultima[1] + sum(km for d, (km, _) in por_dia.items() if d >= ultima[0]) if ultima else None
    if km_hoje is not None and por_dia:
        km_hoje += ritmo * max((hoje - max(max(por_dia), ultima[0] - timedelta(1))).days - 1, 0)

    ini12 = hoje - timedelta(days=365)
    gas12 = sum(a["valor"] for a in abast if a["dia"] > ini12)
    km12 = sum(km for d, (km, _) in por_dia.items() if d > ini12)
    dias12 = sum(1 for d in por_dia if d > ini12)
    pecas = _pecas(financeiro)
    pecas12 = sum(v for d, v in pecas if ini12 < d <= hoje)
    seguro12 = sum(v for d, v in _seguro(financeiro) if ini12 < d <= hoje)
    preco = preco_no_dia(hoje, precos(financeiro), cfg["preco_gasolina_sem_nota"])

    por_mes = []
    for m in sorted(set(meses) | {a["dia"].isoformat()[:7] for a in abast}, reverse=True):
        do_mes = [a for a in abast if a["dia"].isoformat()[:7] == m]
        km, est, dias = meses.get(m, (None, True, 0))
        por_mes.append({"mes": m, "km": km, "estimado": est, "dias": dias, "vezes": len(do_mes),
                        "valor": sum(a["valor"] for a in do_mes)})
    return {
        "hoje": hoje, "cfg": cfg, "kml": kml, "trechos": len(trechos), "ritmo": ritmo, "preco": preco,
        "ultimo": ultimo, "intervalo": median(intervalos[-10:]) if intervalos else None,
        "valor_tipico": median(a["valor"] for a in cheios[-10:]), "base_km": base_km,
        "rodado": rodado, "resta": resta, "autonomia": autonomia,
        "abastecer_em": em(max(base_km + extra - rodado, 0)), "seca_em": em(resta),
        "leitura": ultima, "km_hoje": km_hoje, "km12": km12, "dias12": dias12, "gas12": gas12, "pecas12": pecas12,
        "seguro12": seguro12,
        "meses": por_mes, "abast": abast,
    }


def anotar(pasta, arquivo, campos, linha):
    arq = Path(pasta) / arquivo
    novo = not arq.exists()
    arq.parent.mkdir(parents=True, exist_ok=True)
    with open(arq, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, campos)
        if novo:
            w.writeheader()
        w.writerow(linha)
