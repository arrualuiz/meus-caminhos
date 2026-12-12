#!/usr/bin/env python3
"""Meus caminhos de moto.

    python3 meus_caminhos.py analisar             # lê dados/brutos e escreve saida/relatorio.html
    python3 meus_caminhos.py analisar --sem-internet   # usa só os sinaleiros que já estão no cache
    python3 meus_caminhos.py exemplo              # gera trajetos inventados e o relatório de exemplo
    python3 meus_caminhos.py site                # monta saida/site.html (a chuva, a gasolina e os km da moto)
    python3 meus_caminhos.py abrir               # abre as páginas no navegador (o mapa precisa deste jeito)
    python3 meus_caminhos.py chave               # guarda a chave da TomTom (o trânsito ao vivo)
    python3 meus_caminhos.py chegada             # saindo agora, que horas eu chego
    python3 meus_caminhos.py publicar            # manda as páginas, trancadas com senha, para a Vercel
    python3 meus_caminhos.py abastecer 53,54 --km 105700   # anota que completei o tanque (--parcial se não encheu)
    python3 meus_caminhos.py km 105700           # anota o hodômetro
"""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from caminhos import analise, moto, pilotagem, pagina_moto, publicar, relatorio, semaforos, transito, versoes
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
    if not exemplo:
        sinaleiros = semaforos.com_extras(sinaleiros, RAIZ / "dados" / "sinaleiros_extras.json")
    semaforos.ligar(viagens, sinaleiros)

    versoes.nomear_lugares(viagens, arquivo_lugares)
    versoes.separar_versoes(viagens)
    dados = analise.analisar(viagens, sinaleiros)
    if not exemplo:
        if not sem_internet:
            try:
                pilotagem.baixar_prefeitura(Path(pasta_cache) / "fiscalizacao_prefeitura.json")
            except OSError as e:
                print(f"Sem a lista de radares da prefeitura desta vez: {e}")
        vias_osm = _vias(viagens, pasta_cache, sem_internet)
        if vias_osm:
            pil = pilotagem.analisar(
                viagens, pilotagem.Vias(vias_osm).com_prefeitura(
                    pasta_cache / "fiscalizacao_prefeitura.json").com_extras(
                    RAIZ / "dados" / "radares_extras.json", RAIZ / "dados" / "radares_ignorados.json"), sinaleiros)
            for s in dados["sinaleiros"]:
                s["reduzi"] = pil["reduzidas"].get(s["id"], 0)
            dados["pilotagem"] = pil
    arq = relatorio.escrever(dados, saida, exemplo=exemplo)
    for t in dados["trajetos"]:
        print(f"  {t['origem']} → {t['destino']}: {t['viagens']} viagens. {t['motivo']}")
    print(f"Relatório: {arq}")
    return dados


def _vias(viagens, pasta_cache, sem_internet):
    """Os limites de velocidade e os radares do OpenStreetMap (do cache, ou baixados uma vez)."""
    if sem_internet:
        arqs = list(Path(pasta_cache).glob("vias_*.json"))
        return json.loads(arqs[0].read_text()) if arqs else None
    try:
        return pilotagem.baixar([p for v in viagens for p in v.pontos], pasta_cache)
    except RuntimeError as e:
        print(f"Sem os limites de velocidade desta vez: {e}")
        return None


