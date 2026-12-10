# Plano de implementação — Sistema de 3 camadas

## Objetivo

Empilhar três camadas no Leaflet:

```
┌────────────────────────────────────────────┐
│ 3. Zonas (frente)                          │ polígonos do admin, clicáveis
├────────────────────────────────────────────┤
│ 2. Linhas e números do PDF (ponte)         │ traçados coloridos + números
│    fundo transparente, só referência       │ circulados, sem nomes de rua
├────────────────────────────────────────────┤
│ 1. OpenStreetMap (fundo)                   │ mapa real, tiles OSM
└────────────────────────────────────────────┘
```

Princípios: não recriar o projeto; manter o fallback em pixels (tiles atuais)
até a migração ser validada; não mover coordenadas de zonas já salvas sem
necessidade (a Fase 3 converte na exibição, não no banco).

---

## Fase 1 — Transformação pixel ↔ geográfico ✅ CONCLUÍDA

**Objetivo:** uma única transformação confiável entre o espaço atual
(pixels do `imagem.png` 4493×3179) e o mundo real (EPSG:3857/lon-lat),
validada com a Zona 07.

**Método** (`validar_transformacao.py` → `transformacao.json`):

1. Registro de imagem **ORB + RANSAC** entre `imagem.png` e o TIF
   georreferenciado pelo QGIS (`imagem_modificado.tif`, 7023×5011,
   EPSG:3857, 1,93038 m/px) → afinidade PNG→TIF.
2. Extensão do TIF em EPSG:3857 a partir dos limites do `geojosn.geojson`
   (poligonização do próprio TIF).
3. Composição PNG→EPSG:3857 e inversa analítica.
4. Checagem independente contra os 4 GCPs de `imagem.pdf.points`.

**Resultados medidos**

| Item | Valor |
|---|---|
| Inliers do registro | 1485 (de 2500 matches) |
| Resíduo médio do registro | 2,35 px (TIF) ≈ 4,5 m; p95 = 4,51 px ≈ 8,7 m |
| Distância inversa vs. hipótese dos GCPs | 2,8 / 3,4 / 6,7 / 9,8 px (antigos) |
| Escala | ≈ 3,01–3,03 m (3857) por pixel antigo |
| Folha (cantos lon/lat) | NO (−45,338; −21,653) · NE (−45,216; −21,653) · SE (−45,217; −21,734) · SO (−45,338; −21,734) |
| Zona 07 (centroide, 18 vértices) | lon/lat **(−45,269995; −21,687784)** — consistente com Três Corações/MG |

Matriz completa (direta e inversa) em `transformacao.json`:
`X3857 = a·x + b·yTop + c`, `Y3857 = d·x + e·yTop + f` (termos de rotação
pequenos, ~0,3%).

**Critério de aceite:** ✅ dois métodos independentes (registro de imagem e
GCPs do QGIS) concordam dentro de ~10 px antigos; Zona 07 cai em posição
geográfica plausível e dentro da extensão do TIF.

**Limitação conhecida:** resíduos de ~5–30 m (conforme o ponto) refletem o
ajuste afim sobre uma planta cadastral — suficiente para quadra/zona, não é
precisão topográfica. Um ajuste não-rígido (TPS) é melhoria futura, se
necessária.

---

## Fase 2 — Camada 02: linhas e números do PDF (protótipo) ✅ CONCLUÍDA

**Objetivo:** gerar o overlay “ponte” (só linhas coloridas e números
circulados) em coordenadas geográficas, validado numa área de amostra
(centro/Zona 07) antes de gerar o todo.

Tarefas:

1. Extrair do `imagem.pdf` com PyMuPDF apenas os **caminhos de traço**
   (strokes) que representam ruas/quadras, agrupados pela cor original
   (20 cores de traço ↔ cores da legenda), excluindo contornos preenchidos
   (letras dos nomes de rua).
2. Extrair os **números circulados** dos spans de texto numérico (centro de
   cada caixa), fora da área da tabela.
3. Converter tudo pela transformação da Fase 1, simplificar
   (tolerância ~1–2 m) e exportar GeoJSON leve de `LineString` + pontos de
   rótulo, com a cor original como propriedade.
