#!/usr/bin/env python3
"""Meus caminhos de moto.

    python3 meus_caminhos.py analisar             # lê dados/brutos e escreve saida/relatorio.html
    python3 meus_caminhos.py analisar --sem-internet   # usa só os sinaleiros que já estão no cache
    python3 meus_caminhos.py exemplo              # gera trajetos inventados e o relatório de exemplo
"""

import argparse
import json
import sys
from pathlib import Path

from caminhos import analise, relatorio, semaforos, versoes
from caminhos.ler import ler_pasta
from caminhos.viagens import separar_viagens

RAIZ = Path(__file__).resolve().parent


def rodar(pasta_brutos, arquivo_lugares, saida, sinaleiros_json=None, pasta_cache=None,
          sem_internet=False, exemplo=False):
    pontos = ler_pasta(pasta_brutos)
    if not pontos:
        print(f"Nenhum ponto em {pasta_brutos}. Copie para lá os .csv ou .gpx do celular.")
        return None
    viagens = separar_viagens(pontos)
    print(f"{len(pontos)} pontos, {len(viagens)} viagens.")
    if not viagens:
        return None

    if sinaleiros_json:
        dados_osm = json.loads(Path(sinaleiros_json).read_text())
    elif sem_internet:
        dados_osm = {"elements": []}
        for arq in Path(pasta_cache).glob("semaforos_*.json"):
            dados_osm["elements"] += json.loads(arq.read_text()).get("elements", [])
        if not dados_osm["elements"]:
            print("Sem sinaleiros no cache: as paradas vão aparecer todas como fora de sinaleiro.")
    else:
        todos = [p for v in viagens for p in v.pontos]
        dados_osm = semaforos.baixar(todos, pasta_cache)
    sinaleiros = semaforos.agrupar(dados_osm)
    semaforos.ligar(viagens, sinaleiros)

    versoes.nomear_lugares(viagens, arquivo_lugares)
    versoes.separar_versoes(viagens)
    dados = analise.analisar(viagens, sinaleiros)
    arq = relatorio.escrever(dados, saida, exemplo=exemplo)
    for t in dados["trajetos"]:
        print(f"  {t['origem']} → {t['destino']}: {t['viagens']} viagens. {t['motivo']}")
    print(f"Relatório: {arq}")
    return dados


def main(argv=None):
    p = argparse.ArgumentParser(description="Meus caminhos de moto")
    sub = p.add_subparsers(dest="comando", required=True)
    a = sub.add_parser("analisar", help="analisa as gravações do celular")
    a.add_argument("--brutos", default=RAIZ / "dados" / "brutos")
    a.add_argument("--saida", default=RAIZ / "saida" / "relatorio.html")
    a.add_argument("--sem-internet", action="store_true")
    sub.add_parser("exemplo", help="gera trajetos inventados e o relatório de exemplo")
    args = p.parse_args(argv)

    if args.comando == "exemplo":
        from caminhos import exemplo
        pasta = RAIZ / "saida" / "exemplo"
        n = exemplo.gerar(pasta)
        print(f"{n} viagens de exemplo geradas em {pasta}")
        rodar(pasta / "brutos", pasta / "lugares.json", pasta / "relatorio.html",
              sinaleiros_json=pasta / "semaforos.json", exemplo=True)
    else:
        rodar(args.brutos, RAIZ / "dados" / "lugares.json", args.saida,
              pasta_cache=RAIZ / "dados" / "cache", sem_internet=args.sem_internet)


if __name__ == "__main__":
    sys.exit(main())
