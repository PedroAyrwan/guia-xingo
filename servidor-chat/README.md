# servidor-chat — backend da aba "Pergunte"

O navegador nunca fala com o OmniRoute. O site chama este servidor, que guarda a chave
numa variável de ambiente e repassa a pergunta ao OmniRoute pela rede Docker do Coolify.

```
celular ──HTTPS──> servidor-chat (Coolify, domínio público) ──rede Docker──> http://omniroute:20128/v1
          token de acesso                      chave da IA (só aqui)
```

## Subir no Coolify

1. **New Resource → Public Repository**: `https://github.com/PedroAyrwan/guia-xingo`, branch `main`.
2. **Build Pack**: Dockerfile. **Base Directory**: `/servidor-chat`. **Port**: `8080`.
3. **Domínio**: um subdomínio com HTTPS, ex.: `https://chat-turismo.seudominio.com.br`.
4. **Rede**: o app precisa enxergar o host `omniroute`. Coloque no mesmo projeto/ambiente do
   OmniRoute e marque **Connect To Predefined Network**, ou adicione à rede Docker do OmniRoute.
5. **Variáveis de ambiente**:

| Variável | Valor |
|---|---|
| `CHAT_IA_URL` | `http://omniroute:20128/v1` |
| `CHAT_IA_CHAVE` | chave `turismo-caninde` criada no painel do OmniRoute |
| `CHAT_ACESSO` | token aleatório (o mesmo usado no `publicar.py`) |
| `CHAT_ORIGENS` | `https://pedroayrwan.github.io` |
| `CHAT_IA_MODELO` | opcional, padrão `cx/gpt-5.6-luna` |
| `CHAT_LIMITE` | opcional, perguntas por IP a cada 10 min (padrão 20) |

6. **Deploy**. Teste: `https://SEU-SUBDOMINIO/saude` deve responder `{"ok": true}`.

## Gerar o token de acesso (no PC, uma vez)

Gera, salva para o `publicar.py` e copia para a área de transferência (para colar no Coolify):

```powershell
$t = -join ((48..57)+(97..102) | Get-Random -Count 40 | ForEach-Object {[char]$_}); setx CHAT_ACESSO $t; Set-Clipboard $t
```

Depois, para publicar o site com o chat ligado:

```powershell
setx CHAT_API_URL "https://SEU-SUBDOMINIO/api/chat"
```

## Proteções

- Token obrigatório (só quem sabe a senha do site tem o token: ele vai criptografado nos dados).
- CORS só para `CHAT_ORIGENS`; outras origens recebem 403.
- Limite por IP (`CHAT_LIMITE`), tamanho máximo de pedido/contexto/mensagens, `max_tokens` fixo.
- Modelo definido no servidor (o navegador não escolhe).
- Logs sem o conteúdo das perguntas.
