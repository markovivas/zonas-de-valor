# Implementações futuras

Documento de melhorias sugeridas para o Sistema de Zonas – PGV (mapa interativo).  
Base atual: versão funcional (v1) com visualizador (`index.html`), administração (`admin.html`), API REST (`server.js`), validação geométrica (`validacao.js`) e persistência em `data/zonas.json`.

## Já realizado
- [x] Criado `.gitignore` para ignorar artefatos grandes de criação/georreferenciamento no GitHub: `geojosn.geojson`, `imagem_modificado.tif`, `imagem_modificado.tif.aux.xml` (mantendo `imagem.pdf`).

---

## 1. Segurança e acesso (alta prioridade)

- [x] **Proteger o admin e a API de escrita.** Hoje `/admin.html` e os endpoints `POST/PUT/DELETE /api/zonas*` não têm autenticação; qualquer pessoa com acesso ao servidor pode alterar ou apagar zonas.
  - Opções: autenticação básica (usuário/senha) ou token no servidor/reverse proxy; ou restringir acesso por rede/VPN.
- [x] **Restringir a interface de escuta.** `server.listen(PORT)` aceita conexões de qualquer interface. Para uso local, permitir configurar `HOST=127.0.0.1` (ex.: `process.env.HOST || '127.0.0.1'` quando desejado).
- [x] **Limitar arquivos estáticos expostos.** O servidor atualmente serve qualquer arquivo dentro da pasta do projeto (risco de expor `data/zonas.json`, scripts `.py`, `.md`, etc.).
  - Usar whitelist de caminhos/arquivos públicos (ex.: `index.html`, `admin.html`, `imagem.png`, `validacao.js`, `tiles/`, GeoJSONs públicos necessários, `transformacao.json`/`refino_transformacao.json` se usados pelo front).
  - Bloquear explicitamente diretórios sensíveis como `data/`.

## 2. Confiabilidade dos dados (alta prioridade)

- [x] **Backup/versionamento de `data/zonas.json`.** É o “banco” inteiro em um único arquivo.
  - Antes de salvar, gravar cópia com timestamp (ex.: `data/backups/zonas-YYYYMMDD-HHMMSS.json`) e manter as N últimas.
  - Definir política clara: versionar ou não `data/` conforme o ambiente (código vs. dados de produção).
- [x] **Proteger contra escrita concorrente/corrompimento.** O padrão atual (tmp + rename) é bom, mas duas edições simultâneas podem causar *last-write-wins* sem aviso.
  - Implementar fila/lock simples em memória para escritas.
  - Considerar controle de versão/ETag (`If-Match`) ou campo `updatedAt` para detectar conflito.
- [x] **Validar também na carga do arquivo.** Se `zonas.json` for editado manualmente e ficar inválido, o sistema carrega silenciosamente como `[]`.
  - Registrar erro no log.
  - Preservar cópia do arquivo inválido antes de sobrescrever/ignorar.
  - Opcional: endpoint/admin para mostrar status de integridade dos dados.

## 3. Manutenção e qualidade (média prioridade)

- [x] **Adicionar script de teste no `package.json`.**
  - Ex.: `"test": "node validacao.test.js"`.
  - Rodar antes de publicar alterações.
- [x] **Ampliar testes.**
  - Cobrir casos de `validacao.js` já existentes e manter como base.
  - Adicionar testes da API/normalização (`server.js`): importação em lote, IDs duplicados, rejeição de geometria inválida, limites de tamanho/campos, métodos não permitidos.
- [x] **Corrigir encoding do `README.md`.** O texto apresenta mojibake (`�`), indicando mistura de encoding.
  - Salvar como UTF-8 (preferencialmente sem BOM) e revisar acentuação.
- [x] **Ajustar `.gitignore` operacional (conforme política).**
  - Incluir `node_modules/`, `*.log`, arquivos temporários do editor/SO.
  - Decidir política para `data/` e `data/backups/` (normalmente não versionar dados de produção; ou versionar com cuidado).
- [x] **Documentar a “fonte da verdade”.** No README, deixar claro que:
  - `transformacao.json` / `refino_transformacao.json` são artefatos críticos de alinhamento;
  - `geojosn.geojson` e `imagem_modificado.tif` são insumos de geração/reprocessamento (não runtime);
  - quais arquivos podem ser regenerados e por quais scripts.

## 4. Operação e UX (média prioridade)

- [x] **Mensagens de erro mais visíveis no admin.** Exibir falhas de salvar/carregar API (rede, 400/500) e conflitos de edição de forma clara.
- [x] **Confirmação de ações destrutivas + backup antes de importar.** Já existe export/import; destacar “exportar backup” antes de importação/substituição em lote.
- [x] **Endpoint de saúde/diagnóstico.** Ex.: `GET /api/health` retornando status, contagem de zonas e versão.
- [x] **Logs mais úteis.** Registrar erros de leitura/escrita em disco e validações rejeitadas (sem vazar dados sensíveis).
- [x] **Acessibilidade básica.** Rótulos de formulário associados, foco visível, contraste adequado, navegação por teclado.

