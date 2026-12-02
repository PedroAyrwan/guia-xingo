"""
Monta a versão PUBLICADA do site em dist/, com dados e imagens CRIPTOGRAFADOS.
Sem a senha, quem abrir o site (ou olhar o repositório) não vê posts, eventos nem fotos.

A senha NÃO fica salva em lugar nenhum: vem da variável de ambiente SITE_SENHA.

    $env:SITE_SENHA = "sua-senha"; python publicar.py            # só gera dist/
    $env:SITE_SENHA = "sua-senha"; python publicar.py --enviar   # gera e envia ao GitHub Pages

Chat com IA (aba "Pergunte"): defina também
  CHAT_API_URL  endereço público do backend, ex.: https://chat-turismo.seudominio.com.br/api/chat
  CHAT_ACESSO   o mesmo token configurado no app servidor-chat do Coolify
Os dois vão DENTRO dos dados criptografados (só quem sabe a senha do site usa o chat).
A chave da IA não passa por aqui: fica só no servidor (ver servidor-chat/).

Criptografia: AES-256-GCM, chave derivada da senha com PBKDF2-SHA256 (600 mil rodadas).
O navegador faz o mesmo cálculo (WebCrypto) e abre tudo só no aparelho de quem digitou a senha.
"""

import argparse
import base64
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

BASE = Path(__file__).resolve().parent
SITE = BASE / "site"
DIST = BASE / "dist"
ITERACOES = 600_000
# arquivos do site que vão sem criptografia (só código e visual, nenhum dado)
PUBLICOS = ["index.html", "app.js", "style.css", "manifest.json", "icon.svg"]
REPO_PADRAO = "guia-xingo"


def cifrar(aes, dados: bytes) -> bytes:
    iv = os.urandom(12)
    return iv + aes.encrypt(iv, dados, None)


def montar(senha: str, DIST: Path = DIST):
    if DIST.exists():
        # só apaga pasta que seja uma saída anterior deste script (proteção contra --saida errado)
        if any(DIST.iterdir()) and not (DIST / "cripto.json").exists():
            sys.exit(f"{DIST} não está vazia e não parece uma saída do publicar.py — escolha outra pasta.")
        def liberar(func, caminho, _erro):  # Windows: objetos do .git são somente-leitura
            os.chmod(caminho, stat.S_IWRITE)
            func(caminho)
        shutil.rmtree(DIST, onexc=liberar)
    DIST.mkdir(parents=True)
    for nome in PUBLICOS:
        shutil.copy2(SITE / nome, DIST / nome)
    (DIST / ".nojekyll").write_text("")

    salt = os.urandom(16)
    chave = hashlib.pbkdf2_hmac("sha256", senha.encode(), salt, ITERACOES, dklen=32)
    aes = AESGCM(chave)

    dados = json.loads((SITE / "data.json").read_text(encoding="utf-8"))
    n_img = 0

    def trocar(caminho):
        nonlocal n_img
        if not caminho:
            return caminho
        origem = SITE / caminho
        if not origem.exists():
            return None
        destino = DIST / (caminho + ".bin")
        destino.parent.mkdir(parents=True, exist_ok=True)
        if not destino.exists():
            destino.write_bytes(cifrar(aes, origem.read_bytes()))
            n_img += 1
        return "cripto:" + caminho

    for l in dados["locais"]:
        l["foto"] = trocar(l.get("foto"))
    for p in dados["posts"]:
        p["foto"] = trocar(p.get("foto"))
        p["img"] = trocar(p.get("img"))

    # Chat: o site só recebe o endereço do backend (servidor-chat/) e o token de acesso.
    # A chave da IA NUNCA entra aqui — ela fica só no servidor (Coolify).
    url_chat = os.environ.get("CHAT_API_URL", "").strip()
    token_chat = os.environ.get("CHAT_ACESSO", "").strip()
    if url_chat and token_chat:
        dados["chat"] = {"url": url_chat, "token": token_chat}
        print(f"Chat IA: ligado ({url_chat}).")
    else:
        print("Chat IA: sem CHAT_API_URL/CHAT_ACESSO — a aba Pergunte vai avisar que não está configurada.")

    (DIST / "dados.bin").write_bytes(cifrar(aes, json.dumps(dados, ensure_ascii=False).encode()))
    (DIST / "cripto.json").write_text(json.dumps({
        "salt": base64.b64encode(salt).decode(),
        "iter": ITERACOES,
    }))
    print(f"dist/ pronto: {len(dados['posts'])} posts, {len(dados['locais'])} lugares, "
          f"{n_img} imagens criptografadas.")


def enviar(repo: str, DIST: Path = DIST):
    """Publica dist/ na branch gh-pages do repositório (substitui o conteúdo anterior)."""
    dono = subprocess.run(["gh", "api", "user", "--jq", ".login"], capture_output=True, text=True,
                          check=True).stdout.strip()
    url = f"https://github.com/{dono}/{repo}.git"

    def git(*a):
        subprocess.run(["git", "-C", str(DIST), *a], check=True)

    git("init", "-q", "-b", "gh-pages")
    git("add", "-A")
    git("-c", "user.name=guia-xingo", "-c", "user.email=guia-xingo@users.noreply.github.com",
        "commit", "-q", "-m", "Publica site (conteúdo criptografado)")
    git("push", "-q", "--force", url, "gh-pages")
    print(f"Enviado para {url} (branch gh-pages).")
    print(f"Site: https://{dono.lower()}.github.io/{repo}/")


def main():
    ap = argparse.ArgumentParser(description="Gera o site com senha em dist/ e (opcional) publica.")
    ap.add_argument("--enviar", action="store_true", help="publica dist/ no GitHub Pages")
    ap.add_argument("--saida", type=Path, default=DIST, help="pasta de saída (padrão: dist/)")
    ap.add_argument("--repo", default=REPO_PADRAO, help=f"nome do repositório (padrão: {REPO_PADRAO})")
    args = ap.parse_args()

    senha = os.environ.get("SITE_SENHA", "")
    if not senha:
        sys.exit('Falta a senha. No PowerShell:  $env:SITE_SENHA = "sua-senha"; python publicar.py')
    if not (SITE / "data.json").exists():
        sys.exit("Sem site/data.json — rode python gerar_dados.py antes.")

    montar(senha, args.saida)
    if args.enviar:
        enviar(args.repo, args.saida)


if __name__ == "__main__":
    main()
