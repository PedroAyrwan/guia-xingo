# Scraper Instagram — Canindé de São Francisco/SE

## 1. Instalar (uma vez)

```powershell
python -m pip install instaloader
```

## 2. Conta do Instagram

Use uma **conta descartável**, não a pessoal (pode ser bloqueada).
Faça login uma vez — você digita a senha no terminal, o script nunca vê a senha:

```powershell
python -m instaloader --login NOME_DA_CONTA
```

A sessão fica salva no PC; o script reaproveita.

## 3. Rodar

Ver quais perfis serão coletados (não acessa o Instagram):
```powershell
python scraper_instagram.py --listar
```

Teste com 5 perfis:
```powershell
python scraper_instagram.py --usuario NOME_DA_CONTA --teste
```

Coleta completa (confiança alta + média):
```powershell
python scraper_instagram.py --usuario NOME_DA_CONTA
```

Opções úteis:
| Opção | Padrão | O que faz |
|---|---|---|
| `--dias 30` | 30 | só posts dos últimos N dias |
| `--max-posts 12` | 12 | máximo de posts lidos por perfil |
| `--pausa-min 20 --pausa-max 60` | 20–60 s | pausa aleatória entre perfis (anti-bloqueio) |
| `--baixar-imagens` | não | salva as fotos/flyers em `dados/imagens/` (necessário p/ IA ler flyer depois) |
| `--confianca alta` | alta,media | filtrar por confiança da planilha |

## 4. Saída

| Arquivo | Conteúdo |
|---|---|
| `dados/posts.jsonl` | um post por linha: perfil, legenda, data, hashtags, link, imagem |
| `dados/estado.json` | posts já vistos por perfil — rodar de novo só pega os novos |
| `dados/relatorio_ultima_coleta.csv` | status de cada perfil (ok, privado, não existe, bloqueado) |

## 5. Cuidados

- Coleta completa (~50 perfis) leva ~40–60 min por causa das pausas. Normal.
- Se aparecer **BLOQUEIO**, o script para sozinho. Espere algumas horas.
- Rode no máximo 2–4 vezes por dia.
- Perfis com status `perfil_nao_existe` → @ errado na planilha, corrigir.

## Stories (exige login)

Stories só aparecem para conta logada e somem em 24h — rode pelo menos 1x por dia.
Use a **conta descartável** (pode ser bloqueada). Login uma vez, você mesmo digita a senha:

```
python -m instaloader --login CONTA_DESCARTAVEL
```

Só stories de um perfil:

```
python scraper_instagram.py --usuario CONTA_DESCARTAVEL --perfis mayconlocutor --so-stories
```

Posts + stories de toda a planilha:

```
python scraper_instagram.py --usuario CONTA_DESCARTAVEL --stories
```

Saída: `dados/stories.jsonl` (uma linha por story) e as imagens em `dados/stories/<perfil>/`.
O texto do story costuma estar dentro da imagem — a próxima etapa (IA) lê a imagem.

## IA de eventos (OpenRouter)

Lê legenda + imagem de cada post e tira: é evento?, título, data, hora, local, preço.
Cada post só é enviado 1 vez (cache em `dados/eventos_ia.json`). Modelo padrão: `anthropic/claude-haiku-5.5`.

Chave (uma vez; depois feche e abra o terminal):

```
setx OPENROUTER_API_KEY "sk-or-..."
```

Ordem para atualizar o site:

```
python scraper_instagram.py          # coleta posts
python gerar_dados.py                # baixa imagens dos posts
python extrair_eventos.py            # IA analisa posts novos
python gerar_dados.py                # monta a agenda no site
```

Teste com poucos: `python extrair_eventos.py --limite 3`. Trocar modelo: `--modelo google/gemini-3.5-flash-lite`.

### OmniRoute (local)
Se a chave em `OPENROUTER_API_KEY` não começar com `sk-or-`, o script usa o OmniRoute em
`http://localhost:20128` com o modelo `gpt-5.6-luna` (lê imagem). O OmniRoute precisa estar no ar
(túnel ssh na porta 20128). Não use `auto/vision`: ele caiu no DuckDuckGo e falhou com imagem.

## Publicar o site (GitHub Pages, com senha)

Site: https://pedroayrwan.github.io/guia-xingo/ — abre só com senha. A senha não fica salva
em arquivo nenhum; você passa na hora:

```
$env:SITE_SENHA = "SUA-SENHA"; python publicar.py --enviar; Remove-Item Env:SITE_SENHA
```

Isso criptografa `site/data.json` e as imagens (AES-256-GCM) em `dist/` e envia para a branch
`gh-pages`. O repositório público (branch `main`) só tem código — dados, CSVs e imagens ficam no seu PC.
Cada aparelho digita a senha 1 vez; depois o navegador lembra. Trocar a senha = publicar de novo com outra.

### Chat com IA (aba "Pergunte")
Precisa de uma chave do OpenRouter (`sk-or-...`). Crie em https://openrouter.ai/keys com **limite de gasto**
(ex.: US$ 2). Salve uma vez no PowerShell (feche e abra o terminal depois):

```
setx CHAT_IA_CHAVE "sk-or-v1-..."
```

O `publicar.py` coloca a chave dentro dos dados criptografados: só quem sabe a senha do site usa o chat.
Modelo padrão `anthropic/claude-haiku-5.5` (troque com `CHAT_IA_MODELO`).