4. Validar a amostra sobre o OSM (prévia no QGIS ou página temporária):
   linhas devem acompanhar as ruas reais dentro do resíduo da Fase 1.

**Plano B** (se a filtragem de paths for confusa demais): tiles PNG
transparentes gerados do TIF georreferenciado (manter só pixels não-brancos),
na grade EPSG:3857 padrão — perde a separação “sem nomes de rua”, mas é
simples e visualmente idêntico.

**Critério de aceite:** amostra sobreposta ao OSM dentro de ~10–15 m na
maioria dos trechos; arquivo final com poucos MB; linhas agrupadas por cor
de zona.

**Resultado (implementado em `extrair_camada02.py`):**

- Sondagem do PDF: 53.031 paths — 52.851 de traço (`s`, espessura 0,24) e 180
  `fs` brancos (os círculos); letras de ruas são fragmentos pretos < 12 pt.
  Filtro adotado: traços **coloridos** (≠ preto/branco) com bbox ≥ 6 pt, fora
  da tabela → **6.537 linhas** em 18 cores (grupos `MultiLineString` por cor).
- Círculos `fs` casados ao span numérico mais próximo (distância máx. 0,42 pt):
  **180 círculos + 180 rótulos numéricos** com posição centrada.
- Conversão por ponto: coordenadas cruas → matriz de rotação da página →
  pixels antigos → matriz da Fase 1 (`transformacao.json`) → lon/lat;
  simplificação de 1,5 m (EPSG:3857) por linha.
- Saídas: `camada02.geojson` (**0,56 MB**, 378 feições: 18 cores + 180
  círculos + 180 números) e `camada02-amostra.geojson` (0,27 MB, recorte
  central/Zona 07: 169 feições, 77 números visíveis).
- Validação sobre o OSM (página temporária, já removida): nos zooms 15 e 17
  as linhas acompanham as ruas reais (ex.: o quarteirão da Zona 07 —
  Avenida Amir Fileto de Oliveira, Avenida D/F, Rua João Roberto Alves —
  e os bairros Jardim Eldorado/Monte Alegre/Centro), dentro do resíduo da
  Fase 1 — critério atendido; o Plano B (tiles transparentes do TIF) não foi
  necessário.

---

## Fase 3 — Visualizador em 3 camadas (index) ✅ CONCLUÍDA

**Objetivo:** migrar o `index.html` para o CRS padrão do Leaflet (EPSG:3857/
lat-lng) com as 3 camadas, mantendo o modo pixels como fallback substituível.

Tarefas:

1. Mapa em CRS padrão; **Camada 1:** `L.tileLayer` do OpenStreetMap
   (atribuição ODbL obrigatória no rodapé).
2. **Camada 02:** GeoJSON da Fase 2 em painel intermediário, estilos por cor
   original, `interactive: false` (cliques atravessam para as zonas).
3. **Camada 03:** zonas convertidas na exibição pela matriz da Fase 1
   (dados continuam salvos em pixels — zero migração de dados nesta fase).
4. Manter busca de ruas, popups, tiles PNG atuais acessíveis por uma chave
   única (ex.: `MODO_PIXEL`) para retorno imediato em caso de problema.
5. Validar alinhamento nas bordas/centro em zoom total e máximo
   (referência: Zona 07 e seus cantos de folha da Fase 1).

**Critério de aceite:** as 3 camadas alinhadas em todos os zooms; busca e
popups da Fase anterior funcionando igual; fallback pixel testado.

**Resultado (implementado no `index.html`):**

- Modo padrão geográfico (CRS padrão do Leaflet): **Camada 1** tiles
  OpenStreetMap (atribuição ODbL), **Camada 2** `camada02.geojson` em painel
  próprio (z-index 350), `interactive: false`, estilos por cor e números em
  marcadores circulares; **Camada 3** zonas convertidas na exibição pela
  matriz da Fase 1 (`oldParaLonLat`, dados continuam em pixels no servidor).
- Busca de ruas e popups (rótulo/valor/ruas) revalidados no modo geográfico:
  busca `amir` → Zona 07, popup com as 6 ruas, zoom 16 no polígono.
