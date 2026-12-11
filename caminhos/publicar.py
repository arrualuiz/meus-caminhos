"""Manda a página da moto e o relatório para a Vercel, trancados com senha, para eu ver na rua.

Reaproveita do financeiro a tranca (AES-GCM com a chave tirada da senha), a senha da página do celular, a chave da
Vercel e a trava da cota que protege o site do casamento. O trânsito ao vivo roda em vercel/api/chegada.mjs.
"""

import base64
import importlib.util
import json
import secrets
import time
from pathlib import Path

from . import pagina_moto, transito

PAINEL = Path.home() / "dev/projetos/financeiro/painel"
CONFIG = Path.home() / ".config/meus-caminhos/site.json"
FUNCAO = Path(__file__).resolve().parent.parent / "vercel/api/chegada.mjs"
NOME = "minha-moto-la"


def _modulo(nome):
    spec = importlib.util.spec_from_file_location(f"financeiro_{nome}", PAINEL / f"{nome}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _gravar(cfg):
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.touch(mode=0o600)
    CONFIG.write_text(json.dumps(cfg, indent=2))


def publicar(dados, pasta_moto, relatorio):
    fin, cota = _modulo("publicar"), _modulo("cota")
    chave, conta = fin.ler_token(), fin.ler_config()
    if not chave or not conta:
        raise SystemExit("Falta a chave da Vercel ou a senha da página: painel publicar --configurar, no financeiro.")
    time_id = conta["time"]
    espera = cota.proteger(fin._api, chave, time_id)
    if espera:
        raise SystemExit(f"Não publiquei: {espera}")

    cfg = json.loads(CONFIG.read_text()) if CONFIG.exists() else {}
    if "projeto" not in cfg:
        p = fin._api("POST", "/v11/projects", chave, {"name": NOME, "framework": None}, time_id)
        cfg = {"projeto": p["id"], "nome": p["name"], "segredo": secrets.token_urlsafe(24)}
        _gravar(cfg)

    com_transito = transito.CHAVE.exists()
    if com_transito:
        pontos = json.loads((Path(pasta_moto) / "transito.json").read_text())
        valores = {"TOMTOM_KEY": transito.CHAVE.read_text().strip(), "MOTO_SEGREDO": cfg["segredo"],
                   "MOTO_PONTOS": json.dumps({"pontos": pontos, "entrada": dados["cfg"].get("entrada", "8:30")})}
        fin._api("POST", f"/v10/projects/{cfg['projeto']}/env?upsert=true", chave,
                 [{"key": k, "value": v, "type": "sensitive", "target": ["production"]} for k, v in valores.items()],
                 time_id)

    pagina = pagina_moto.montar(dados, cfg["segredo"] if com_transito else None)
    senha = conta["senha"]
    arquivos = {"index.html": fin.trancar(pagina, senha, "Minha moto").encode(),
                "vercel.json": fin.VERCEL_JSON.encode(), "robots.txt": fin.ROBOTS.encode()}
    if Path(relatorio).exists():
        arquivos["relatorio.html"] = fin.trancar(Path(relatorio).read_text(encoding="utf-8"), senha,
                                                 "Meus caminhos").encode()
    if com_transito:
        arquivos["api/chegada.mjs"] = FUNCAO.read_bytes()
    feito = fin._api("POST", "/v13/deployments?skipAutoDetectionConfirmation=1", chave,
                     {"name": cfg["nome"], "project": cfg["projeto"], "target": "production",
                      "projectSettings": {"framework": None},
                      "files": [{"file": n, "data": base64.b64encode(b).decode(), "encoding": "base64"}
                                for n, b in arquivos.items()]}, time_id)
    limite = time.monotonic() + 150
    while True:
        dep = fin._api("GET", f"/v13/deployments/{feito['id']}", chave, time_id=time_id)
        if dep.get("readyState") == "READY" and dep.get("aliasAssigned"):
            break
        if dep.get("readyState") in ("ERROR", "CANCELED") or time.monotonic() > limite:
            raise SystemExit(f"A Vercel não publicou: {dep.get('errorMessage') or dep.get('readyState')}")
        time.sleep(3)
    dominios = fin._api("GET", f"/v9/projects/{cfg['projeto']}/domains", chave, time_id=time_id)["domains"]
    cfg["endereco"] = fin.dominio_publico(dominios)
    _gravar(cfg)
    return cfg["endereco"]
