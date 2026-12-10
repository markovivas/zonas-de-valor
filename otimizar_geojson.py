# -*- coding: utf-8 -*-
"""
Otimiza geojosn.geojson (raster vetorizado pelo QGIS: celulas EPSG:3857 por pixel)
para uso neste sistema (Leaflet em pixels da imagem 4493x3179):

1. Ajusta a afinidade FONTE->MAPA (EPSG:3857) a partir dos GCPs de
   imagem.pdf.points (minimos quadrados) e inverte: MAPA->FONTE.
2. Le o GeoJSON em fluxo, descobre a grade (passo das celulas) e os limites.
3. Funde celulas adjacentes de mesmo DN em retangulos maximos
   (runs horizontais + merge vertical) e descarta o fundo branco (DN > 249).
4. Converte os cantos dos retangulos para pixels do sistema usando os limites
   da fonte derivados dos limites do proprio GeoJSON.
5. Escreve geojosn-otimizado.geojson compacto (propriedade DN, 1 casa decimal).

Uso: python otimizar_geojson.py
Requer: numpy (pip install numpy)
"""
import json
import os

import numpy as np

BASE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(BASE, "geojosn.geojson")
GCP = os.path.join(BASE, "imagem.pdf.points")
OUT = os.path.join(BASE, "geojosn-otimizado.geojson")
OLD_W, OLD_H = 4493, 3179
DN_MAX = 249  # descarta fundo branco e halos quase brancos de anti-aliasing


def carregar_gcp():
    src, dst = [], []
    with open(GCP, encoding="utf-8", errors="replace") as f:
        linhas = f.readlines()
    for lin in linhas[2:]:
        p = lin.strip().split(",")
        if len(p) < 5:
            continue
        mapx, mapy, srcx, srcy, en = float(p[0]), float(p[1]), float(p[2]), float(p[3]), int(float(p[4]))
        if en == 1:
            src.append([srcx, srcy, 1.0])
            dst.append([mapx, mapy])
    return np.array(src), np.array(dst)


def main():
    # 1) Afinidade fonte -> mapa e inversa
    S, M = carregar_gcp()
    coef, *_ = np.linalg.lstsq(S, M, rcond=None)  # mapa = S @ coef
    resid = np.linalg.norm(S @ coef - M, axis=1)
    print("GCPs:", len(S), "| residuos (m):", [round(float(r), 2) for r in resid])
    A = np.eye(3)
    A[:2, :] = coef.T
    Ainv = np.linalg.inv(A)

    def para_fonte(xy):
        v = Ainv @ np.array([xy[0], xy[1], 1.0])
        return v[0], v[1]

    # 2) Leitura em fluxo: celulas (DN, minX, minY) + limites globais
    celulas = []
    minx = miny = float("inf")
    maxx = maxy = float("-inf")
    passo = None
    with open(SRC, encoding="utf-8") as f:
        for linha in f:
            linha = linha.strip().rstrip(",")
            if not linha.startswith('{"type":"Feature"'):
                continue
            feat = json.loads(linha)
            dn = feat["properties"].get("DN")
            ring = feat["geometry"]["coordinates"][0]
            xs = [c[0] for c in ring]
            ys = [c[1] for c in ring]
            cx0, cx1, cy0, cy1 = min(xs), max(xs), min(ys), max(ys)
            if passo is None:
                passo = cx1 - cx0
            celulas.append((dn, cx0, cy0))
            minx = min(minx, cx0); maxx = max(maxx, cx1)
            miny = min(miny, cy0); maxy = max(maxy, cy1)
    print(f"celulas: {len(celulas)} | passo: {passo:.4f} m | limites 3857: "
          f"larg={maxx-minx:.1f} alt={maxy-miny:.1f}")

    # Limites na fonte (para normalizar fonte -> pixels do sistema)
    cantos_src = [para_fonte(c) for c in [(minx, miny), (minx, maxy), (maxx, miny), (maxx, maxy)]]
    src_minx = min(c[0] for c in cantos_src); src_maxx = max(c[0] for c in cantos_src)
    src_miny = min(c[1] for c in cantos_src); src_maxy = max(c[1] for c in cantos_src)
    print(f"limites fonte: x [{src_minx:.1f}, {src_maxx:.1f}] y [{src_miny:.1f}, {src_maxy:.1f}]")

    def para_sistema(xy):
        sx, sy = para_fonte(xy)
        # Fonte: x cresce para leste; y cresce para norte (sul = menor) — ver GCPs.
        ox = (sx - src_minx) / (src_maxx - src_minx) * OLD_W
        oy = (src_maxy - sy) / (src_maxy - src_miny) * OLD_H
        return [round(float(ox), 1), round(float(oy), 1)]

    # 3) Grade -> runs por linha (topo) por DN; merge vertical de runs iguais
    grade = {}
    for dn, cx0, cy0 in celulas:
        if dn is None or dn > DN_MAX:
            continue
        col = round((cx0 - minx) / passo)
        row = round((maxy - cy0) / passo) - 1  # 0 = linha do topo; célula ocupa [row, row+1)
        grade.setdefault(dn, {}).setdefault(row, []).append(col)
    del celulas

    retangulos = []  # (dn, col0, col1_exclusivo, row0, row1_exclusivo)
    for dn, linhas in grade.items():
        ativos = {}  # (c0, c1) -> row0
        for row in sorted(linhas):
            cols = sorted(linhas[row])
            runs = []
            ini = ant = cols[0]
            for c in cols[1:]:
                if c == ant + 1:
                    ant = c
                else:
                    runs.append((ini, ant + 1)); ini = ant = c
            runs.append((ini, ant + 1))
            for chave in list(ativos):
                if chave not in runs:
                    retangulos.append((dn, chave[0], chave[1], ativos.pop(chave), row))
            for r in runs:
                if r not in ativos:
                    ativos[r] = row
        ultimo = max(linhas) + 1
        for chave, r0 in ativos.items():
            retangulos.append((dn, chave[0], chave[1], r0, ultimo))
    print(f"retangulos fundidos (DN<={DN_MAX}): {len(retangulos)}")

    # 4) Escrita compacta ja em pixels do sistema
    n = 0
    with open(OUT, "w", encoding="utf-8") as out:
        out.write('{"type":"FeatureCollection","features":[')
        for dn, c0, c1, r0, r1 in retangulos:
            x0 = minx + c0 * passo
            x1 = minx + c1 * passo
            ytop = maxy - r0 * passo
            ybot = maxy - r1 * passo
            pts = [para_sistema(p) for p in [(x0, ybot), (x1, ybot), (x1, ytop), (x0, ytop)]]
            pts.append(pts[0][:])
            f = {"type": "Feature", "properties": {"DN": dn},
                 "geometry": {"type": "Polygon", "coordinates": [pts]}}
            if n:
                out.write(",")
            out.write(json.dumps(f, separators=(",", ":")))
            n += 1
        out.write("]}")
    tam = os.path.getsize(OUT) / 1e6
    tam0 = os.path.getsize(SRC) / 1e6
    print(f"saida: {OUT} ({n} feicoes, {tam:.2f} MB) | entrada: {tam0:.1f} MB")


if __name__ == "__main__":
    main()