- **Fallback:** `?pixel=1` (ou `MODO_PIXEL = true`) volta ao modo anterior de
  tiles/PNG em pixels — testado (12 tiles próprios, sem OSM/Camada 02).
- Alinhamento conferido em zoom total (13), zoom 16/17 na Zona 07: linhas da
  Camada 02 acompanham as ruas do OSM e o polígono cai sobre o quarteirão
  correspondente, dentro do resíduo da Fase 1.

---

## Fase 4 — Admin no novo CRS ✅ CONCLUÍDA

**Objetivo:** desenhar/editar/polígonos já funcionando sobre o mapa de
3 camadas, sem mudar o formato salvo.

Tarefas:

1. Preview com as mesmas 3 camadas (02 com opacidade ajustável e
   desligável — é a referência para marcar).
2. Conversões atualizadas: clique/arraste → lat/lon → **inversa da Fase 1**
   → pixels salvos; snap recalculado em metros→pixels de tela.
3. Revalidar o fluxo completo de desenho/edição (Fases 1–3 do plano de
   desenho já implementadas) e a validação geométrica (`validacao.js`
   não muda — opera nas coordenadas salvas).

**Critério de aceite:** zona desenhada no admin aparece no mesmo lugar no
index; round-trip clique→salvo→exibição com erro < 1 px antigo.

**Resultado (implementado no `admin.html`):**

- Modo padrão geográfico com as 3 camadas no preview: OSM + Camada 02
  (`camada02.geojson`, painel 350, não-interativa) + zonas convertidas.
  **Toggle e opacidade da Camada 02** no painel (slider 0–1 aplicado via
  `setStyle`); `?pixel=1` volta ao modo tiles antigo e oculta esses controles.
- Conversões pela matriz da Fase 1: `px()` (salvo→lon/lat) e `paraPx()`
  (lon/lat→salvo, inversa EPSG:3857→pixels antigos), usadas em desenho,
  arrasto de vértices/área e edição — dados salvos inalterados.
- Snap recalculado para o modo geo (tolerância de 12 px de tela convertida
  de graus de longitude para pixels antigos).
- Validação: toggle/opacidade ao vivo (0,9→0,3; liga/desliga a camada);
  zona desenhada por cliques geográficos salvou **exatamente**
  `[[2800,1400],[3200,1400],[3200,1800],[2800,1800]]` (erro 0 px no
  round-trip); arrastar vértice de `[2800,1400]` para lon/lat de
  `[2700,1400]` converteu exato; a mesma zona apareceu sobre as ruas reais
  no index (zoom 16). Zona de teste excluída ao final (API só com a Zona 07
  preexistente).

---

## Fase 5 — Ruas semânticas via OSM ✅ CONCLUÍDA (cobertura parcial — ver abaixo)

**Objetivo:** substituir/complementar a lista curada de ruas pela geometria
real do OSM, com o trecho exato da rua no destaque.

Tarefas:

1. Extrato do OSM do município (Geofabrik/Overpass), filtrando vias com
   nome; simplificar e guardar como dataset de ruas (lon/lat + nome).
2. *Spatial join* rua ↔ zona (QGIS/PostGIS/Shapely) para gerar, por zona, a
   lista de ruas e seus trechos; avaliar cobertura contra o gabarito da
   Zona 07 (Avenida Amir Fileto de Oliveira, Avenida F, Avenida D,
   Rua João Roberto Alves, Rua Prof. Ana Maria Ramos Avellar e
   Avenida Omar Pocahonga Vileta).
3. Busca passa a destacar o **trecho** (LineString) em vez da zona inteira;
   ruas só no PDF (não mapeadas) permanecem pela lista curada.

**Critério de aceite:** ≥ 5 das 6 ruas do gabarito localizadas no OSM com
geometria sobreposta à planta; divergências documentadas.

**Resultado (implementado em `extrair_ruas_osm.py` → `ruas-osm.geojson`):**

- Consulta Overpass (vias nomeadas, bbox da folha + margem): 1.862 feições,
  978 nomes distintos, 0,42 MB (simplificação de 2 m em EPSG:3857).
