# Sistema de Zonas — PGV (mapa interativo) · Versão 1.0

Mapa da planta genérica de valores com polígonos de zonas desenhados sobre a imagem, gerenciados pela página de administração.

> **Versão 1.0** (congelada em 09/12/2026) — sistema funcional completo:
> visualizador em 3 camadas (OSM + linhas/números do PDF + zonas), admin
> com desenho/edição de polígonos, API REST, tiles em alta resolução a partir
> do PDF e busca de ruas. Cópia integral desta versão em
> `../mapa_generica_v1.0/`. **Toda alteração a partir daqui é Versão 2.0**
> (ver “Versionamento” em Observações).

## Como rodar

```bash
node server.js
```

Por padrão o servidor escuta em **todas as interfaces** (`HOST=0.0.0.0`), ficando acessível também **pela rede local** (celular, outro PC) além do próprio computador. Ao iniciar, o terminal mostra os endereços:

```
Sistema de Zonas v1.0.0 — usuario: SEFIN
  Local:  http://localhost:3000/
  Rede:   http://192.168.88.191:3000/  (Wi-Fi)
  Admin:  /admin.html   Mapa: /index.html
```

Para restringir ao próprio computador, use `--local`:

```bash
node server.js --local     # equivale a HOST=127.0.0.1
# ou: npm run start:local
```

Ao abrir a raiz (`http://localhost:3000/`), aparece a **tela de login** (`tela_login.html`). A pessoa pode:

- clicar em **“Visualizar Mapa”** para ir direto ao mapa (`/index.html`), sem login;
- preencher o formulário com usuário/senha (`SEFIN`/`admin`) para acessar o admin. Em caso de sucesso, é redirecionada para `/admin.html`; sem login, `/admin.html` redireciona de volta para a tela de login.

A porta padrão é 3000 (`PORT`). Autenticação básica (usuário/senha) é exigida para as escritas da API (`POST/PUT/DELETE /api/zonas*`): use `AUTH_USER`/`AUTH_PASS` (padrão `SEFIN`/`admin`). A validação do formulário da tela de login é feita em `POST /api/auth`.

Variáveis de ambiente reconhecidas:

| Variável | Default | Descrição |
|---|---|---|
| `PORT` | `3000` | Porta do servidor |
| `HOST` | `0.0.0.0` | Interface de escuta (use `127.0.0.1` ou `--local` para restringir ao próprio PC) |
| `AUTH_USER` / `AUTH_PASS` | `SEFIN` / `admin` | Credenciais Basic para as escritas da API e do formulário da tela de login |
| `DATA_FILE` | `data/zonas.json` | Caminho do arquivo de dados (permite apontar para outro arquivo em testes) |
| `BACKUP_LIMIT` | `5` | Número de backups mantidos em `data/backups/` |

### Acesso pela rede local (LAN)

O servidor já inicia aberto para a rede. Para outro dispositivo acessar, além do endereço mostrado no terminal:

1. **Firewall do Windows:** libere a porta 3000 (PowerShell **como administrador**).
   - Rede *Privada* (recomendado para rede confiável):
     ```powershell
     New-NetFirewallRule -DisplayName "Zonas de Valor (3000)" -Direction Inbound -Protocol TCP -LocalPort 3000 -Action Allow -Profile Private
     ```
   - Rede *Pública* (caso a rede esteja classificada assim, como Wi‑Fi corporativa):
     ```powershell
     New-NetFirewallRule -DisplayName "Zonas de Valor (3000)" -Direction Inbound -Protocol TCP -LocalPort 3000 -Action Allow -Profile Public
     ```
     ⚠️ Isso expõe a porta a todos os dispositivos daquela rede.
2. **Perfil de rede:** confira em *Configurações → Rede e Internet → Wi‑Fi → propriedades* ou com `Get-NetConnectionProfile`. Redes classificadas como *Públicas* bloqueiam mais conexões de entrada.
3. **Teste no próprio PC:**
   ```powershell
   Test-NetConnection -ComputerName 192.168.88.191 -Port 3000
   ```

### Ubuntu Server (Linux)

