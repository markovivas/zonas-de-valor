# -*- coding: utf-8 -*-
"""
Fase 2 (sistema de 3 camadas): extrai a Camada 02 ("ponte") do imagem.pdf.

Saida:
  camada02.geojson          linhas coloridas + numeros circulados, lon/lat
  camada02-amostra.geojson  recorte da area central/Zona 07 (validacao)

Metodo:
- Linhas: paths de traco (type 's') coloridos com bbox >= 6 pt, fora da
  tabela. Pretos ficam de fora (letras dos nomes de rua e tracejado central
  sao fragmentos pretos < 12 pt); contornos preenchidos (letras) tambem.
- Circulos: paths 'fs' brancos (180), casados ao span numerico mais proximo.
- Numeros: spans de texto 1..20 casados aos circulos (centro do circulo).
Conversao: coords crus do PDF -> rotacao da pagina (display)
  -> pixels do PNG antigo (4493x3179) -> EPSG:3857 (transformacao.json)
  -> lon/lat. Simplificacao de 1,5 m (EPSG:3857) por linha.

Uso: python extrair_camada02.py   (requer PyMuPDF, Shapely, numpy no venv)
"""
import json
import math
import os

import pymupdf
from shapely.geometry import LineString

BASE = os.path.dirname(os.path.abspath(__file__))
PDF = os.path.join(BASE, "imagem.pdf")
TRANSF = os.path.join(BASE, "transformacao.json")
OUT_FULL = os.path.join(BASE, "camada02.geojson")
OUT_AMOSTRA = os.path.join(BASE, "camada02-amostra.geojson")

OLD_W, OLD_H = 4493, 3179
DISP_W, DISP_H = 3370.0, 2384.0
MIN_BBOX_PT = 6.0
TOL_M = 1.5
AMOSTRA_OLD = (1800, 900, 3400, 2100)  # x0, yTop0, x1, yTop1 (pixels antigos)
R_TERRA = 6378137.0


def carregar_matriz():
    d = json.load(open(TRANSF, encoding="utf-8"))
    m = d["pixel_antigo_para_3857"]
    return (m["a"], m["b"], m["c"], m["d"], m["e"], m["f"])


MAT = carregar_matriz()


def para_lonlat(px_old):
    x, ytop = px_old
    a, b, c, d, e, f = MAT
    X = a * x + b * ytop + c
    Y = d * x + e * ytop + f
    lon = math.degrees(X / R_TERRA)
    lat = math.degrees(2 * math.atan(math.exp(Y / R_TERRA)) - math.pi / 2)
    return [round(lon, 6), round(lat, 6)]


class Conversor:
    def __init__(self, page):
        self.rot = page.rotation_matrix

    def oldpx(self, p):
        q = p * self.rot                       # coords crus -> display (pt)
        return (q.x * OLD_W / DISP_W, q.y * OLD_H / DISP_H)  # -> pixels antigos

    def lonlat(self, p):
        return para_lonlat(self.oldpx(p))


def pontos_do_item(item):
    """Pontos amostrados (coords crus) de um item de path do PyMuPDF."""
    op = item[0]
    if op == "l":
        return [item[1], item[2]]
    if op == "c":
        p0, p1, p2, p3 = item[1], item[2], item[3], item[4]
        pts = []
        for i in range(0, 9):
            t = i / 8.0
            mt = 1 - t
            x = mt**3 * p0.x + 3 * mt * mt * t * p1.x + 3 * mt * t * t * p2.x + t**3 * p3.x
            y = mt**3 * p0.y + 3 * mt * mt * t * p1.y + 3 * mt * t * t * p2.y + t**3 * p3.y
            pts.append(pymupdf.Point(x, y))
        return pts
    if op == "re":
        r = item[1]
        return [pymupdf.Point(r.x0, r.y0), pymupdf.Point(r.x1, r.y0),
                pymupdf.Point(r.x1, r.y1), pymupdf.Point(r.x0, r.y1)]
    if op == "qu":
        q = item[1]
        return [q.ul, q.ur, q.lr, q.ll]
    return []


def subpaths(desenho):
    """Quebra os items em subpaths continuos (listas de pontos crus)."""
    subs, atual = [], []
    for item in desenho["items"]:
        pts = pontos_do_item(item)
        if not pts:
            continue
        if atual:
            ultimo = atual[-1]
            if math.hypot(pts[0].x - ultimo.x, pts[0].y - ultimo.y) > 0.01:
                subs.append(atual)
                atual = []
            else:
                pts = pts[1:]
        atual.extend(pts)
    if atual:
        subs.append(atual)
    return subs


def na_tabela(oldpx_list):
    return all(x < 450 and y > 1850 for x, y in oldpx_list)


def hex_cor(rgb):
    return "#" + "".join("%02x" % round(max(0.0, min(1.0, c)) * 255) for c in rgb)


