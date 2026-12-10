// Testes da API REST do server.js (rodar com `node server.test.js`).
// Usa um arquivo de dados temporario (DATA_FILE) para nao tocar em data/zonas.json.
process.env.DATA_FILE = require('node:path').join(require('node:os').tmpdir(), 'zonas-test-' + process.pid + '.json');
// credenciais fixas para o teste (independentes do padrao do server.js)
process.env.AUTH_USER = 'SEFIN';
process.env.AUTH_PASS = 'admin';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const mod = require('./server.js');
const { criarServidor } = mod;

const AUTH = 'Basic ' + Buffer.from(process.env.AUTH_USER + ':' + process.env.AUTH_PASS).toString('base64');

const server = criarServidor();
let base;

function req(method, p, opts) {
  opts = opts || {};
  return fetch(base + p, {
    method: method,
    headers: Object.assign({}, opts.auth ? { Authorization: AUTH } : {}, opts.body ? { 'Content-Type': 'application/json' } : {}),
    body: opts.body ? JSON.stringify(opts.body) : undefined
  });
}

(async function main() {
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  base = 'http://127.0.0.1:' + server.address().port;

  // health
  let r = await req('GET', '/api/health');
  assert.equal(r.status, 200);
  let j = await r.json();
  assert.equal(j.status, 'ok');
  assert.equal(typeof j.zonas, 'number');
  assert.equal(typeof j.versao, 'string');

  // escritas sem auth -> 401
  r = await req('POST', '/api/zonas', { body: { rotulo: 'X' } });
  assert.equal(r.status, 401);
  r = await req('PUT', '/api/zonas/abc', { body: { rotulo: 'X' } });
  assert.equal(r.status, 401);

  // criar zona (com auth)
  r = await req('POST', '/api/zonas', { auth: true, body: { rotulo: 'Zona A', valor: 'R$ 1', ruas: [], cor: '#123456' } });
  assert.equal(r.status, 201);
  j = await r.json();
  assert.equal(j.rotulo, 'Zona A');
  assert.ok(j.id);

  // id duplicado na importacao em lote
  r = await req('POST', '/api/zonas/importar', { auth: true, body: { zonas: [{ rotulo: 'B', id: j.id }, { rotulo: 'C', id: j.id }] } });
  assert.equal(r.status, 400);
  j = await r.json();
  assert.match(j.erro, /id duplicado/);

  // geometria invalida (anel com menos de 3 vertices)
  r = await req('POST', '/api/zonas', { auth: true, body: { rotulo: 'D', geometria: [[0, 0], [1, 1]] } });
  assert.equal(r.status, 400);
  j = await r.json();
  assert.match(j.erro, /geometria invalida/);

  // campos invalidos
  r = await req('POST', '/api/zonas', { auth: true, body: { rotulo: '' } });
  assert.equal(r.status, 400);
  r = await req('POST', '/api/zonas', { auth: true, body: { rotulo: 'Z', cor: 'azul' } });
  assert.equal(r.status, 400);

  // limites de campos
  r = await req('POST', '/api/zonas', { auth: true, body: { rotulo: 'a'.repeat(81) } });
  assert.equal(r.status, 400);
  r = await req('POST', '/api/zonas', { auth: true, body: { rotulo: 'ok', ruas: new Array(501).fill('r') } });
  assert.equal(r.status, 400);

  // metodo nao permitido
  r = await req('PATCH', '/api/zonas');
  assert.equal(r.status, 405);

  // importacao em lote (substitui tudo)
  r = await req('POST', '/api/zonas/importar', { auth: true, body: { zonas: [{ rotulo: 'X' }, { rotulo: 'Y' }] } });
  assert.equal(r.status, 200);
  j = await r.json();
  assert.ok(Array.isArray(j) && j.length === 2);

  // lista via GET
  r = await req('GET', '/api/zonas');
  j = await r.json();
  assert.equal(j.length, 2);

  // arquivos estaticos: permitidos e bloqueados
  r = await fetch(base + '/index.html');
  assert.equal(r.status, 200);
  r = await fetch(base + '/');
  assert.equal(r.status, 200); // raiz serve a tela de login
  r = await fetch(base + '/tela_login.html');
  assert.equal(r.status, 200);
  r = await fetch(base + '/Logo-Horizontal.png');
  assert.equal(r.status, 200); // logo usada na tela de login
  r = await fetch(base + '/README.md');
  assert.equal(r.status, 404);
  r = await fetch(base + '/data/zonas.json');
  assert.equal(r.status, 404);
  r = await fetch(base + '/server.js');
  assert.equal(r.status, 404);

  // /admin.html sem login -> redireciona (302) para a tela de login
  r = await fetch(base + '/admin.html', { redirect: 'manual' });
  assert.equal(r.status, 302);
  assert.equal(r.headers.get('location'), '/');

  // /api/auth com credenciais invalidas -> 401
  r = await req('POST', '/api/auth', { body: { usuario: 'errado', senha: 'x' } });
  assert.equal(r.status, 401);
  // /api/auth com SEFIN/admin -> 200 e libera o acesso ao admin
  r = await req('POST', '/api/auth', { body: { usuario: process.env.AUTH_USER, senha: process.env.AUTH_PASS } });
  assert.equal(r.status, 200);
  r = await fetch(base + '/admin.html');
  assert.equal(r.status, 200);

  // backup: ao salvar (criacao da zona acima), deve existir copia timestampada em data/backups
  const dirDados = path.dirname(process.env.DATA_FILE);
  const arquivosBackup = fs.readdirSync(path.join(dirDados, 'backups')).filter(f => /^zonas-.*\.json$/.test(f));
  assert.ok(arquivosBackup.length >= 1, 'esperava pelo menos um backup');

  // validacao na carga: arquivo invalido -> copia preservada, carregar retorna []
  fs.writeFileSync(process.env.DATA_FILE, '{ isso nao e json');
  const arrInvalid = mod.carregar();
  assert.equal(arrInvalid.length, 0);
  const copiasInvalidas = fs.readdirSync(dirDados).filter(f => /^zonas\.invalid-.*\.json$/.test(f));
  assert.ok(copiasInvalidas.length >= 1, 'esperava copia do arquivo invalido');
  server.close();
  console.log('server.test.js: todos os testes passaram.');
})().catch((e) => { console.error(e); process.exit(1); });
