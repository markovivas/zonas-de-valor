// Testes da validacao geometrica: rodar com `node validacao.test.js`
const assert = require('node:assert/strict');
const VG = require('./validacao.js');

let passaram = 0;
function ok(nome, fn) { fn(); passaram++; console.log('ok -', nome); }

// Quadrado simples: valido, area 10000
const quadrado = [[0, 0], [100, 0], [100, 100], [0, 100]];
ok('anel simples valido', () => {
  assert.equal(VG.validarAnel(quadrado, 'anel'), null);
  assert.equal(VG.areaRing(quadrado), 10000);
});

// Limpeza de duplicados consecutivos (inclusive fechamento)
ok('remove duplicados consecutivos', () => {
  const limpo = VG.removerDuplicadosConsecutivos([[0, 0], [0, 0], [10, 0], [10, 10], [0, 10], [0, 0]]);
  assert.deepEqual(limpo, [[0, 0], [10, 0], [10, 10], [0, 10]]);
});

// Gravata (bowtie): auto-interseccao
ok('bowtie rejeitado', () => {
  const erro = VG.validarAnel([[0, 0], [100, 100], [100, 0], [0, 100]], 'anel');
  assert.match(erro, /auto-intersecta/);
});

// Colineares: area zero
ok('area zero rejeitada', () => {
  assert.match(VG.validarAnel([[0, 0], [50, 0], [100, 0]], 'anel'), /área zero/);
});

// Menos de 3 vertices
ok('menos de 3 vertices rejeitado', () => {
  assert.match(VG.validarAnel([[0, 0], [10, 10]], 'anel'), /menos de 3/);
});

// Vertice repetido nao consecutivo
ok('vertice repetido rejeitado', () => {
  assert.match(VG.validarAnel([[0, 0], [100, 0], [100, 100], [0, 0], [0, 100]], 'anel'), /duplicado|repetido/);
});

// Geometria completa valida: externo com furo dentro
ok('geometria com furo valido', () => {
  const r = VG.validarGeometria([{
    externo: quadrado,
    buracos: [[[25, 25], [75, 25], [75, 75], [25, 75]]]
  }]);
  assert.equal(r.ok, true);
});

// Furo fora do externo
ok('furo fora rejeitado', () => {
  const r = VG.validarGeometria([{
    externo: quadrado,
    buracos: [[[150, 150], [200, 150], [200, 200], [150, 200]]]
  }]);
  assert.equal(r.ok, false);
  assert.match(r.erro, /fora da área/);
});

// Furo cruzando a borda externa
ok('furo cruzando borda rejeitado', () => {
  const r = VG.validarGeometria([{
    externo: quadrado,
    buracos: [[[50, 50], [150, 50], [150, 150], [50, 150]]]
  }]);
  assert.equal(r.ok, false);
});

// Duas areas que se cruzam
ok('areas cruzadas rejeitadas', () => {
  const r = VG.validarGeometria([
    { externo: quadrado, buracos: [] },
    { externo: [[50, 50], [150, 50], [150, 150], [50, 150]], buracos: [] }
  ]);
  assert.equal(r.ok, false);
  assert.match(r.erro, /se cruzam/);
});

// Duas areas separadas validas (multi-area)
ok('multi-area valida', () => {
  const r = VG.validarGeometria([
    { externo: quadrado, buracos: [] },
    { externo: [[200, 0], [300, 0], [300, 100], [200, 100]], buracos: [] }
  ]);
  assert.equal(r.ok, true);
});

console.log(`\n${passaram} testes passaram.`);
