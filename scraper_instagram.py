"""
Scraper de posts do Instagram dos locais de Canindé de São Francisco-SE.

Lê a planilha de locais (CSV com ';'), visita cada perfil com o Instaloader
e salva os posts novos em dados/posts.jsonl (um JSON por linha).

Uso rápido:
    python scraper_instagram.py --listar                 # só mostra os perfis que seriam coletados
    python scraper_instagram.py --usuario CONTA --teste  # coleta 5 perfis de confiança alta
    python scraper_instagram.py --usuario CONTA          # coleta todos (alta + média)

Antes, faça login UMA vez no terminal (você digita a senha, o script nunca vê):
    python -m instaloader --login CONTA
"""

import argparse
import csv
import json
import random
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
CSV_PADRAO = BASE / "caninde_sao_francisco_se_estabelecimentos.csv"
PASTA_DADOS = BASE / "dados"
ARQ_POSTS = PASTA_DADOS / "posts.jsonl"
ARQ_ESTADO = PASTA_DADOS / "estado.json"        # últimos posts vistos por perfil
ARQ_RELATORIO = PASTA_DADOS / "relatorio_ultima_coleta.csv"
PASTA_IMAGENS = PASTA_DADOS / "imagens"
ARQ_STORIES = PASTA_DADOS / "stories.jsonl"
PASTA_STORIES = PASTA_DADOS / "stories"

PERFIS_TESTE = [
    "karrancas_restaurante",
    "xingoparquehotel",
    "passeiosmftur",
    "prefeituracaninde",
    "bodeassado_se",
]


# ---------------------------------------------------------------- planilha

def ler_perfis(caminho_csv: Path, confiancas: set[str]) -> list[dict]:
    """Devolve um item por @ único: {handle, nome, categoria, confianca}."""
    perfis: dict[str, dict] = {}
    with open(caminho_csv, encoding="utf-8", newline="") as f:
        for linha in csv.DictReader(f, delimiter=";"):
            handle = (linha.get("instagram") or "").strip().lstrip("@").strip("/")
            conf = (linha.get("ig_confianca") or "").strip()
            if not handle or conf not in confiancas:
                continue
            if handle not in perfis:  # mesmo @ pode aparecer em várias linhas (ex.: MFTur)
                perfis[handle] = {
                    "handle": handle,
                    "nome": linha.get("nome", "").strip(),
                    "categoria": linha.get("categoria", "").strip(),
                    "confianca": conf,
                }
    return list(perfis.values())


# ---------------------------------------------------------------- estado

def carregar_estado() -> dict:
    if ARQ_ESTADO.exists():
        return json.loads(ARQ_ESTADO.read_text(encoding="utf-8"))
    return {}