- Cruzamento espacial com as zonas desenhadas (matriz da Fase 1): cada feição
  guarda o trecho recortado pela zona (`zona`) ou `null`.
- Busca no index mescla as duas fontes: ruas curadas (destaca a zona) e ruas
  OSM (destaca o **trecho exato**, popup nome+zona) — testado com `amir`.
- **Cobertura do gabarito da Zona 07 no OSM: critério NÃO atingido (3/6
  semânticos, 0/6 exatos).** Encontradas: `Rua Amir Fileto de Oliveira`
  (= Avenida Amir Fileto de Oliveira do PDF), `Rua F` (= Avenida F) e
  `Rua Omar Paranaíba Vilela` (grafia real em vez de “Omar Pocahonga
  Vileta”). Ausentes: Avenida D, Rua João Roberto Alves e Rua Prof. Ana
  Maria Ramos Avellar. Por isso a lista curada do PDF continua sendo a
  fonte autoritativa para essas ruas; o OSM complementa com geometria.

---

## Fase 6 — QA, desempenho e fechamento ✅ CONCLUÍDA

1. Checklist de alinhamento em zooms 0–máximo (tiles OSM × Camada 02 ×
   zonas), incluindo bordas da folha e a Zona 07.
2. Atribuição ODbL visível, cache dos GeoJSON estáticos, pesos de download
   por camada medidos.
3. Remoção do modo pixel antigo (ou manutenção explícita dele, a decidir),
   README final e limpeza de artefatos intermediários (ex.:
   `geojosn-simplificado.geojson`, se não for mais necessário).

**Resultado:** checklist completo em `QA_FASE6.md` — alinhamento conferido
em zoom total (13), 15–17 (Zona 07) e nos cantos NO/SE da folha (zoom 16),
com 0 erros de console; pesos medidos por camada (Camada 02: 0,56 MB,
ruas OSM: 0,42 MB sob demanda, tiles próprios imutáveis por 1 ano, HTML
`no-cache`); atribuição ODbL presente nos dois modos. **Decisão:** modo pixel
**mantido explicitamente** como fallback (`?pixel=1`), sem remoção nesta
fase. `geojosn-simplificado.geojson` (72,8 MB) removido para a Lixeira;
`geojosn-otimizado.geojson` mantido como base de consultas no servidor.

---

## Apêndice — Refino da transformação (pós-Fase 6) ✅ testado e adotado

Antes de qualquer ajuste fino, foi criado **backup completo** do projeto em
`Desktop\mapa_generica_backup_20261209-233206` (2926 arquivos, hashes
conferidos nos arquivos-chave).

Teste comparativo (`testar_refino.py` → `refino_transformacao.json`) entre
a matriz da Fase 1, refit afim, afim só dos GCPs e TPS (49 controles):

| Candidato | Holdout (mediana) | Distância ao OSM (mediana) |
|---|---:|---:|
| Atual (Fase 1, ORB) | 4,29 m | 6,93 m |
| Afim refit | 4,28 m | 6,93 m |
| **Afim GCPs (adotada)** | 4,75 m | **5,86 m** |
| TPS (λ=1e7) | 4,39 m | 6,65 m |

A afim dos GCPs do QGIS — pontos de controle escolhidos contra o mundo real —
foi a melhor na métrica que importa (distância às ruas do OSM: −15% na
mediana), e as matrizes diferem por apenas 1,3–4,4 m nos cantos da folha.
Ela foi adotada no `index.html`/`admin.html` (com sua inversa), mantendo os
dados salvos em pixels; round-trip clique→salvo medido com **erro 0 px**.
O TPS não compensou (pior no holdout). Resíduo restante é predominantemente
o desenho da planta × geometria do OSM, não a transformação.

---

## Riscos e notas

- **Precisão:** a planta é desenho cadastral; desvios de metros são
  esperados e aceitáveis para marcação por quadra/zona.
- **Cobertura OSM:** nomes podem divergir dos oficiais (loteamentos novos);
  o gabarito da Zona 07 é o teste de referência.
- **Licença:** dados OSM sob ODbL — atribuição obrigatória na exibição.
- **Compatibilidade:** dados salvos em pixels continuam válidos durante
  toda a migração (conversão só na leitura/escrita do front).