O servidor Node já escuta em `0.0.0.0`, então **não é preciso mudar nada no código**. A porta 3000 só precisa ser liberada se o firewall do Ubuntu estiver ativo:

```bash
# Verifica se o ufw está ativo
sudo ufw status

# Se estiver ativo, libera a porta 3000 para a rede local
sudo ufw allow 3000/tcp

# (mais restrito) somente para a sub-rede local
sudo ufw allow from 192.168.88.0/24 to any port 3000 proto tcp
```

O `ufw` vem **desativado por padrão** no Ubuntu Server — se `Status: inactive`, o acesso já funciona sem liberar nada. Em VPS/cloud, além do `ufw`, verifique também o **firewall/security group do provedor**.

Teste no próprio servidor e depois de outra máquina:

```bash
curl -I http://localhost:3000/
curl -I http://IP-DO-SERVIDOR:3000/
```

Para manter o sistema rodando após fechar a sessão SSH, use `systemd`, `pm2` ou `nohup` — e troque a senha padrão (`AUTH_PASS`) antes de expor na rede.

**Segurança:** o acesso é HTTP simples (sem HTTPS) e a senha vai apenas em Base64. Use somente em rede local confiável e **não exponha diretamente na internet** (para acesso externo, use VPN ou proxy com HTTPS). Troque a senha padrão ao usar em rede:

```powershell
# Windows (PowerShell)
$env:AUTH_PASS='UmaSenhaForte'; node server.js

# Ubuntu / Linux
AUTH_PASS='UmaSenhaForte' node server.js
```

O login do admin é **global no servidor** (o flag fica ativo para todos os dispositivos após o primeiro login); gravar/editar continua exigindo a senha. O IP pode mudar via DHCP — para fixar, configure reserva de IP no roteador. Redes com *AP/client isolation* ou políticas de grupo (GPO) podem impedir o acesso mesmo com o firewall liberado.

Sem o servidor (abrindo os `.html` direto do disco), tudo funciona em modo local, guardando os dados no `localStorage` do navegador.

## Arquivos

| Arquivo | Descrição |
|---|---|
| `index.html` | Mapa público (sem legenda e sem rótulos). Desenha as zonas salvas e tem controle de opacidade por camada (base do mapa, marcações, zonas e números/círculos), com painel recolhível; as preferências ficam no `localStorage`. |
| `admin.html` | Administração: CRUD de zonas, desenho/edição de polígonos, legenda e rótulos (só aqui), exportar/importar JSON. |
| `tela_login.html` | Tela de login (acesso ao admin). O botão “Visualizar Mapa” leva ao mapa sem login. |
| `server.js` | Servidor Node (sem dependências): serve os arquivos e a API REST. |
| `validacao.js` | Validação geométrica pura, compartilhada entre admin e servidor. |
| `validacao.test.js` | Testes da validação (`node validacao.test.js`). |
| `server.test.js` | Testes da API REST (`node server.test.js`). |
| `imagem.png` | Fundo antigo do mapa (4493×3179 px) — fallback quando os tiles não carregam. |
| `imagem.pdf` | Página vetorial do mapa (fonte dos tiles; não é carregada pelo sistema). |
| `gerar_tiles.py` | Gera a pirâmide de tiles a partir de `imagem.pdf` (PyMuPDF + Pillow). |
| `tiles/` | Tiles 256×256 (`tiles/{z}/{x}/{y}.png`, z 0–6) + `info.json`; ver abaixo. |
| `data/zonas.json` | Banco de dados (criado pelo servidor). |
| `PLANO_CAMADAS.md` | Plano do sistema de 3 camadas (OSM + PDF + zonas) por fases. |
| `transformacao.json` | Matriz pixel↔EPSG:3857 da Fase 1 (com validação da Zona 07). |
| `validar_transformacao.py` | Deriva e valida a transformação (ORB PNG↔TIF + checagem GCPs). |
| `QA_FASE6.md` | Checklist de QA final (alinhamento, pesos, cache, limpeza). |
| `extrair_camada02.py` | Extrai linhas/números do PDF para a Camada 02 (`camada02.geojson`). |
| `camada02.geojson` / `camada02-amostra.geojson` | Camada 02 (lon/lat, ~0,56 MB) e recorte da Zona 07 p/ validação. |
| `extrair_ruas_osm.py` / `ruas-osm.geojson` | Ruas nomeadas do OSM (0,42 MB) com trecho cruzado por zona. |

