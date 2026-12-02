"""
Lê os posts coletados (dados/posts.jsonl) e usa IA (via OpenRouter) para descobrir
quais são EVENTOS e extrair data, hora, local e preço — lendo a legenda E a imagem
(em flyer a data quase sempre está só na arte).

Resultado em dados/eventos_ia.json (cache por post: cada post só é enviado 1 vez).
Depois rode:  python gerar_dados.py

Configurar a chave (uma vez, no PowerShell; depois feche e abra o terminal):
    setx OPENROUTER_API_KEY "sk-or-..."

Uso:
    python extrair_eventos.py                 # processa posts ainda não analisados
    python extrair_eventos.py --limite 5      # só 5 (bom para testar)
    python extrair_eventos.py --refazer       # analisa tudo de novo
    python extrair_eventos.py --modelo google/gemini-3.5-flash-lite
"""

import argparse
import base64
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
ARQ_POSTS = BASE / "dados" / "posts.jsonl"
ARQ_SAIDA = BASE / "dados" / "eventos_ia.json"
PASTA_IMG = BASE / "site" / "img"
# Dois provedores compatíveis com a API da OpenAI:
#  - OpenRouter (chave começa com "sk-or-")
#  - OmniRoute local (qualquer outra chave), em http://localhost:20128
URL_OPENROUTER = "https://openrouter.ai/api/v1/chat/completions"
URL_OMNIROUTE = "http://localhost:20128/v1/chat/completions"
MODELO_OPENROUTER = "anthropic/claude-haiku-5.5"
MODELO_OMNIROUTE = "gpt-5.6-luna"  # lê imagem; auto/vision caía no DuckDuckGo e falhava

DIAS_SEMANA = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]

INSTRUCOES = """Você analisa posts do Instagram de estabelecimentos e órgãos públicos de \
Canindé de São Francisco (Sergipe, região dos cânions do Xingó) para um guia turístico.

Decida se o post anuncia um EVENTO com data: show, festa, apresentação, feira, \
campeonato, missa/celebração especial, programação cultural, inauguração, promoção \
com data marcada, passeio especial em data marcada etc.
NÃO é evento: foto de prato, propaganda genérica, aviso sem data, notícia de algo que \
já aconteceu, agradecimento, cobertura de evento passado.

Use a legenda E a imagem (flyers costumam ter data, hora e local só na arte).
Datas relativas ("sábado", "amanhã", "dia 14") são relativas à data em que o post foi \
publicado; nunca invente ano diferente do mais provável.

Responda SOMENTE com um JSON, sem texto antes ou depois, neste formato:
{"eh_evento": true|false,
 "titulo": "nome curto do evento (máx. 60 caracteres)" | null,
 "data_inicio": "AAAA-MM-DD" | null,
 "data_fim": "AAAA-MM-DD" | null,
 "hora": "HH:MM" | null,
 "local": "onde acontece" | null,
 "preco": "ex.: Gratuito, R$ 20, couvert R$ 10" | null,
 "resumo": "1 frase para turista entender o que é" | null,
 "confianca": "alta" | "media" | "baixa"}
Se não for evento, devolva eh_evento=false e o resto null."""


def ler_posts():
    if not ARQ_POSTS.exists():
        sys.exit("Sem dados/posts.jsonl — rode o scraper antes.")
    posts = {}
    for linha in ARQ_POSTS.read_text(encoding="utf-8").splitlines():
        if linha.strip():
            p = json.loads(linha)
            posts[p["shortcode"]] = p
    return sorted(posts.values(), key=lambda p: p["data_post"], reverse=True)


def montar_mensagem(p):
    from datetime import datetime
    dt = datetime.fromisoformat(p["data_post"].replace("Z", "+00:00"))
    texto = (f"Perfil: @{p['perfil']} ({p.get('local_nome') or ''}, categoria {p.get('categoria') or '?'})\n"
             f"Publicado em: {dt:%Y-%m-%d} ({DIAS_SEMANA[dt.weekday()]})\n"
             f"Legenda:\n{(p.get('legenda') or '(sem legenda)')[:3000]}")
    conteudo = [{"type": "text", "text": texto}]
    img = PASTA_IMG / f"{p['shortcode']}.jpg"
    if img.exists():
        b64 = base64.b64encode(img.read_bytes()).decode()
        conteudo.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
    return conteudo


