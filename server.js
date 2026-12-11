// Servidor do Sistema de Zonas (PGV): serve index.html/admin.html/imagem.png
// e a API REST de zonas, persistindo em data/zonas.json (sem dependencias).
// Autenticacao: Basic (AUTH_USER/AUTH_PASS) nas escritas da API;
// /admin.html liberado apos POST /api/auth (tela de login).
// Uso: node server.js  ->  http://localhost:PORT e tambem pela rede local (default: HOST=0.0.0.0)
// Para restringir a esta maquina: node server.js --local  (ou HOST=127.0.0.1)
const http = require('node:http');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const crypto = require('node:crypto');
const VG = require('./validacao.js');
const { version } = require('./package.json');

// ---------- configuracao (variaveis de ambiente) ----------
const PORT = process.env.PORT || 3000;
// Acesso pela rede local por padrao; `--local` (ou HOST=127.0.0.1) restringe a esta maquina.
const SOMENTE_LOCAL = process.argv.includes('--local') || process.argv.includes('-l');
const HOST = process.env.HOST || (SOMENTE_LOCAL ? '127.0.0.1' : '0.0.0.0');
const AUTH_USER = process.env.AUTH_USER || 'SEFIN';
const AUTH_PASS = process.env.AUTH_PASS || 'admin';
const DATA_FILE = process.env.DATA_FILE || path.join(__dirname, 'data', 'zonas.json');
const DATA_DIR = path.dirname(DATA_FILE);
const BACKUP_DIR = path.join(DATA_DIR, 'backups');
const NUM_BACKUP = parseInt(process.env.BACKUP_LIMIT || '5', 10);
const IMG_W = 4493, IMG_H = 3179;
const TAMANHO_STREAM = 256 * 1024; // acima disso, servir via stream

// ---------- arquivos estaticos permitidos (whitelist) ----------
const ARQUIVOS_PUBLICOS = new Set([
  'index.html', 'admin.html', 'tela_login.html', 'Logo-Horizontal.png', 'imagem.png', 'validacao.js',
  'camada02.geojson', 'camada02-amostra.geojson', 'ruas-osm.geojson',
  'transformacao.json', 'refino_transformacao.json'
]);
const DIRETORIOS_PUBLICOS = ['tiles'];
const TIPOS = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8', '.png': 'image/png', '.svg': 'image/svg+xml',
  '.pdf': 'application/pdf', '.json': 'application/json; charset=utf-8',
  '.geojson': 'application/geo+json; charset=utf-8'
};

fs.mkdirSync(DATA_DIR, { recursive: true });
if (!fs.existsSync(DATA_FILE)) fs.writeFileSync(DATA_FILE, '[]', 'utf8');

// ---------- autenticacao ----------
let quemAuditoria = 'anonimo';
// acesso ao admin via tela de login (POST /api/auth)
let autenticado = false;
function autorizar(req) {
  const h = req.headers['authorization'] || '';
  if (h.startsWith('Basic ')) {
    let buf;
    try { buf = Buffer.from(h.slice(6), 'base64').toString('utf8'); } catch (e) { return { ok: false }; }
    const i = buf.indexOf(':');
    if (i < 0) return { ok: false };
    const u = buf.slice(0, i), p = buf.slice(i + 1);
    if (u === AUTH_USER && p === AUTH_PASS) { quemAuditoria = u; return { ok: true, quem: u }; }
  }
  return { ok: false };
}

// ---------- dados ----------
function DataHora() { return new Date().toISOString().replace(/[:.]/g, '-'); }
let dadosInvalidos = false;

function carregar() {
  try {
    const arr = JSON.parse(fs.readFileSync(DATA_FILE, 'utf8'));
    if (!Array.isArray(arr)) throw new Error('formato inesperado (esperado array)');
    return arr;
  } catch (e) {
    // arquivo invalido: registrar erro no log e preservar copia antes de ignorar
    dadosInvalidos = true;
    try {
      fs.mkdirSync(DATA_DIR, { recursive: true });
      const nome = 'zonas.invalid-' + DataHora() + '.json';
      fs.copyFileSync(DATA_FILE, path.join(DATA_DIR, nome));
      console.error('carregar: dados invalidos (' + e.message + '); copia salva em ' + path.join(DATA_DIR, nome));
    } catch (e2) {
      console.error('carregar: falha ao preservar copia invalida: ' + e2.message);
    }
    return [];
  }
}