## Tiles do mapa

O fundo do mapa é uma pirâmide de tiles gerada do PDF vetorial a 300 DPI
(página de 3370×2384 pt com rotação 270° → 14042×9934 px), servida em
`/tiles/{z}/{x}/{y}.png` — 256×256 px, z = 0 (minificado) até 6 (300 DPI),
2897 tiles (~15 MB no total; o navegador baixa só os do viewport). A linha
`y` conta a partir da **base** (y=0 na faixa inferior), acompanhando a grade
do Leaflet no `CRS.Simple`; ancorar no topo deslocaria a planta em
`altura % 256` px, variando por nível de zoom.

```bash
pip install PyMuPDF Pillow   # uma vez
python gerar_tiles.py        # (re)gera tiles/ a partir de imagem.pdf
```

No Leaflet, o espaço de coordenadas é o pixel em 300 DPI, com CRS simples de
escala 1/64 (zoom do mapa = nível do tile; zooms 7–8 ampliam o z6). As
coordenadas salvas das zonas continuam em pixels do PNG antigo (4493×3179) e
são convertidas por escala por eixo na exibição/desenho (`px`/`paraPx`), então
polígonos existentes permanecem alinhados. Cache: tiles com
`Cache-Control: immutable` por 1 ano; HTML com `no-cache`.

**Fallback:** se mais de 10 tiles falharem, o mapa volta automaticamente para
`imagem.png`; para forçar, ponha `USAR_TILES = false` no `index.html`/`admin.html`.

## Sistema de 3 camadas (em andamento)

Objetivo: **1)** fundo OpenStreetMap, **2)** meio = linhas e números
circulados extraídos do PDF (camada-ponte, transparente, só referência para
marcar), **3)** frente = zonas desenhadas no admin. Plano completo por
fases em [`PLANO_CAMADAS.md`](PLANO_CAMADAS.md).

**Refino adotado (pós-Fase 6):** teste comparativo (`testar_refino.py`)
mostrou que a afim dos 4 GCPs do QGIS alinha melhor ao OSM (mediana de
5,86 m contra 6,93 m da matriz ORB, diferença de ≤4,4 m na folha); ela é a
matriz em uso no front — detalhes em `refino_transformacao.json`.

**Fase 1 — transformação ✅ concluída** (`validar_transformacao.py` →
`transformacao.json`): afinidade pixels do `imagem.png` (4493×3179) ↔
EPSG:3857 derivada por registro ORB com o TIF georreferenciado do QGIS
(1485 inliers, resíduo médio de 2,35 px do TIF) e cruzada com os 4 GCPs de
`imagem.pdf.points` (concordância de 2,8–9,8 px antigos). Validação com a
Zona 07: centroide em lon/lat **(−45,269995; −21,687784)** — Três Corações/MG,
dentro da extensão do TIF. As fases seguintes (extração da Camada 02,
migração do visualizador/admin para CRS geográfico e ruas via OSM) estão
detalhadas no plano; o visualizador atual em pixels continua valendo até lá,
com os tiles como fallback.

**Fase 2 — Camada 02 ✅ concluída** (`extrair_camada02.py` →
`camada02.geojson`): linhas coloridas de rua/quadra (paths de traço do PDF,
sem as letras) agrupadas por cor original + 180 números circulados, em
lon/lat pela transformação da Fase 1 (0,56 MB no total). Validada sobre o
OpenStreetMap numa prévia temporária (zooms 15 e 17, região da Zona 07):
as linhas acompanham as ruas reais dentro do resíduo da Fase 1. A integração
desta camada ao visualizador é a Fase 3 do plano.