## 5. Evolução (baixa prioridade / quando fizer sentido)

- [x] **Servir arquivos estáticos por stream.** Usar `fs.createReadStream` para arquivos maiores (ex.: `imagem.png`) em vez de `fs.readFile`, reduzindo pico de memória.
- [x] **Histórico de alterações (auditoria).** Registrar quem/quando alterou cada zona (útil em ambiente de prefeitura).
- [x] **CI simples.** GitHub Actions executando `npm test` em push/PR.
- [x] **Separar configuração.** Centralizar configurações (host, porta, caminhos, limites) por variáveis de ambiente/documentação.

---

## 6. Melhorias visuais e de estilo

### 6.1 Direção visual (recomendada)
- [x] **Tom institucional/neutro**: cinzas + uma cor de ação (azul/verde), evitando aparência genérica.
- [x] **Consistência**: definir tokens de cor/espaçamento/tipografia e reutilizar em `index.html` e `admin.html`.
- [x] **Hierarquia clara**: no admin, separar blocos de “dados da zona”, “geometria/desenho” e “ações”.

Exemplo de base (tokens CSS):

```css
:root {
  --bg: #f6f7f9;
  --surface: #ffffff;
  --text: #1f2937;
  --muted: #6b7280;
  --border: #d7dbe2;
  --primary: #1f5f8b;   /* ação principal */
  --danger: #b42318;    /* excluir/limpar */
  --radius: 8px;
  --shadow: 0 1px 4px rgba(0,0,0,.12);
  font-family: system-ui, -apple-system, "Segoe UI", Roboto, Arial, sans-serif;
}
```

### 6.2 Mapa público (`index.html`)
- [x] **Busca com aparência de componente.** Campo com ícone de lupa, borda suave, cantos arredondados e foco visível; resultados com hover/seleção marcados.
- [x] **Popup mais informativo.** Título (nome da zona), valor em destaque e lista de ruas em bloco com rolagem quando longa.
- [x] **Feedback no mapa.** Hover na zona (leve aumento de opacidade/contorno) e `cursor: pointer` para indicar clique.
- [x] **Identidade/contexto.** Selo fixo discreto (ex.: “PGV – <Município>”), idealmente configurável.
- [x] **Mobile.** Busca ocupando largura útil em telas pequenas, mantendo controles do Leaflet acessíveis.

### 6.3 Admin (`admin.html`)
- [x] **Painel em seções/cartões.** Fundo branco, borda e sombra leve em vez de formulário contínuo.
- [x] **Hierarquia de botões.**
  - Primário: “Salvar zona” (`--primary`, texto branco).
  - Secundário: “Desenhar/Concluir/Cancelar”.
  - Perigo: “Excluir/Limpar” (`--danger`), separado dos demais.
  - Estado `:disabled` bem visível.
- [x] **Status do backend como badge.** “Conectado ao servidor” (verde) / “Modo local (localStorage)” (âmbar).
- [x] **Modo desenho evidente.** Aviso destacado quando ativo (“Modo desenho ativo — clique no mapa”).
- [x] **Lista de zonas mais legível.** Swatch da cor, nome, valor e ações alinhadas; destacar linha em edição.
- [x] **Mensagens de feedback.** Estilizar `#msg` como alerta de sucesso/erro (fundo + borda), não apenas texto colorido.
- [x] **Limpeza de estilos inline.** Mover `style="..."` para classes/CSS.

### 6.4 Cartografia (camadas/zonas)
- [x] **Ajustar estilo das zonas.** O atual `preto + fillOpacity 0.5` funciona, mas pode pesar sobre o OSM. Sugestão: contorno `#1f2937`, `weight: 2`, `fillOpacity` ~0.35; zona selecionada/em edição com destaque (contorno mais forte ou tracejado).
- [x] **Paleta de cores de zonas.** Oferecer presets (pastéis) com bom contraste entre si, mantendo o color picker para casos especiais.
- [x] **Rótulos legíveis no mapa.** Adicionar halo/contorno branco no texto para leitura sobre ruas/tiles.
- [x] **Camada 02 discreta.** Manter como referência; avaliar opacidade padrão um pouco menor (mantendo controle de ajuste).
- [x] **Destaque de busca de rua.** Manter vermelho, mas harmonizar com popup/contorno (consistência com `#dc2626`).

### 6.5 Acessibilidade e acabamento (quick wins)
- [x] **`:focus-visible`** em botões, inputs e links.
- [x] **Contraste suficiente** em textos pequenos (evitar cinzas claros demais).
- [x] **Estados de carregamento** discretos (“Carregando zonas…”, “Buscando ruas…”).
- [x] **Favicon simples** e títulos consistentes entre páginas.

### 6.6 Quick wins visuais (maior ganho com pouco esforço)
- [x] Definir tokens CSS compartilhados.
- [x] Padronizar estilos de botão/input/select/textarea.
- [x] Transformar status do backend em badge.
- [x] Melhorar estrutura visual do popup.
- [x] Adicionar hover/seleção de zona no mapa.

Esses itens mudam bastante a percepção do sistema sem alterar a lógica principal.