def salvar_estado(estado: dict) -> None:
    ARQ_ESTADO.write_text(json.dumps(estado, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------------- coleta

def post_para_dict(post, perfil: dict) -> dict:
    return {
        "perfil": perfil["handle"],
        "local_nome": perfil["nome"],
        "categoria": perfil["categoria"],
        "shortcode": post.shortcode,
        "url": f"https://www.instagram.com/p/{post.shortcode}/",
        "data_post": post.date_utc.replace(tzinfo=timezone.utc).isoformat(),
        "legenda": post.caption or "",
        "hashtags": list(post.caption_hashtags),
        "mencoes": list(post.caption_mentions),
        "tipo": post.typename,             # GraphImage, GraphVideo, GraphSidecar (carrossel)
        "is_video": post.is_video,
        "imagem_url": post.url,           # link temporário (expira); use --baixar-imagens p/ guardar
        "curtidas": post.likes,
        "local_marcado": post.location.name if post.location else None,
        "coletado_em": datetime.now(timezone.utc).isoformat(),
    }


def coletar_perfil(L, instaloader, perfil: dict, estado: dict, dias: int,
                   max_posts: int, baixar_imagens: bool) -> tuple[list[dict], str]:
    """Retorna (posts novos, status)."""
    handle = perfil["handle"]
    vistos = set(estado.get(handle, {}).get("shortcodes", []))
    limite_data = datetime.now(timezone.utc) - timedelta(days=dias)

    try:
        profile = instaloader.Profile.from_username(L.context, handle)
    except instaloader.exceptions.ProfileNotExistsException:
        return [], "perfil_nao_existe"
    except instaloader.exceptions.LoginRequiredException:
        return [], "precisa_login"

    if profile.is_private and not profile.followed_by_viewer:
        return [], "perfil_privado"

    novos = []
    antigos_seguidos = 0
    for i, post in enumerate(profile.get_posts()):
        if i >= max_posts:
            break
        data = post.date_utc.replace(tzinfo=timezone.utc)
        if data < limite_data:
            # Posts fixados (até 3) aparecem primeiro e podem ser antigos; deslogado,
            # o Instagram não informa is_pinned. Só para após 4 antigos seguidos.
            antigos_seguidos += 1
            if antigos_seguidos >= 4:
                break
            continue
        antigos_seguidos = 0
        if post.shortcode in vistos:
            continue
        item = post_para_dict(post, perfil)
        if baixar_imagens:
            destino = PASTA_IMAGENS / handle / post.shortcode
            destino.parent.mkdir(parents=True, exist_ok=True)
            L.download_pic(str(destino), post.url, post.date_utc)
            item["imagem_arquivo"] = str(destino.relative_to(BASE)) + ".jpg"
        novos.append(item)
        time.sleep(random.uniform(1.5, 4))  # pausa entre posts

    estado[handle] = {
        **estado.get(handle, {}),
        "shortcodes": sorted(vistos | {p["shortcode"] for p in novos})[-200:],
        "ultima_coleta": datetime.now(timezone.utc).isoformat(),
        "seguidores": profile.followers,
        "userid": profile.userid,
    }
    return novos, "ok"


def coletar_stories(L, instaloader, perfis: list[dict], estado: dict) -> int:
    """Baixa os stories ativos (últimas 24h) dos perfis. Exige login.
    Salva a imagem de cada story (o texto do story fica na imagem) e uma linha em stories.jsonl."""
    ids = {}
    for p in perfis:
        h = p["handle"]
        uid = estado.get(h, {}).get("userid")
        if not uid:
            try:
                uid = instaloader.Profile.from_username(L.context, h).userid
                estado.setdefault(h, {})["userid"] = uid
                time.sleep(random.uniform(3, 6))
            except Exception as e:
                print(f"  stories: @{h} ignorado ({type(e).__name__})")
                continue
        ids[uid] = p
    salvar_estado(estado)
    if not ids:
        return 0

    total = 0
    for story in L.get_stories(userids=list(ids)):
        perfil = ids.get(story.owner_id) or {"handle": story.owner_username, "nome": "", "categoria": ""}
        h = perfil["handle"]
        vistos = set(estado.get(h, {}).get("stories_vistos", []))
        novos = []
        for item in story.get_items():
            mid = str(item.mediaid)
            if mid in vistos:
                continue
            destino = PASTA_STORIES / h / mid
            destino.parent.mkdir(parents=True, exist_ok=True)
            L.download_pic(str(destino), item.url, item.date_utc)  # imagem (ou capa, se vídeo)
            novos.append({
                "perfil": h,
                "local_nome": perfil["nome"],
                "categoria": perfil["categoria"],
                "mediaid": mid,
                "url": f"https://www.instagram.com/stories/{h}/{mid}/",
                "data_story": item.date_utc.replace(tzinfo=timezone.utc).isoformat(),
                "expira_em": item.expiring_utc.replace(tzinfo=timezone.utc).isoformat(),
                "is_video": item.is_video,
                "legenda": item.caption or "",
                "imagem_arquivo": str(destino.relative_to(BASE)) + ".jpg",
                "coletado_em": datetime.now(timezone.utc).isoformat(),
            })
            time.sleep(random.uniform(1, 2.5))
        if novos:
            with open(ARQ_STORIES, "a", encoding="utf-8") as f:
                for s in novos:
                    f.write(json.dumps(s, ensure_ascii=False) + "\n")
            estado.setdefault(h, {})["stories_vistos"] = sorted(vistos | {s["mediaid"] for s in novos})[-300:]
            salvar_estado(estado)
        print(f"  stories @{h}: {len(novos)} novos")
        total += len(novos)
    return total


# ---------------------------------------------------------------- main

def main() -> int:
    ap = argparse.ArgumentParser(description="Coleta posts do Instagram dos locais da planilha.")
    ap.add_argument("--csv", type=Path, default=CSV_PADRAO, help="planilha de locais")
    ap.add_argument("--usuario", help="conta do Instagram já logada com 'python -m instaloader --login'")
    ap.add_argument("--confianca", default="alta,media", help="quais confianças coletar (padrão: alta,media)")
    ap.add_argument("--teste", action="store_true", help="coleta só 5 perfis de teste")
    ap.add_argument("--dias", type=int, default=30, help="só posts dos últimos N dias (padrão 30)")
    ap.add_argument("--max-posts", type=int, default=12, help="máximo de posts lidos por perfil (padrão 12)")
    ap.add_argument("--pausa-min", type=float, default=20, help="pausa mínima entre perfis, em segundos")
    ap.add_argument("--pausa-max", type=float, default=60, help="pausa máxima entre perfis, em segundos")
    ap.add_argument("--baixar-imagens", action="store_true", help="salva as imagens dos posts em dados/imagens")
    ap.add_argument("--listar", action="store_true", help="só lista os perfis, sem acessar o Instagram")
    ap.add_argument("--stories", action="store_true", help="também coleta stories (exige --usuario)")
    ap.add_argument("--so-stories", action="store_true", help="coleta só stories, sem posts (exige --usuario)")
    ap.add_argument("--perfis", help="lista de @ separados por vírgula (ignora a planilha), ex.: mayconlocutor")
    args = ap.parse_args()

    confiancas = {c.strip() for c in args.confianca.split(",") if c.strip()}
    perfis = ler_perfis(args.csv, confiancas)
    if args.perfis:
        pedidos = [h.strip().lstrip("@") for h in args.perfis.split(",") if h.strip()]
        por_handle = {p["handle"]: p for p in perfis}
        perfis = [por_handle.get(h, {"handle": h, "nome": h, "categoria": "", "confianca": "manual"}) for h in pedidos]
    if args.teste:
        perfis = [p for p in perfis if p["handle"] in PERFIS_TESTE]
    if (args.stories or args.so_stories) and not args.usuario and not args.listar:
        print("Stories só aparecem para conta logada. Use --usuario CONTA "
              "(login antes com: python -m instaloader --login CONTA).")
        return 1

    print(f"{len(perfis)} perfis selecionados ({', '.join(sorted(confiancas))}).")
    if args.listar:
        for p in perfis:
            print(f"  @{p['handle']:<35} {p['confianca']:<6} {p['categoria']:<20} {p['nome']}")
        return 0

    try:
        import instaloader
    except ImportError:
        print("Instaloader não instalado. Rode:  python -m pip install instaloader")
        return 1

    L = instaloader.Instaloader(
        download_videos=False, download_video_thumbnails=False, download_comments=False,
        save_metadata=False, compress_json=False, quiet=True,
    )
    if args.usuario:
        try:
            L.load_session_from_file(args.usuario)
            print(f"Sessão de @{args.usuario} carregada.")
        except FileNotFoundError:
            print(f"Sessão não encontrada. Faça login antes:  python -m instaloader --login {args.usuario}")
            return 1
    else:
        print("Aviso: sem --usuario (deslogado). O Instagram bloqueia rápido nesse modo.")

    PASTA_DADOS.mkdir(exist_ok=True)
    estado = carregar_estado()
    relatorio = []
    total = 0

    if args.so_stories:
        try:
            n_st = coletar_stories(L, instaloader, perfis, estado)
        except instaloader.exceptions.TooManyRequestsException:
            print("BLOQUEIO (muitas requisições). Tente de novo mais tarde.")
            return 1
        print(f"\nFim. {n_st} stories novos em {ARQ_STORIES.relative_to(BASE)}.")
        return 0

    for n, perfil in enumerate(perfis, 1):
        print(f"[{n}/{len(perfis)}] @{perfil['handle']} ... ", end="", flush=True)
        try:
            novos, status = coletar_perfil(L, instaloader, perfil, estado,
                                           args.dias, args.max_posts, args.baixar_imagens)
        except instaloader.exceptions.TooManyRequestsException:
            print("BLOQUEIO (muitas requisições). Parando; tente de novo daqui a algumas horas.")
            relatorio.append({**perfil, "status": "bloqueado", "novos": 0})
            break
        except instaloader.exceptions.ConnectionException as e:
            novos, status = [], f"erro_conexao: {e}"[:120]
        except Exception as e:  # um perfil com problema não derruba a coleta
            novos, status = [], f"erro: {type(e).__name__}: {e}"[:120]

        if novos:
            with open(ARQ_POSTS, "a", encoding="utf-8") as f:
                for item in novos:
                    f.write(json.dumps(item, ensure_ascii=False) + "\n")
        salvar_estado(estado)  # salva a cada perfil: se cair no meio, não perde o progresso
        total += len(novos)
        relatorio.append({**perfil, "status": status, "novos": len(novos)})
        print(f"{status}, {len(novos)} posts novos")

        if n < len(perfis):
            time.sleep(random.uniform(args.pausa_min, args.pausa_max))

    with open(ARQ_RELATORIO, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["handle", "nome", "categoria", "confianca", "status", "novos"],
                           delimiter=";")
        w.writeheader()
        w.writerows(relatorio)

    print(f"\nFim. {total} posts novos em {ARQ_POSTS.relative_to(BASE)}; "
          f"relatório em {ARQ_RELATORIO.relative_to(BASE)}.")

    if args.stories:
        print("\nColetando stories...")
        try:
            n_st = coletar_stories(L, instaloader, perfis, estado)
            print(f"{n_st} stories novos em {ARQ_STORIES.relative_to(BASE)}.")
        except instaloader.exceptions.TooManyRequestsException:
            print("BLOQUEIO nos stories. Tente de novo mais tarde.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