**Fase 3 — visualizador em 3 camadas ✅ concluída** (`index.html`): o mapa
público agora abre em CRS geográfico com **OSM** (fundo, atribuição ODbL),
**Camada 02** do PDF (linhas coloridas + números circulados, não-interativa)
e as **zonas convertidas** pela matriz da Fase 1 (os dados continuam salvos
em pixels). Busca de ruas e popups seguem iguais. Para voltar ao modo
anterior em pixels, acesse `index.html?pixel=1` (ou ajuste `MODO_PIXEL`).

**Fase 4 — admin migrado ✅ concluída** (`admin.html`): o preview usa as
mesmas 3 camadas, com **toggle e opacidade da Camada 02** no painel;
desenho/edição convertem cliques lon/lat para os pixels salvos pela inversa
da Fase 1 (round-trip medido com erro 0 px), e o snap funciona no modo
geográfico. `admin.html?pixel=1` mantém o modo antigo para edição.

**Fase 6 — QA/fechamento ✅ concluída:** checklist executado em
[`QA_FASE6.md`](QA_FASE6.md) (alinhamento OSM × Camada 02 × zonas nos zooms
13–17 e nos cantos da folha, atribuição ODbL, pesos/cache por camada medidos:
Camada 02 0,56 MB, ruas OSM 0,42 MB sob demanda, tiles próprios imutáveis).
O modo pixel foi **mantido explicitamente** como fallback (`?pixel=1`) e o
derivado `geojosn-simplificado.geojson` (72,8 MB) foi removido.

## Fonte da verdade, dados e backups

- `transformacao.json` / `refino_transformacao.json` são artefatos críticos de alinhamento (matriz pixel↔EPSG:3857 usada pelo front).
- `geojosn.geojson` e `imagem_modificado.tif` são insumos de geração/reprocessamento (não são usados em runtime).
- Arquivos regeneráveis: `imagem.pdf` (→ `imagem.png`, `geojosn.geojson`, `imagem_modificado.tif`, `transformacao.json`), `transformacao.json`/`refino_transformacao.json` (→ `validar_transformacao.py`, `testar_refino.py`), `camada02.geojson`/`camada02-amostra.geojson` (→ `extrair_camada02.py`), `ruas-osm.geojson` (→ `extrair_ruas_osm.py`).

O banco `data/zonas.json` é versionado (política atual). Antes de cada salvamento, o servidor grava uma cópia timestampada em `data/backups/` (`zonas-YYYYMMDD-HHMMSS.json`) e mantém as `BACKUP_LIMIT` (padrão 5) mais recentes. Se o arquivo de dados estiver inválido, o servidor registra o erro no log, preserva uma cópia em `data/` (`zonas.invalid-<timestamp>.json`) e carrega como lista vazia. Escritas na API são serializadas por uma fila em memória (evita *last-write-wins*).

## API REST

| Método | Rota | Descrição |
|---|---|---|
| GET | `/api/zonas` | Lista todas as zonas |
| GET | `/api/zonas/:id` | Uma zona |
| GET | `/api/health` | Status, contagem de zonas e versão |
| POST | `/api/auth` | Valida usuário/senha da tela de login (SEFIN/admin) e libera o acesso ao admin |
| POST | `/api/zonas` | Cria zona (valida geometria) — exige autenticação |
| PUT | `/api/zonas/:id` | Atualiza zona — exige autenticação |
| DELETE | `/api/zonas/:id` | Exclui zona — exige autenticação |
| POST | `/api/zonas/importar` | Substitui tudo por `{zonas:[...]}` validado (backup) — exige autenticação |

As rotas de escrita exigem autenticação básica (header `Authorization: Basic ...`). `/admin.html` é acessível apenas após o login via `POST /api/auth`; sem login, a requisição redireciona para a tela de login (`/`). GET e arquivos estáticos públicos (`index.html`, `tela_login.html`, `Logo-Horizontal.png`, `imagem.png`, `validacao.js`, GeoJSONs públicos, `transformacao.json`, `refino_transformacao.json` e `tiles/`) não exigem autenticação; demais arquivos são bloqueados (whitelist).

## Formato de uma zona

