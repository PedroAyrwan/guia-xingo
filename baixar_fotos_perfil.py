"""
Baixa a foto de perfil do Instagram de cada @ da planilha para site/perfis/<handle>.jpg.
Pula fotos já baixadas. Uso:  python baixar_fotos_perfil.py [--usuario CONTA]
"""

import argparse
import csv
import random
import time
import urllib.request
from pathlib import Path

import instaloader

BASE = Path(__file__).resolve().parent
CSV_LOCAIS = BASE / "caninde_sao_francisco_se_estabelecimentos.csv"
PASTA = BASE / "site" / "perfis"


def handles():
    vistos = []
    with open(CSV_LOCAIS, encoding="utf-8", newline="") as f:
        for l in csv.DictReader(f, delimiter=";"):
            h = (l.get("instagram") or "").strip().lstrip("@")
            if h and h not in vistos:
                vistos.append(h)
    return vistos


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--usuario")
    args = ap.parse_args()

    L = instaloader.Instaloader(quiet=True)
    if args.usuario:
        L.load_session_from_file(args.usuario)
    PASTA.mkdir(parents=True, exist_ok=True)

    lista = handles()
    for n, h in enumerate(lista, 1):
        destino = PASTA / f"{h}.jpg"
        if destino.exists():
            continue
        try:
            url = instaloader.Profile.from_username(L.context, h).profile_pic_url
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                destino.write_bytes(r.read())
            print(f"[{n}/{len(lista)}] @{h} ok", flush=True)
        except instaloader.exceptions.TooManyRequestsException:
            print("BLOQUEIO do Instagram. Parando; rode de novo mais tarde.", flush=True)
            break
        except Exception as e:
            print(f"[{n}/{len(lista)}] @{h} erro: {type(e).__name__}", flush=True)
        time.sleep(random.uniform(4, 8))


if __name__ == "__main__":
    main()