def abrir(pasta, porta=8765):
    """O OpenStreetMap recusa o mapa de página aberta como arquivo (file://), que não diz de onde vem o pedido."""
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
    import webbrowser

    class Pagina(SimpleHTTPRequestHandler):
        def do_GET(self):
            if self.path.split("?")[0] != "/chegada.json":
                return super().do_GET()
            try:
                codigo, corpo = 200, transito.calcular_com_cache(pasta.parent / "dados" / "moto")
            except Exception as e:  # noqa: BLE001
                codigo, corpo = 503, {"erro": str(e) if isinstance(e, RuntimeError) else "não consegui calcular"}
            dados = json.dumps(corpo, ensure_ascii=False).encode()
            self.send_response(codigo)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(dados)))
            self.end_headers()
            self.wfile.write(dados)

    endereco = f"http://localhost:{porta}/site.html"
    try:
        servidor = ThreadingHTTPServer(("127.0.0.1", porta), partial(Pagina, directory=str(pasta)))
    except OSError:  # já está aberto em outro terminal
        servidor = None
    print(f"{endereco} (Ctrl+C para fechar)")
    webbrowser.open(endereco)
    if servidor:
        try:
            servidor.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description="Meus caminhos de moto")
    sub = p.add_subparsers(dest="comando", required=True)
    a = sub.add_parser("analisar", help="analisa as gravações do celular")
    a.add_argument("--brutos", default=RAIZ / "dados" / "brutos")
    a.add_argument("--saida", default=RAIZ / "saida" / "relatorio.html")
    a.add_argument("--sem-internet", action="store_true")
    sub.add_parser("exemplo", help="gera trajetos inventados e o relatório de exemplo")
    sub.add_parser("site", help="monta a página da moto")
    sub.add_parser("abrir", help="abre as páginas no navegador, só neste PC")
    sub.add_parser("chave", help="guarda a chave da TomTom")
    sub.add_parser("chegada", help="saindo agora, que horas eu chego")
    sub.add_parser("publicar", help="manda as páginas para a Vercel, com senha")
    numero = lambda s: float(s.replace(".", "").replace(",", ".") if "," in s else s)
    ab = sub.add_parser("abastecer", help="anota um abastecimento")
    ab.add_argument("valor", type=numero)
    ab.add_argument("--litros", type=numero)
    ab.add_argument("--km", type=numero)
    ab.add_argument("--parcial", action="store_true", help="não completei o tanque")
    km = sub.add_parser("km", help="anota o hodômetro")
    km.add_argument("km", type=numero)
    for s in (ab, km):
        s.add_argument("--data", type=date.fromisoformat, default=date.today(), help="aaaa-mm-dd (hoje, se faltar)")
    args = p.parse_args(argv)

    if args.comando == "abrir":
        return abrir(RAIZ / "saida")

    pasta_moto = RAIZ / "dados" / "moto"
    if args.comando == "chave":
        from getpass import getpass
        chave = getpass("Cola a chave da TomTom e dá Enter (ela não aparece): ").strip()
        if not chave:
            print("Não veio nada, não guardei.")
            return 1
        transito.guardar_chave(chave)
        print("Guardada. Testando:")
    if args.comando in ("chave", "chegada"):
        try:
            c = transito.calcular(pasta_moto)
        except RuntimeError as e:
            print(e)
            return 1
        print(f"{c['trecho'].capitalize()}: {c['minutos']} min (trânsito: +{c['atraso']}), chegando às {c['chegada']}.")
        if "sair_ate" in c:
            print(f"Para chegar às {c['entrada']}: sair {c['sair_ate']}.")
        return 0
    if args.comando == "abastecer":
        moto.anotar(pasta_moto, "abastecimentos.csv", ["data", "valor", "litros", "km", "cheio"],
                    {"data": args.data, "valor": args.valor, "litros": args.litros, "km": args.km,
                     "cheio": int(not args.parcial)})
    elif args.comando == "km":
        moto.anotar(pasta_moto, "km.csv", ["data", "km"], {"data": args.data, "km": args.km})
    if args.comando in ("site", "publicar", "abastecer", "km"):
        dados = moto.calcular(pasta_moto)
        if not dados:
            print("Faltam abastecimentos com o hodômetro em dados/moto/abastecimentos.csv.")
            return 1
        print(f"Página: {pagina_moto.escrever(dados, RAIZ / 'saida' / 'site.html')}")
        if args.comando == "publicar":
            print(f"No ar: {publicar.publicar(dados, pasta_moto, RAIZ / 'saida' / 'relatorio.html')}")
        return 0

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
