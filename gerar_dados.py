"""
Gera site/data.json a partir da planilha de locais + dados/posts.jsonl.
Também baixa a imagem de cada post para site/img/ (o link do Instagram expira
e não abre em outros sites).

Uso:  python gerar_dados.py
"""

import csv
import hashlib
import json
import re
import time
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
CSV_LOCAIS = BASE / "caninde_sao_francisco_se_estabelecimentos.csv"
ARQ_POSTS = BASE / "dados" / "posts.jsonl"
ARQ_EVENTOS_IA = BASE / "dados" / "eventos_ia.json"  # saída do extrair_eventos.py
SITE = BASE / "site"
PASTA_IMG = SITE / "img"

# categoria da planilha -> grupo mostrado no site
GRUPOS = {
    "turismo": "passeios",
    "passeios": "passeios",
    "restaurante": "comer",
    "bares_lanches_doces": "comer",
    "hospedagem": "hospedagem",
    "institucional": "cidade",
    "noticias": "cidade",
    "eventos": "cidade",
}

# Heurística usada só para posts que a IA ainda não analisou.
RE_EVENTO = re.compile(
    r"(\bdia \d{1,2}\b|\b\d{1,2}/\d{1,2}\b|\bs[aá]bado\b|\bdomingo\b|\bsexta\b|"
    r"programa[cç][aã]o|\bshows?\b|\bfesta\b|\bevento\b|ingresso|\b\d{1,2}h\b|"
    r"arrai[aá]|vaquejada|campeonato|apresenta[cç][aã]o|louvor|natal)",
    re.IGNORECASE,
)


def num(v):
    try:
        return float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return None


def slug(texto):
    import unicodedata
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def ler_locais():
    locais = []
    ids = set()
    with open(CSV_LOCAIS, encoding="utf-8", newline="") as f:
        for l in csv.DictReader(f, delimiter=";"):
            handle = (l.get("instagram") or "").strip().lstrip("@")
            conf = (l.get("ig_confianca") or "").strip()
            id_ = slug(l["nome"])
            while id_ in ids:
                id_ += "-2"
            ids.add(id_)
            foto = SITE / "perfis" / f"{handle}.jpg"
            locais.append({
                "id": id_,
                "foto": f"perfis/{handle}.jpg" if handle and foto.exists() else None,
                "nome": l["nome"].strip(),
                "categoria": l["categoria"].strip(),
                "grupo": GRUPOS.get(l["categoria"].strip(), "cidade"),
                "tipo": (l.get("tipo") or "").strip(),
                "nota": num(l.get("nota")),
                "avaliacoes": int(num(l.get("avaliacoes")) or 0),
                "preco": (l.get("faixa_preco") or "").strip(),
                "lat": num(l.get("lat")),
                "lng": num(l.get("lng")),
                "obs": (l.get("obs") or "").strip(),
                "instagram": handle if handle.startswith(("_", ".")) or handle[:1].isalnum() else "",
                "ig_confianca": conf,
            })
    return locais


def baixar_imagem(url, destino):
    if destino.exists():
        return True
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            destino.write_bytes(r.read())
        time.sleep(0.3)
        return True
    except Exception as e:
        print(f"  imagem não baixada ({destino.name}): {e}")
        return False


def ler_posts(locais):
    if not ARQ_POSTS.exists():
        return []
    # mesmo @ em várias linhas (ex.: MFTur): usa a linha de maior confiança
    rank = {"alta": 0, "media": 1, "baixa": 2}
    por_handle = {}
    for l in sorted(locais, key=lambda x: rank.get(x["ig_confianca"], 3)):
        if l["instagram"]:
            por_handle.setdefault(l["instagram"], l)
    PASTA_IMG.mkdir(parents=True, exist_ok=True)

    ia = json.loads(ARQ_EVENTOS_IA.read_text(encoding="utf-8")) if ARQ_EVENTOS_IA.exists() else {}
    posts, vistos_sc, vistos_texto = [], set(), set()
    linhas = [json.loads(x) for x in ARQ_POSTS.read_text(encoding="utf-8").splitlines() if x.strip()]
    linhas.sort(key=lambda p: p["data_post"], reverse=True)
    for p in linhas:
        # post em parceria aparece em 2 perfis com mesma legenda: mostra só 1
        chave_texto = hashlib.md5(p["legenda"].strip()[:200].encode()).hexdigest() if p["legenda"].strip() else None
        if p["shortcode"] in vistos_sc or (chave_texto and chave_texto in vistos_texto):
            continue
        vistos_sc.add(p["shortcode"])
        if chave_texto:
            vistos_texto.add(chave_texto)

        local = por_handle.get(p["perfil"], {})
        img = None
        if p.get("imagem_url"):
            destino = PASTA_IMG / f"{p['shortcode']}.jpg"
            if baixar_imagem(p["imagem_url"], destino):
                img = f"img/{destino.name}"
        posts.append({
            "shortcode": p["shortcode"],
            "url": p["url"],
            "perfil": p["perfil"],
            "local_id": local.get("id"),
            "foto": local.get("foto"),
            "local": local.get("nome") or p.get("local_nome") or p["perfil"],
            "grupo": local.get("grupo") or GRUPOS.get(p.get("categoria", ""), "cidade"),
            "data": p["data_post"],
            "legenda": p["legenda"],
            "video": p.get("is_video", False),
            "img": img,
            "possivel_evento": (ia[p["shortcode"]]["eh_evento"] if p["shortcode"] in ia
                                else bool(RE_EVENTO.search(p["legenda"] or ""))),
            "evento": ia[p["shortcode"]] if ia.get(p["shortcode"], {}).get("eh_evento") else None,
        })
    return posts


def proximos_eventos(posts):
    """Eventos da IA com data de hoje em diante, do mais próximo ao mais distante."""
    hoje = time.strftime("%Y-%m-%d")
    lista = []
    for p in posts:
        e = p.get("evento")
        if not e or not e.get("data_inicio"):
            continue
        if (e.get("data_fim") or e["data_inicio"]) >= hoje:
            lista.append(p["shortcode"])
    por_sc = {p["shortcode"]: p for p in posts}
    return sorted(lista, key=lambda sc: (por_sc[sc]["evento"]["data_inicio"], por_sc[sc]["evento"].get("hora") or ""))


def main():
    locais = ler_locais()
    posts = ler_posts(locais)
    agenda = proximos_eventos(posts)
    SITE.mkdir(exist_ok=True)
    dados = {
        "gerado_em": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "locais": locais,
        "posts": posts,
        "agenda": agenda,  # shortcodes dos próximos eventos (IA), em ordem de data
    }
    (SITE / "data.json").write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    eventos = sum(p["possivel_evento"] for p in posts)
    print(f"{len(locais)} locais, {len(posts)} posts ({eventos} possíveis eventos, "
          f"{len(agenda)} na agenda) -> site/data.json")


if __name__ == "__main__":
    main()
