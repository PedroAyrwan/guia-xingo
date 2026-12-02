# Guia Xingó — Canindé de São Francisco (SE)

Guia turístico mobile que junta o que estabelecimentos e órgãos públicos de Canindé de
São Francisco postam no Instagram: passeios, comida, hospedagem e eventos.

- `scraper_instagram.py` — coleta posts públicos (Instaloader)
- `baixar_fotos_perfil.py` — fotos de perfil
- `extrair_eventos.py` — IA lê legenda + imagem e extrai eventos (data, hora, local, preço)
- `gerar_dados.py` — monta `site/data.json`
- `publicar.py` — gera o site com dados **criptografados** (senha) e publica no GitHub Pages
- `site/` — PWA estático (HTML/CSS/JS, Leaflet)

Este repositório não contém dados: a planilha, os posts e as imagens ficam só na máquina local.
O site publicado (branch `gh-pages`) só abre com senha. Detalhes em `COMO_USAR_SCRAPER.md`.