def chamar_ia(chave, modelo, conteudo, url):
    corpo = json.dumps({
        "model": modelo,
        "temperature": 0,
        "max_tokens": 400,
        "messages": [
            {"role": "system", "content": INSTRUCOES},
            {"role": "user", "content": conteudo},
        ],
    }).encode()
    req = urllib.request.Request(url, data=corpo, headers={
        "Authorization": f"Bearer {chave}",
        "Content-Type": "application/json",
        "X-Title": "Guia Xingo",
    })
    for tentativa in range(4):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                resp = json.loads(r.read())
            break
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="ignore")[:300]
            if e.code in (401, 402, 403):
                sys.exit(f"Provedor de IA recusou ({e.code}): {msg}\n"
                         "Confira a chave (OPENROUTER_API_KEY) e se há crédito na conta.")
            if e.code == 429 or e.code >= 500:
                time.sleep(5 * (tentativa + 1))
                continue
            raise RuntimeError(f"HTTP {e.code}: {msg}")
    else:
        raise RuntimeError("IA não respondeu depois de 4 tentativas")

    texto = resp["choices"][0]["message"]["content"] or ""
    m = re.search(r"\{.*\}", texto, re.S)
    if not m:
        raise RuntimeError(f"resposta sem JSON: {texto[:200]}")
    dados = json.loads(m.group(0))
    custo = (resp.get("usage") or {}).get("cost")
    return dados, custo


def validar(d):
    """Normaliza a resposta: datas inválidas viram null; não-evento fica só com a flag."""
    if not d.get("eh_evento"):
        return {"eh_evento": False}
    for campo in ("data_inicio", "data_fim"):
        v = d.get(campo)
        if not (isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v)):
            d[campo] = None
    if not (isinstance(d.get("hora"), str) and re.fullmatch(r"\d{1,2}:\d{2}", d["hora"])):
        d["hora"] = None
    campos = ("titulo", "data_inicio", "data_fim", "hora", "local", "preco", "resumo", "confianca")
    return {"eh_evento": True, **{c: d.get(c) for c in campos}}


def main():
    ap = argparse.ArgumentParser(description="Extrai eventos dos posts com IA (OpenRouter).")
    ap.add_argument("--modelo", default=os.environ.get("IA_MODELO"), help="padrão: depende do provedor")
    ap.add_argument("--url", default=os.environ.get("IA_URL"), help="endpoint chat/completions (padrão: pela chave)")
    ap.add_argument("--limite", type=int, default=0, help="máximo de posts nesta rodada (0 = todos)")
    ap.add_argument("--refazer", action="store_true", help="reanalisa posts já analisados")
    args = ap.parse_args()

    chave = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not chave:
        sys.exit('Falta a chave. No PowerShell rode:  setx OPENROUTER_API_KEY "sk-or-..."\n'
                 "depois feche e abra o terminal e rode este script de novo.")

    omni = not chave.startswith("sk-or-")
    url = args.url or (URL_OMNIROUTE if omni else URL_OPENROUTER)
    args.modelo = args.modelo or (MODELO_OMNIROUTE if omni else MODELO_OPENROUTER)
    print(f"Provedor: {'OmniRoute' if omni else 'OpenRouter'} ({url})")

    cache = json.loads(ARQ_SAIDA.read_text(encoding="utf-8")) if ARQ_SAIDA.exists() else {}
    pendentes = [p for p in ler_posts() if args.refazer or p["shortcode"] not in cache]
    if args.limite:
        pendentes = pendentes[:args.limite]
    print(f"{len(pendentes)} posts para analisar com {args.modelo}")

    custo_total, eventos = 0.0, 0
    for n, p in enumerate(pendentes, 1):
        print(f"[{n}/{len(pendentes)}] @{p['perfil']} {p['shortcode']} ... ", end="", flush=True)
        try:
            bruto, custo = chamar_ia(chave, args.modelo, montar_mensagem(p), url)
        except Exception as e:
            print(f"erro: {e}")
            continue
        r = validar(bruto)
        r["modelo"] = args.modelo
        cache[p["shortcode"]] = r
        ARQ_SAIDA.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
        custo_total += custo or 0
        if r["eh_evento"]:
            eventos += 1
            print(f"EVENTO: {r.get('titulo')} | {r.get('data_inicio')} {r.get('hora') or ''}")
        else:
            print("não é evento")

    print(f"\nFim. {eventos} eventos achados. Custo aprox.: US$ {custo_total:.4f}. "
          f"Agora rode: python gerar_dados.py")


if __name__ == "__main__":
    main()
