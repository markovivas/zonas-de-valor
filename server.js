// Servidor do Sistema de Zonas (PGV): serve index.html/admin.html/imagem.png
// e a API REST de zonas, persistindo em data/zonas.json (sem dependencias).
// Uso: node server.js  ->  http://localhost:3000
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const VG = require('./validacao.js');

const PORT = process.env.PORT || 3000;
const ROOT = __dirname;
const DATA_DIR = path.join(ROOT, 'data');
const DATA_FILE = path.join(DATA_DIR, 'zonas.json');
const IMG_W = 4493, IMG_H = 3179;

fs.mkdirSync(DATA_DIR, { recursive: true });
if (!fs.existsSync(DATA_FILE)) fs.writeFileSync(DATA_FILE, '[]', 'utf8');

function carregar() {
  try {
    const arr = JSON.parse(fs.readFileSync(DATA_FILE, 'utf8'));
    return Array.isArray(arr) ? arr : [];
  } catch (e) { return []; }
}
function salvar(zonas) {
  const tmp = DATA_FILE + '.tmp';
  fs.writeFileSync(tmp, JSON.stringify(zonas, null, 2), 'utf8');
  fs.renameSync(tmp, DATA_FILE);
}
let zonas = carregar();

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
      : []
  };
}

// ---------- HTTP ----------
const TIPOS = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8', '.png': 'image/png', '.svg': 'image/svg+xml',
  '.pdf': 'application/pdf', '.json': 'application/json; charset=utf-8',
  '.geojson': 'application/geo+json; charset=utf-8'
};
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

const servidor = http.createServer(async (req, res) => {
  const url = new URL(req.url, 'http://localhost');
  const p = url.pathname;

  // API REST
  if (p === '/api/zonas' || p.startsWith('/api/zonas/')) {
    try {
      if (req.method === 'GET' && p === '/api/zonas') return enviarJson(res, 200, zonas);
      // Importacao em lote (backup): substitui todas as zonas, validando tudo antes.
      if (req.method === 'POST' && p === '/api/zonas/importar') {
        const corpo = await lerCorpo(req);
        if (!corpo || !Array.isArray(corpo.zonas)) return enviarJson(res, 400, { erro: 'envie {zonas:[...]}' });
        const vistos = new Set();
        const novas = [];
        for (let i = 0; i < corpo.zonas.length; i++) {
          const zc = corpo.zonas[i];
          const ez = validar(zc);
          if (ez) return enviarJson(res, 400, { erro: 'zona ' + (i + 1) + ': ' + ez });
          const vg = VG.validarGeometria(zc.geometria || []);
          if (!vg.ok) return enviarJson(res, 400, { erro: 'zona ' + (i + 1) + ': geometria invalida: ' + vg.erro });
          zc.geometria = vg.geometria;
          const idNovo = (zc.id && typeof zc.id === 'string') ? zc.id : crypto.randomUUID();
          if (vistos.has(idNovo)) return enviarJson(res, 400, { erro: 'zona ' + (i + 1) + ': id duplicado' });
          vistos.add(idNovo);
          novas.push(normalizar(zc, idNovo));
        }
        zonas = novas; salvar(zonas);
        return enviarJson(res, 200, zonas);
      }
      const m = p.match(/^\/api\/zonas\/([^/]+)$/);
      const id = m && decodeURIComponent(m[1]);
      if (req.method === 'GET' && id) {
        const z = zonas.find(x => x.id === id);
        return z ? enviarJson(res, 200, z) : enviarJson(res, 404, { erro: 'zona nao encontrada' });
      }
      if (req.method === 'POST' && p === '/api/zonas') {
        const corpo = await lerCorpo(req);
        const erro = validar(corpo);
        if (erro) return enviarJson(res, 400, { erro });
        const vg = VG.validarGeometria(corpo.geometria || []);
        if (!vg.ok) return enviarJson(res, 400, { erro: 'geometria invalida: ' + vg.erro });
        corpo.geometria = vg.geometria;
        const z = normalizar(corpo, crypto.randomUUID());
        zonas.push(z); salvar(zonas);
        return enviarJson(res, 201, z);
      }
      if (req.method === 'PUT' && id) {
        const i = zonas.findIndex(x => x.id === id);
        if (i < 0) return enviarJson(res, 404, { erro: 'zona nao encontrada' });
        const corpo = await lerCorpo(req);
        const erro = validar(corpo);
        if (erro) return enviarJson(res, 400, { erro });
        const vg = VG.validarGeometria(corpo.geometria || []);
        if (!vg.ok) return enviarJson(res, 400, { erro: 'geometria invalida: ' + vg.erro });
        corpo.geometria = vg.geometria;
        zonas[i] = normalizar(corpo, id); salvar(zonas);
        return enviarJson(res, 200, zonas[i]);
      }
      if (req.method === 'DELETE' && id) {
        const i = zonas.findIndex(x => x.id === id);
        if (i < 0) return enviarJson(res, 404, { erro: 'zona nao encontrada' });
        zonas.splice(i, 1); salvar(zonas);
        return enviarJson(res, 200, { ok: true });
      }
      return enviarJson(res, 405, { erro: 'metodo nao permitido' });
    } catch (e) {
      return enviarJson(res, 400, { erro: 'requisicao invalida: ' + e.message });
    }
  }

  // Arquivos estaticos
  if (req.method !== 'GET' && req.method !== 'HEAD') { res.writeHead(405); return res.end(); }
  const relativo = p === '/' ? 'index.html' : decodeURIComponent(p.slice(1));
  const caminho = path.join(ROOT, relativo);
  if (!caminho.startsWith(ROOT)) { res.writeHead(403); return res.end('proibido'); }
  fs.readFile(caminho, (err, dados) => {
    if (err) { res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' }); return res.end('nao encontrado'); }
    // Cache: tiles sao imutaveis por geracao (1 ano); HTML sempre revalida; demais 1 dia.
    let cache = 'public, max-age=86400';
    if (caminho.startsWith(path.join(ROOT, 'tiles'))) cache = 'public, max-age=31536000, immutable';
    else if (path.extname(caminho) === '.html') cache = 'no-cache';
    res.writeHead(200, {
      'Content-Type': TIPOS[path.extname(caminho)] || 'application/octet-stream',
      'Cache-Control': cache
    });
    res.end(req.method === 'HEAD' ? undefined : dados);
  });
});

servidor.listen(PORT, () => {
  console.log(`Sistema de Zonas em http://localhost:${PORT} (admin: /admin.html)`);
});