def main():
    doc = pymupdf.open(PDF)
    page = doc[0]
    conv = Conversor(page)
    drawings = page.get_drawings()

    # Numeros (spans) para casar com os circulos
    spans_num = []
    dtext = page.get_text("dict")
    for block in dtext["blocks"]:
        if block.get("type") != 0:
            continue
        for line in block["lines"]:
            txt = "".join(s["text"] for s in line["spans"]).strip()
            if txt.isdigit() and 1 <= len(txt) <= 2 and 1 <= int(txt) <= 20:
                x0, y0, x1, y1 = line["bbox"]
                spans_num.append((int(txt), pymupdf.Point((x0 + x1) / 2, (y0 + y1) / 2)))

    linhas_por_cor = {}
    circulos = []
    stats = {"paths_stroke": 0, "linhas_mantidas": 0, "subpaths": 0}

    for d in drawings:
        if d.get("type") == "s":
            stats["paths_stroke"] += 1
            cor = d.get("color")
            if not cor or cor == (0.0, 0.0, 0.0) or cor == (1.0, 1.0, 1.0):
                continue
            r = d["rect"]
            if max(r.width, r.height) < MIN_BBOX_PT:
                continue
            subs_old = []
            for sub in subpaths(d):
                if len(sub) < 2:
                    continue
                olds = [conv.oldpx(p) for p in sub]
                if na_tabela(olds):
                    continue
                subs_old.append(sub)
            for sub in subs_old:
                # Simplifica em metros (EPSG:3857) e depois lon/lat
                pts3857 = []
                for p in sub:
                    ox, oy = conv.oldpx(p)
                    a, b, c, dd, e, f = MAT
                    pts3857.append((a * ox + b * oy + c, dd * ox + e * oy + f))
                line = LineString(pts3857)
                if line.is_empty:
                    continue
                simp = line.simplify(TOL_M, preserve_topology=False)
                coords = [para_lonlat(conv.oldpx(p)) for p in sub]
                if simp.geom_type == "LineString" and len(simp.coords) >= 2:
                    coords = []
                    for X, Y in simp.coords:
                        lon = math.degrees(X / R_TERRA)
                        lat = math.degrees(2 * math.atan(math.exp(Y / R_TERRA)) - math.pi / 2)
                        coords.append([round(lon, 6), round(lat, 6)])
                coords = [c for i, c in enumerate(coords) if i == 0 or c != coords[i - 1]]
                if len(coords) >= 2:
                    linhas_por_cor.setdefault(hex_cor(cor), []).append(coords)
                    stats["subpaths"] += 1
            if subs_old:
                stats["linhas_mantidas"] += 1
        elif d.get("type") == "fs":
            subs = subpaths(d)
            if not subs:
                continue
            r = d["rect"]
            centro = pymupdf.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
            numero = None
            melhor = 1e18
            for nz, pc in spans_num:
                dist = math.hypot(pc.x - centro.x, pc.y - centro.y)
                if dist < melhor:
                    melhor, numero = dist, nz
            anel = [conv.lonlat(p) for p in subs[0]]
            if anel and anel[0] != anel[-1]:
                anel.append(anel[0])
            if len(anel) >= 4:
                circulos.append({
                    "anel": anel,
                    "centro_lonlat": conv.lonlat(centro),
                    "numero": numero,
                })

    features = []
    for cor, linhas in sorted(linhas_por_cor.items()):
        features.append({
            "type": "Feature",
            "properties": {"tipo": "linha", "cor": cor},
            "geometry": {"type": "MultiLineString", "coordinates": linhas},
        })
    for c in circulos:
        features.append({
            "type": "Feature",
            "properties": {"tipo": "circulo", "numero": c["numero"]},
            "geometry": {"type": "LineString", "coordinates": c["anel"]},
        })
        features.append({
            "type": "Feature",
            "properties": {"tipo": "numero", "numero": c["numero"]},
            "geometry": {"type": "Point", "coordinates": c["centro_lonlat"]},
        })

    fc = {"type": "FeatureCollection", "name": "camada02", "features": features}
    with open(OUT_FULL, "w", encoding="utf-8") as f:
        json.dump(fc, f, separators=(",", ":"), ensure_ascii=False)

    # Amostra: filtra por bbox lon/lat da area antiga
    x0, y0, x1, y1 = AMOSTRA_OLD
    cantos = [para_lonlat((x0, y0)), para_lonlat((x1, y0)), para_lonlat((x1, y1)), para_lonlat((x0, y1))]
    lo_min = min(c[0] for c in cantos); lo_max = max(c[0] for c in cantos)
    la_min = min(c[1] for c in cantos); la_max = max(c[1] for c in cantos)

    def dentro(coords):
        return any(lo_min <= c[0] <= lo_max and la_min <= c[1] <= la_max for c in coords)

    amostra = []
    for feat in features:
        g = feat["geometry"]
        if g["type"] == "Point":
            if dentro([g["coordinates"]]):
                amostra.append(feat)
        else:
            partes = g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]
            sel = [p for p in partes if dentro(p)]
            if sel:
                nf = {"type": "Feature", "properties": feat["properties"],
                      "geometry": {"type": g["type"], "coordinates": sel if g["type"] == "MultiLineString" else sel[0]}}
                amostra.append(nf)
    with open(OUT_AMOSTRA, "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "name": "camada02-amostra", "features": amostra},
                  f, separators=(",", ":"), ensure_ascii=False)

    print("stats:", stats)
    print("cores de linha:", {k: len(v) for k, v in sorted(linhas_por_cor.items())})
    print("circulos:", len(circulos))
    print(f"saida completa: {os.path.getsize(OUT_FULL)/1e6:.2f} MB ({len(features)} feicoes)")
    print(f"amostra: {os.path.getsize(OUT_AMOSTRA)/1e6:.2f} MB ({len(amostra)} feicoes)")


if __name__ == "__main__":
    main()
