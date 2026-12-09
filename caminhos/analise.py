"""Junta tudo: os números de cada trajeto, de cada versão e de cada sinaleiro."""

from datetime import datetime
from statistics import median

FAIXAS = [(0, 7, "antes das 7h"), (7, 9, "7h às 9h"), (9, 17, "9h às 17h"),
          (17, 19, "17h às 19h"), (19, 24, "depois das 19h")]
MINIMO_PARA_COMPARAR = 2  # viagens por versão


def faixa(t):
    h = datetime.fromtimestamp(t).hour
    for ini, fim, nome in FAIXAS:
        if ini <= h < fim:
            return nome
    return FAIXAS[-1][2]


def _min(s):
    return round(s / 60, 1)


def resumo_versao(viagens, todas_do_trajeto, nomes):
    comuns = _comuns(viagens)
    outras = [v for v in todas_do_trajeto if v.versao != viagens[0].versao]
    outras_comuns = set()
    for letra in {v.versao for v in outras}:
        outras_comuns |= _comuns([v for v in outras if v.versao == letra])
    por_faixa = {}
    for v in viagens:
        por_faixa.setdefault(faixa(v.inicio), []).append(v.duracao)
    return {
        "versao": viagens[0].versao,
        "viagens": len(viagens),
        "mediana_min": _min(median(v.duracao for v in viagens)),
        "melhor_min": _min(min(v.duracao for v in viagens)),
        "pior_min": _min(max(v.duracao for v in viagens)),
        "sinaleiro_min": _min(median(v.tempo_sinaleiro for v in viagens)),
        "parado_min": _min(median(v.tempo_parado for v in viagens)),
        "km": round(median(v.distancia for v in viagens) / 1000, 1),
        "sinaleiros": round(median(len(v.sinaleiros_no_caminho) for v in viagens)),
        "so_nesta": [nomes[i] for i in sorted(comuns - outras_comuns)][:4],
        "por_faixa": {f: _min(median(d)) for f, d in por_faixa.items()},
    }


def _comuns(viagens):
    """Sinaleiros por onde passa pelo menos metade das viagens."""
    conta = {}
    for v in viagens:
        for s in set(v.sinaleiros_no_caminho):
            conta[s] = conta.get(s, 0) + 1
    return {s for s, n in conta.items() if n * 2 >= len(viagens)}


def recomendar(versoes):
    validas = [x for x in versoes if x["viagens"] >= MINIMO_PARA_COMPARAR]
    if len(versoes) == 1:
        return None, "Só fiz este trajeto de um jeito até agora."
    if len(validas) < 2:
        return None, (f"Ainda não dá para comparar: preciso de pelo menos "
                      f"{MINIMO_PARA_COMPARAR} viagens em duas versões.")
    validas.sort(key=lambda x: x["mediana_min"])
    a, b = validas[0], validas[1]
    ganho = round(b["mediana_min"] - a["mediana_min"], 1)
    texto = (f"A versão {a['versao']} leva {a['mediana_min']} min (mediana), "
             f"{ganho} min a menos que a {b['versao']}.")
    if a["sinaleiro_min"] < b["sinaleiro_min"]:
        texto += (f" Boa parte é sinaleiro: {a['sinaleiro_min']} min parado contra "
                  f"{b['sinaleiro_min']} min.")
    if ganho < 1:
        texto += " A diferença é pequena: dá para ir pela que for mais agradável."
    return a["versao"], texto


def analisar(viagens, sinaleiros):
    nomes = {s.id: s.nome for s in sinaleiros}

    trajetos = []
    grupos = {}
    for v in viagens:
        grupos.setdefault((v.origem, v.destino), []).append(v)
    for (origem, destino), lista in sorted(grupos.items(), key=lambda kv: -len(kv[1])):
        versoes = []
        for letra in sorted({v.versao for v in lista}):
            versoes.append(resumo_versao([v for v in lista if v.versao == letra], lista, nomes))
        melhor, motivo = recomendar(versoes)
        trajetos.append({"origem": origem, "destino": destino, "viagens": len(lista),
                         "versoes": versoes, "melhor": melhor, "motivo": motivo})

    por_sinaleiro = {}
    for v in viagens:
        for s in set(v.sinaleiros_no_caminho):
            por_sinaleiro.setdefault(s, {"passagens": 0, "esperas": []})["passagens"] += 1
        for p in v.paradas:
            if p.sinaleiro is not None:
                por_sinaleiro.setdefault(p.sinaleiro, {"passagens": 1, "esperas": []})
                por_sinaleiro[p.sinaleiro]["esperas"].append(p.duracao)
    lista_sinaleiros = []
    for s in sinaleiros:
        d = por_sinaleiro.get(s.id)
        if not d:
            continue
        esp = d["esperas"]
        lista_sinaleiros.append({
            "id": s.id, "nome": s.nome, "lat": s.lat, "lon": s.lon,
            "passagens": d["passagens"], "paradas": len(esp),
            "parou_pct": round(100 * len(esp) / d["passagens"]) if d["passagens"] else 0,
            "espera_mediana_s": round(median(esp)) if esp else 0,
            "espera_max_s": round(max(esp)) if esp else 0,
            "total_min": _min(sum(esp)),
        })
    lista_sinaleiros.sort(key=lambda x: -x["total_min"])

    lista_viagens = []
    for v in sorted(viagens, key=lambda x: x.inicio):
        passo = max(1, len(v.pontos) // 400)
        lista_viagens.append({
            "inicio": datetime.fromtimestamp(v.inicio).strftime("%d/%m/%Y %H:%M"),
            "origem": v.origem, "destino": v.destino, "versao": v.versao,
            "duracao_min": _min(v.duracao), "km": round(v.distancia / 1000, 1),
            "parado_min": _min(v.tempo_parado), "sinaleiro_min": _min(v.tempo_sinaleiro),
            "paradas": len(v.paradas),
            "paradas_sinaleiro": sum(1 for p in v.paradas if p.sinaleiro is not None),
            "caminho": [[round(p.lat, 5), round(p.lon, 5)] for p in v.pontos[::passo]],
            "pontos_parada": [[round(p.lat, 5), round(p.lon, 5), round(p.duracao),
                               p.sinaleiro is not None] for p in v.paradas],
        })

    total = sum(v.duracao for v in viagens)
    sinal = sum(v.tempo_sinaleiro for v in viagens)
    resumo = {
        "viagens": len(viagens),
        "km": round(sum(v.distancia for v in viagens) / 1000, 1),
        "horas": round(total / 3600, 1),
        "sinaleiro_min": _min(sinal),
        "sinaleiro_pct": round(100 * sinal / total) if total else 0,
        "parado_min": _min(sum(v.tempo_parado for v in viagens)),
        "de": lista_viagens[0]["inicio"][:10] if lista_viagens else "",
        "ate": lista_viagens[-1]["inicio"][:10] if lista_viagens else "",
    }
    return {"resumo": resumo, "trajetos": trajetos, "sinaleiros": lista_sinaleiros,
            "viagens": lista_viagens}
