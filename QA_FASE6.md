# QA — Fase 6 (3 camadas)

Checklist executado sobre `index.html` e `admin.html` (servidor Node local),
com o servidor servindo os arquivos do projeto.

## Alinhamento (OSM × Camada 02 × zonas)

| Cenário | Zoom | Resultado |
|---|---|---|
| Folha inteira (fit inicial) | 13 | ✅ OSM + linhas/números + Zona 07 sobrepostos; 20 tiles OSM completos |
| Centro/Zona 07 | 16–17 | ✅ Linhas acompanham as ruas; polígono da Zona 07 sobre o quarteirão (Av. Amir Fileto de Oliveira etc.) |
| Canto NO da folha (300, 300 antigos) | 16 | ✅ Linha azul sobre o Rio Verde; estradas rurais coincidem |
| Canto SE da folha (4200, 2900 antigos) | 16 | ✅ Linhas verdes acompanham as estradas rurais/loteamentos do OSM (nº 3 e 15 nos lugares) |
| Overzoom no index | 19 | ✅ Vetores (Camada 02/zonas) continuam nítidos; tiles OSM são do provedor |
| Admin geo | fit | ✅ 12 tiles OSM, 198 paths da Camada 02, 180 rótulos |
| Admin `?pixel=1` | fit | ✅ Tiles próprios, controles da Camada 02 ocultos |

Erros de console: **0** no index geo, no admin geo e no admin pixel.

## Pesos de download por camada (medidos via HTTP)

| Recurso | Bytes | Cache-Control |
|---|---:|---|
| `/` (index.html) | 14.300 | `no-cache` |
| `/admin.html` | 40.297 | `no-cache` |
| `/validacao.js` | 5.538 | `max-age=86400` |
| `/camada02.geojson` | 556.667 | `max-age=86400`, `application/geo+json` |
| `/ruas-osm.geojson` (sob demanda na busca) | 419.964 | `max-age=86400`, `application/geo+json` |
| Tile de folha (amostra z6 / z2) | ~24 KB / ~22 KB cada | `immutable` 1 ano |
| `/imagem.png` (fallback pixel) | 2.397.100 | `max-age=86400` (só no modo pixel) |

Os tiles do OSM são externos (peso não medido; ~20 tiles por viewport nos testes).
A Camada 02 (0,56 MB) é baixada 1× e cacheada por 1 dia; `ruas-osm.geojson`
(0,42 MB) só é buscado na primeira digitação da busca.

## Atribuição e licenças

- ✅ Atribuição “© OpenStreetMap” visível no controle de atribuição do
  Leaflet (index e admin, modo geográfico) — exigência ODbL atendida.

## Decisão: modo pixel mantido explicitamente

O fallback `?pixel=1` (± `MODO_PIXEL`) foi **mantido de forma explícita** em
vez de removido: ele é a saída de contingência (arquivo local sem servidor,
falha de rede) e permite comparar o alinhamento antigo × novo. Removê-lo
seria uma decisão separada, a pedido.

## Limpeza de intermediários

- Removido para a Lixeira: `geojosn-simplificado.geojson` (72,8 MB,
  derivado com perda; o `geojosn-otimizado.geojson` de 90 MB fica como base
  de consultas no servidor, e o `geojosn.geojson` original do QGIS foi mantido).
- Página temporária de prévia da Fase 2 já havia sido removida.

## Limitações conhecidas (herdadas das fases anteriores)

- Resíduo geográfico de ~5–30 m (Fase 1): adequado a quadra/zona, não a
  precisão topográfica.
- Cobertura OSM do gabarito da Zona 07: 3/6 nomes semânticos (Fase 5);
  ruas ausentes seguem pela lista curada.
- Abrindo por `file://`, o `fetch` da Camada 02/ruas-OSM falha e essas
  camadas são omitidas silenciosamente (zonas locais e modo pixel seguem).

## Testes automatizados

```bash
node validacao.test.js   # 11 testes — passando
```