// copia timestampada antes de salvar; mantem as N mais recentes
function criarBackup() {
  try {
    if (!fs.existsSync(DATA_FILE)) return;
    fs.mkdirSync(BACKUP_DIR, { recursive: true });
    fs.copyFileSync(DATA_FILE, path.join(BACKUP_DIR, 'zonas-' + DataHora() + '.json'));
  } catch (e) { console.error('backup: falha ao criar backup: ' + e.message); }
}
function conservarBackups() {
  try {
    if (!fs.existsSync(BACKUP_DIR)) return;
    const arquivos = fs.readdirSync(BACKUP_DIR).filter(f => /^zonas-.*\.json$/.test(f)).sort();
    while (arquivos.length > NUM_BACKUP) fs.unlinkSync(path.join(BACKUP_DIR, arquivos.shift()));
  } catch (e) { console.error('backup: falha ao conservar backups: ' + e.message); }
}
function salvar(zonas) {
  criarBackup();
  const tmp = DATA_FILE + '.tmp';
  try {
    fs.writeFileSync(tmp, JSON.stringify(zonas, null, 2), 'utf8');
    fs.renameSync(tmp, DATA_FILE);
    conservarBackups();
  } catch (e) {
    console.error('salvar: falha ao gravar dados: ' + e.message);
    throw e;
  }
}

// fila simples em memoria para serializar escritas (evita last-write-wins)
let fila = Promise.resolve();
function comLock(fn) {
  const run = fila.then(fn);
  fila = run.catch(() => {});
  return run;
}

let zonas = carregar();

// ---------- auditoria ----------
const auditoria = [];
function registrarAuditoria(acao, detalhe) {
  const entrada = { quando: new Date().toISOString(), quem: quemAuditoria, acao: acao, detalhe: detalhe };
  auditoria.push(entrada);
  console.log('[auditoria] ' + entrada.quando + ' | ' + entrada.quem + ' | ' + entrada.acao + ' | ' + entrada.detalhe);
}

