// Validacao geometrica de poligonos em pixels [[x, yTop], ...].
// Modulo puro, compartilhado entre admin.html (navegador) e server.js (Node).
(function (root, factory) {
  if (typeof module !== 'undefined' && module.exports) module.exports = factory();
  else root.ValidacaoGeometria = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  function removerDuplicadosConsecutivos(pts) {
    var out = [];
    (pts || []).forEach(function (p) {
      var q = [p[0], p[1]];
      var ult = out[out.length - 1];
      if (!ult || ult[0] !== q[0] || ult[1] !== q[1]) out.push(q);
    });
    if (out.length > 1) {
      var f = out[0], l = out[out.length - 1];
      if (f[0] === l[0] && f[1] === l[1]) out.pop(); // ultimo == primeiro (ciclo)
    }
    return out;
  }

  function areaRing(pts) {
    var a = 0;
    for (var i = 0; i < pts.length; i++) {
      var p = pts[i], q = pts[(i + 1) % pts.length];
      a += p[0] * q[1] - q[0] * p[1];
    }
    return Math.abs(a / 2);
  }

  function sinal(a, b, c) {
    var v = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
    return v > 0 ? 1 : (v < 0 ? -1 : 0);
  }
  function sobreSegmento(a, b, c) { // b sobre o segmento a-c (colinear)
    return b[0] >= Math.min(a[0], c[0]) && b[0] <= Math.max(a[0], c[0])
      && b[1] >= Math.min(a[1], c[1]) && b[1] <= Math.max(a[1], c[1]);
  }
  function segmentosSeCruzam(p1, p2, p3, p4) {
    var o1 = sinal(p1, p2, p3), o2 = sinal(p1, p2, p4);
    var o3 = sinal(p3, p4, p1), o4 = sinal(p3, p4, p2);
    if (o1 !== o2 && o3 !== o4) return true; // cruzamento proprio ou toque em extremidade
    if (o1 === 0 && sobreSegmento(p1, p3, p2)) return true;
    if (o2 === 0 && sobreSegmento(p1, p4, p2)) return true;
    if (o3 === 0 && sobreSegmento(p3, p1, p4)) return true;
    if (o4 === 0 && sobreSegmento(p3, p2, p4)) return true;
    return false;
  }

  function validarAnel(pts, rotulo) {
    rotulo = rotulo || 'anel';
    var n = (pts || []).length;
    if (n < 3) return rotulo + ': menos de 3 vértices.';
    var vistos = {};
    for (var i = 0; i < n; i++) {
      var p = pts[i], q = pts[(i + 1) % n];
      if (p[0] === q[0] && p[1] === q[1]) return rotulo + ': vértice duplicado consecutivo.';
      var chave = p[0] + ',' + p[1];
      if (vistos[chave]) return rotulo + ': vértice repetido.';
      vistos[chave] = true;
    }
    for (var a = 0; a < n; a++) {
      var a1 = pts[a], a2 = pts[(a + 1) % n];
      for (var b = a + 1; b < n; b++) {
        if (b === a + 1) continue;                    // segmentos adjacentes
        if (a === 0 && b === n - 1) continue;          // primeiro e ultimo se tocam no fecho
        var b1 = pts[b], b2 = pts[(b + 1) % n];
        if (segmentosSeCruzam(a1, a2, b1, b2)) return rotulo + ': polígono se auto-intersecta.';
      }
    }
    // Area por ultimo: bowties tem area com sinal zero, mas ja foram rejeitados acima.
    if (areaRing(pts) === 0) return rotulo + ': área zero (vértices alinhados).';
    return null;
  }

  function pontoDentroDoAnel(pt, anel) {
    var dentro = false;
    for (var i = 0, j = anel.length - 1; i < anel.length; j = i++) {
      var xi = anel[i][0], yi = anel[i][1], xj = anel[j][0], yj = anel[j][1];
      if ((yi > pt[1]) !== (yj > pt[1]) && pt[0] < (xj - xi) * (pt[1] - yi) / (yj - yi) + xi) dentro = !dentro;
    }
    return dentro;
  }

  function aneisSeCruzam(anelA, anelB) {
    for (var i = 0; i < anelA.length; i++) {
      var a1 = anelA[i], a2 = anelA[(i + 1) % anelA.length];
      for (var j = 0; j < anelB.length; j++) {
        var b1 = anelB[j], b2 = anelB[(j + 1) % anelB.length];
        if (segmentosSeCruzam(a1, a2, b1, b2)) return true;
      }
    }
    return false;
  }

  // geo: [{ externo, buracos }] -> limpa duplicados consecutivos e valida tudo.
  function validarGeometria(geo) {
    if (geo == null) return { ok: true, geometria: [] };
    if (!Array.isArray(geo)) return { ok: false, erro: 'geometria deve ser uma lista de áreas.' };
    var limpa = geo.map(function (a) {
      return {
        externo: removerDuplicadosConsecutivos(a && a.externo),
        buracos: ((a && a.buracos) || []).map(removerDuplicadosConsecutivos)
      };
    });
    for (var i = 0; i < limpa.length; i++) {
      var area = limpa[i];
      var rot = 'área ' + (i + 1);
      var erro = validarAnel(area.externo, rot + ' (externo)');
      if (erro) return { ok: false, erro: erro };
      for (var h = 0; h < area.buracos.length; h++) {
        var furo = area.buracos[h];
        erro = validarAnel(furo, rot + ' (furo ' + (h + 1) + ')');
        if (erro) return { ok: false, erro: erro };
        if (aneisSeCruzam(area.externo, furo)) {
          return { ok: false, erro: rot + ' (furo ' + (h + 1) + '): furo cruza a borda externa.' };
        }
        if (!pontoDentroDoAnel(furo[0], area.externo)) {
          return { ok: false, erro: rot + ' (furo ' + (h + 1) + '): furo fora da área.' };
        }
      }
    }
    for (var x = 0; x < limpa.length; x++) {
      for (var y = x + 1; y < limpa.length; y++) {
        if (aneisSeCruzam(limpa[x].externo, limpa[y].externo)) {
          return { ok: false, erro: 'áreas ' + (x + 1) + ' e ' + (y + 1) + ' se cruzam.' };
        }
      }
    }
    return { ok: true, geometria: limpa };
  }

  return {
    removerDuplicadosConsecutivos: removerDuplicadosConsecutivos,
    areaRing: areaRing,
    segmentosSeCruzam: segmentosSeCruzam,
    validarAnel: validarAnel,
    validarGeometria: validarGeometria
  };
});