```json
{
  "id": "gerado-pelo-servidor",
  "rotulo": "Zona 20",
  "valor": "R$ 2.500,00",
  "cor": "#dc2626",
  "legenda": true,
  "rotuloMapa": true,
  "ruas": ["Rua José Vinagre", "Avenida Rei Pelé"],
  "geometria": [
    { "externo": [[x, yTop], ["..."]], "buracos": [[[x, yTop], ["..."]]] }
  ]
}
```

Coordenadas em **pixels da imagem** (origem no canto superior esquerdo), uma lista de áreas por zona (áreas separadas e furos são suportados). A área é calculada em **px²** (shoelace) — não há escala real do terreno. Cada zona também carrega `atualizadoEm` (carimbo de atualização).

## Desenho e edição (admin)

- **Desenhar:** cliques marcam vértices; `Enter` conclui a área; `Esc` cancela o anel; `Backspace` desfaz o último vértice. “Adicionar furo à última área” desenha um furo.
- **Editar:** arrastar vértices ou o interior da área; o ponto médio de uma aresta insere um vértice; Alt+clique (ou botão direito) apaga um vértice; `Ctrl+Z` / `Ctrl+Y` desfaz/refaz.
- **Snap:** grudando vértices no vértice de outra zona (tolerância de 12 px de tela, ligável no formulário).
- **Validação:** anéis com menos de 3 pontos, duplicados, auto-interseção, área zero, furo fora da área ou cruzando a borda e áreas que se cruzam são recusados — no admin ao concluir/salvar e no servidor na API.
- **Formulário:** o rótulo é sempre **“Zona NNN”** (o formulário limita a 3 dígitos e aplica o prefixo automaticamente); o **valor** aceita apenas números e é formatado em reais (`R$ 1.234,56`). As cores rápidas são os botões Azul/Vermelho/Verde/Cinza, com uma opção para cor personalizada.
- **Backup:** os ícones de exportar/importar JSON baixam `zonas-export.json`; a importação valida o arquivo e substitui as zonas atuais.

## Testes

```bash
npm test   # validacao.test.js + server.test.js
```

O `server.test.js` exercita a API REST (health, autenticação, criação, importação em lote, IDs duplicados, geometria inválida, métodos não permitidos e whitelist de arquivos estáticos) usando um arquivo de dados temporário.

## Observações

- **Versionamento:** a **Versão 1.0** é a baseline congelada em 09/12/2026
  (snapshot em `../mapa_generica_v1.0/`). Qualquer alteração de código, dados
  ou layout feita a partir dela pertence à **Versão 2.0** — não deve ser
  misturada à 1.0; para alterações grandes, trabalhe sobre uma cópia nova
  (ou uma branch, se o projeto for inicializado em Git) e promova a 2.0
  somente após validação.

- Backend único em **Node.js** (`server.js`, porta 3000) — não há parte PHP no projeto.
- **Ruas por zona:** lista curada no admin (campo “Ruas da zona”, uma por linha). Os nomes das ruas no PDF são contornos vetoriais, não texto — por isso não são extraídos automaticamente (OCR sobre os tiles lê fragmentos com erros). No mapa público, clicar numa zona mostra rótulo, valor e suas ruas, e a **busca de ruas** (caixa no canto superior esquerdo, sem acentos/caixa) localiza a rua em duas fontes: pela lista curada destaca a **zona**; pelo **OSM** (`ruas-osm.geojson`, 978 nomes com geometria real cruzada com as zonas) agrupa os trechos de mesmo nome (mostrando a quantidade) e destaca **todos eles** de uma vez. Cobertura do OSM é parcial no gabarito da Zona 07 (3/6 nomes com divergências de grafia/tipo) — a lista curada segue autoritativa para as ruas ausentes no OSM.

- Exportação GeoJSON está prevista para o futuro (hoje: JSON próprio, acima).
- Os dados ficam num único arquivo (`data/zonas.json`) ou no `localStorage` (modo sem servidor) — para uso multiusuário, o próximo passo é trocar a persistência do `server.js` por um banco de dados.