// ---------- validacao ----------
function anelValido(anel) {
  if (!Array.isArray(anel) || anel.length < 3) return false;
  return anel.every(p => Array.isArray(p) && p.length >= 2
    && Number.isFinite(p[0]) && Number.isFinite(p[1])
    && p[0] >= 0 && p[0] <= IMG_W && p[1] >= 0 && p[1] <= IMG_H);
}
function geometriaValida(geo) {
  if (geo == null) return true; // sem desenho (so legenda) e aceitavel
  if (!Array.isArray(geo)) return false;
  return geo.every(a => a && anelValido(a.externo)
    && (a.buracos == null || (Array.isArray(a.buracos) && a.buracos.every(anelValido))));
}
function validar(corpo) {
  if (!corpo || typeof corpo !== 'object') return 'corpo invalido';
  if (typeof corpo.rotulo !== 'string' || !corpo.rotulo.trim() || corpo.rotulo.length > 80) return 'rotulo invalido';
  if (corpo.valor != null && (typeof corpo.valor !== 'string' || corpo.valor.length > 60)) return 'valor invalido';
  if (corpo.cor != null && !/^#[0-9a-fA-F]{6}$/.test(corpo.cor)) return 'cor invalida';
  if (corpo.ruas != null && (!Array.isArray(corpo.ruas) || corpo.ruas.length > 500
    || corpo.ruas.some(r => typeof r !== 'string' || r.length > 120))) return 'ruas invalido';
  if (!geometriaValida(corpo.geometria)) return 'geometria invalida';
  return null;
}
function normalizar(corpo, id) {
  return {
    id: id,
    rotulo: corpo.rotulo.trim(),
    valor: corpo.valor || '',
    cor: corpo.cor && /^#[0-9a-fA-F]{6}$/.test(corpo.cor) ? corpo.cor : '#3388ff',
    legenda: corpo.legenda !== false,
    rotuloMapa: corpo.rotuloMapa !== false,
    ruas: Array.isArray(corpo.ruas) ? corpo.ruas.map(r => String(r).trim()).filter(Boolean).slice(0, 500) : [],
    geometria: Array.isArray(corpo.geometria)
      ? corpo.geometria.map(a => ({
          externo: a.externo.map(p => [Number(p[0]), Number(p[1])]),
          buracos: (a.buracos || []).map(b => b.map(p => [Number(p[0]), Number(p[1])]))
        }))
      : [],
    atualizadoEm: new Date().toISOString()
  };
}

// ---------- HTTP ----------
function enviarJson(res, status, obj) {
  const corpo = JSON.stringify(obj);
  res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8' });
  res.end(corpo);
}
function lerCorpo(req) {
  return new Promise((resolve, reject) => {
    let dados = '';
    req.on('data', c => { dados += c; if (dados.length > 5_000_000) { reject(new Error('corpo muito grande')); req.destroy(); } });
    req.on('end', () => { try { resolve(dados ? JSON.parse(dados) : {}); } catch (e) { reject(e); } });
    req.on('error', reject);
  });
}

// ---------- manipuladores da API (escritas, enfileiradas) ----------
async function criarZona(req, res) {
  try {
    const corpo = await lerCorpo(req);
    const erro = validar(corpo);
    if (erro) { console.warn('validacao rejeitada: ' + erro); return enviarJson(res, 400, { erro }); }
    const vg = VG.validarGeometria(corpo.geometria || []);
    if (!vg.ok) { console.warn('validacao rejeitada: geometria invalida: ' + vg.erro); return enviarJson(res, 400, { erro: 'geometria invalida: ' + vg.erro }); }
    const z = normalizar(corpo, crypto.randomUUID());
    zonas.push(z); salvar(zonas);
    registrarAuditoria('criar', z.id);
    return enviarJson(res, 201, z);
  } catch (e) {
    return enviarJson(res, 400, { erro: 'requisicao invalida: ' + e.message });
  }
}
async function atualizarZona(req, res, id) {
  try {
    const i = zonas.findIndex(x => x.id === id);
    if (i < 0) return enviarJson(res, 404, { erro: 'zona nao encontrada' });
    const corpo = await lerCorpo(req);
    const erro = validar(corpo);
    if (erro) { console.warn('validacao rejeitada: ' + erro); return enviarJson(res, 400, { erro }); }
    const vg = VG.validarGeometria(corpo.geometria || []);
    if (!vg.ok) { console.warn('validacao rejeitada: geometria invalida: ' + vg.erro); return enviarJson(res, 400, { erro: 'geometria invalida: ' + vg.erro }); }
    corpo.geometria = vg.geometria;
    zonas[i] = normalizar(corpo, id);
    salvar(zonas);
    registrarAuditoria('atualizar', id);
    return enviarJson(res, 200, zonas[i]);
  } catch (e) {
    return enviarJson(res, 400, { erro: 'requisicao invalida: ' + e.message });
  }
}
async function excluirZona(req, res, id) {
  try {
    const i = zonas.findIndex(x => x.id === id);
    if (i < 0) return enviarJson(res, 404, { erro: 'zona nao encontrada' });
    const z = zonas[i];
    zonas.splice(i, 1);
    salvar(zonas);
    registrarAuditoria('excluir', id);
    return enviarJson(res, 200, { ok: true });
  } catch (e) {
    return enviarJson(res, 400, { erro: 'requisicao invalida: ' + e.message });
  }
}
async function importarZonas(req, res) {
  try {
    const corpo = await lerCorpo(req);
    if (!corpo || !Array.isArray(corpo.zonas)) return enviarJson(res, 400, { erro: 'envie {zonas:[...]}' });
    const vistos = new Set();
    const novas = [];
    for (let i = 0; i < corpo.zonas.length; i++) {
      const zc = corpo.zonas[i];
      const erro = validar(zc);
      if (erro) { console.warn('validacao rejeitada: ' + erro); return enviarJson(res, 400, { erro: 'zona ' + (i + 1) + ': ' + erro }); }
      const vg = VG.validarGeometria(zc.geometria || []);
      if (!vg.ok) { console.warn('validacao rejeitada: geometria invalida: ' + vg.erro); return enviarJson(res, 400, { erro: 'zona ' + (i + 1) + ': geometria invalida: ' + vg.erro }); }
      zc.geometria = vg.geometria;
      const idNovo = (zc.id && typeof zc.id === 'string') ? zc.id : crypto.randomUUID();
      if (vistos.has(idNovo)) { console.warn('validacao rejeitada: id duplicado na importacao'); return enviarJson(res, 400, { erro: 'zona ' + (i + 1) + ': id duplicado' }); }
      vistos.add(idNovo);
      novas.push(normalizar(zc, idNovo));
    }
    zonas = novas;
    salvar(zonas);
    registrarAuditoria('importar', novas.length + ' zona(s)');
    return enviarJson(res, 200, zonas);
  } catch (e) {
    return enviarJson(res, 400, { erro: 'requisicao invalida: ' + e.message });
  }
}

// ---------- arquivos estaticos ----------
function caminhoPermitido(relativo) {
  const partes = relativo.split('/').filter(Boolean);
  if (!partes.length) return false;
  if (DIRETORIOS_PUBLICOS.includes(partes[0])) return true;
  return ARQUIVOS_PUBLICOS.has(partes.join('/'));
}
function servirStatic(req, res, relativo) {
  const raiz = __dirname;
  const caminho = path.join(raiz, relativo);
  fs.stat(caminho, (err, st) => {
    if (err) { res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' }); return res.end('nao encontrado'); }
    let cache = 'public, max-age=86400';
    if (relativo.startsWith('tiles/')) cache = 'public, max-age=31536000, immutable';
    else if (path.extname(caminho) === '.html') cache = 'no-cache';
    res.writeHead(200, {
      'Content-Type': TIPOS[path.extname(caminho)] || 'application/octet-stream',
      'Cache-Control': cache
    });
    if (req.method === 'HEAD') return res.end();
    if (st.size > TAMANHO_STREAM) {
      // arquivos grandes (ex.: imagem.png): stream em vez de readFile
      const stream = fs.createReadStream(caminho);
      stream.on('error', (e) => { console.error('servir: falha ao ler ' + relativo + ': ' + e.message); try { res.destroy(); } catch (e2) { /* noop */ } });
      stream.pipe(res);
    } else {
      fs.readFile(caminho, (err2, dados) => {
        if (err2) { console.error('servir: falha ao ler ' + relativo + ': ' + err2.message); res.writeHead(404); return res.end('nao encontrado'); }
        res.end(dados);
      });
    }
  });
}

// ---------- rotas ----------
async function tratar(req, res) {
  const url = new URL(req.url, 'http://localhost');
  const p = url.pathname;

  if (p === '/api/health') {
    if (req.method !== 'GET') return enviarJson(res, 405, { erro: 'metodo nao permitido' });
    return enviarJson(res, 200, { status: 'ok', zonas: zonas.length, versao: version });
  }

  // login via tela: valida usuario/senha (Sefin/admin por padrao)
  if (p === '/api/auth') {
    if (req.method !== 'POST') return enviarJson(res, 405, { erro: 'metodo nao permitido' });
    try {
      const corpo = await lerCorpo(req);
      if (!corpo || corpo.usuario !== AUTH_USER || corpo.senha !== AUTH_PASS) {
        return enviarJson(res, 401, { erro: 'credenciais invalidas' });
      }
      autenticado = true;
      return enviarJson(res, 200, { ok: true });
    } catch (e) {
      return enviarJson(res, 401, { erro: 'credenciais invalidas' });
    }
  }

  if (p === '/api/zonas' || p.startsWith('/api/zonas/')) {
    if (req.method === 'GET') {
      if (p === '/api/zonas') return enviarJson(res, 200, zonas);
      const m = p.match(/^\/api\/zonas\/([^/]+)$/);
      if (m) {
        const id = decodeURIComponent(m[1]);
        const z = zonas.find(x => x.id === id);
        return z ? enviarJson(res, 200, z) : enviarJson(res, 404, { erro: 'zona nao encontrada' });
      }
      return enviarJson(res, 404, { erro: 'rota nao encontrada' });
    }
    // apenas GET/POST/PUT/DELETE; outros metodos -> 405 (independente de auth)
    if (!['GET', 'POST', 'PUT', 'DELETE'].includes(req.method)) {
      return enviarJson(res, 405, { erro: 'metodo nao permitido' });
    }
    // escritas (POST/PUT/DELETE) exigem autenticacao
    if (!autorizar(req).ok) {
      res.writeHead(401, { 'WWW-Authenticate': 'Basic realm="PGV"', 'Content-Type': 'application/json; charset=utf-8' });
      return res.end(JSON.stringify({ erro: 'autenticacao necessaria' }));
    }
    if (req.method === 'POST') {
      if (p === '/api/zonas') return comLock(() => criarZona(req, res));
      if (p === '/api/zonas/importar') return comLock(() => importarZonas(req, res));
      return enviarJson(res, 405, { erro: 'metodo nao permitido' });
    }
    if (req.method === 'PUT') {
      const m = p.match(/^\/api\/zonas\/([^/]+)$/);
      if (m) return comLock(() => atualizarZona(req, res, decodeURIComponent(m[1])));
      return enviarJson(res, 405, { erro: 'metodo nao permitido' });
    }
    if (req.method === 'DELETE') {
      const m = p.match(/^\/api\/zonas\/([^/]+)$/);
      if (m) return comLock(() => excluirZona(req, res, decodeURIComponent(m[1])));
      return enviarJson(res, 405, { erro: 'metodo nao permitido' });
    }
    return enviarJson(res, 405, { erro: 'metodo nao permitido' });
  }

  // arquivos estaticos
  if (req.method !== 'GET' && req.method !== 'HEAD') { res.writeHead(405); return res.end(); }
  // a raiz mostra a tela de login; o mapa fica em /index.html
  const relativo = p === '/' ? 'tela_login.html' : decodeURIComponent(p.slice(1));
  if (relativo.split('/').includes('..')) { res.writeHead(403); return res.end('proibido'); }
  if (relativo === 'admin.html' && !autenticado) {
    res.writeHead(302, { Location: '/' });
    return res.end();
  }
  if (!caminhoPermitido(relativo)) { res.writeHead(404); return res.end('nao encontrado'); }
  servirStatic(req, res, relativo);
}

// ---------- servidor (exportado para testes) ----------
function criarServidor() {
  return http.createServer(tratar);
}

// IPv4 nao internos (para exibir os enderecos de acesso pela rede local).
// Adaptadores virtuais (WSL, Docker, Hyper-V etc.) sao omitidos quando ha algum real.
const ADAPTADOR_VIRTUAL = /(vEthernet|WSL|Docker|Hyper-V|VMware|VirtualBox|Loopback|TAP-)/i;
function ipsDaRede() {
  const todos = [];
  const interfaces = os.networkInterfaces();
  Object.keys(interfaces).forEach((nome) => {
    (interfaces[nome] || []).forEach((info) => {
      if (info && info.family === 'IPv4' && !info.internal) todos.push({ nome: nome, ip: info.address });
    });
  });
  const reais = todos.filter((i) => !ADAPTADOR_VIRTUAL.test(i.nome));
  return reais.length ? reais : todos;
}

if (require.main === module) {
  const servidor = criarServidor();
  servidor.on('error', (e) => {
    if (e.code === 'EADDRINUSE') console.error('Porta ' + PORT + ' ja esta em uso. Encerre o outro servidor ou use PORT=outra porta.');
    else console.error('Falha ao iniciar o servidor: ' + e.message);
    process.exit(1);
  });
  servidor.listen(PORT, HOST, () => {
    const abertoNaRede = HOST === '0.0.0.0' || HOST === '::';
    console.log('Sistema de Zonas v' + version + ' - usuario: ' + AUTH_USER);
    console.log('  Local:  http://localhost:' + PORT + '/');
    if (abertoNaRede) {
      const ips = ipsDaRede();
      if (ips.length) {
        ips.forEach((i) => console.log('  Rede:   http://' + i.ip + ':' + PORT + '/  (' + i.nome + ')'));
      } else {
        console.log('  Rede:   nenhum IPv4 de rede local encontrado (apenas esta maquina)');
      }
      console.log('  Admin:  /admin.html   Mapa: /index.html');
      console.log('  Para restringir a esta maquina: node server.js --local');
      if (AUTH_PASS === 'admin') console.log('  ATENCAO: senha padrao em uso. Defina AUTH_PASS antes de expor na rede.');
    } else {
      console.log('  Acesso restrito a esta maquina (HOST=' + HOST + ').');
    }
  });
}

module.exports = { criarServidor, carregar, salvar, comLock, autorizar, caminhoPermitido };
