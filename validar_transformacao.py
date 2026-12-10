# -*- coding: utf-8 -*-
"""
Fase 1 (sistema de 3 camadas): deriva e valida a transformacao
pixels do sistema (imagem.png 4493x3179, origem superior-esquerda)
   <-> EPSG:3857 (Web Mercator, metros)
   <-> lon/lat.

Metodo (sem chutar coordenadas):
1. Registro de imagem ORB entre imagem.png e imagem_modificado.tif
   (o TIF georreferenciado pelo QGIS) -> afinidade PNG -> TIF (pixels).
2. Extent do TIF em EPSG:3857 a partir dos limites do geojosn.geojson
   (poligonizacao do proprio TIF) + escala do pixel (tag 33550) do TIF.
3. Composicao: PNG -> TIF -> EPSG:3857. Inversa analitica 3x3.
4. Checagens: residuos do registro; GCPs de imagem.pdf.points convertidos
   pela inversa e comparados a hipotese de transposicao (rotacao 270,
   render 150 DPI) dos pontos-fonte; Zona 07 (poligono atual em
   data/zonas.json) transformada para lon/lat e inserida na extensao do TIF.

Saida: transformacao.json (+ relatorio no console)
Requer: opencv-python, numpy  (pip install opencv-python numpy)
"""
import json
import math
import os

import cv2
import numpy as np

BASE = os.path.dirname(os.path.abspath(__file__))
PNG_OLD = os.path.join(BASE, "imagem.png")
TIF = os.path.join(BASE, "imagem_modificado.tif")
GEOJSON = os.path.join(BASE, "geojosn.geojson")
GCP_FILE = os.path.join(BASE, "imagem.pdf.points")
ZONAS_FILE = os.path.join(BASE, "data", "zonas.json")
OUT = os.path.join(BASE, "transformacao.json")

OLD_W, OLD_H = 4493, 3179
R_TERRA = 6378137.0


def lonlat_de_3857(x, y):
    lon = math.degrees(x / R_TERRA)
    lat = math.degrees(2 * math.atan(math.exp(y / R_TERRA)) - math.pi / 2)
    return lon, lat


def registrar(img_old, img_tif):
    """Afinidade oldpx -> tifpx via ORB (pontos em resolucao cheia)."""
    ds = 0.5
    a = cv2.resize(img_old, None, fx=ds, fy=ds, interpolation=cv2.INTER_AREA)
    b = cv2.resize(img_tif, None, fx=ds, fy=ds, interpolation=cv2.INTER_AREA)
    orb = cv2.ORB_create(nfeatures=12000)
    kp_a, des_a = orb.detectAndCompute(a, None)
    kp_b, des_b = orb.detectAndCompute(b, None)
    bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    matches = sorted(bf.match(des_a, des_b), key=lambda m: m.distance)[:2500]
    src = np.float32([kp_a[m.queryIdx].pt for m in matches]) / ds
    dst = np.float32([kp_b[m.trainIdx].pt for m in matches]) / ds
    M, inl = cv2.estimateAffine2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=5)
    if M is None or inl is None or int(inl.sum()) < 20:
        raise SystemExit("registro ORB falhou: inliers insuficientes")
    src_i, dst_i = src[inl.ravel() == 1], dst[inl.ravel() == 1]
    proj = src_i @ M[:, :2].T + M[:, 2]
    resid = np.linalg.norm(proj - dst_i, axis=1)
    print(f"ORB: {len(matches)} matches, {len(src_i)} inliers, "
          f"residuo medio {resid.mean():.2f} px (TIF), p95 {np.percentile(resid, 95):.2f} px")
    return M, int(len(src_i)), float(resid.mean())


def limites_geojson():
    minx = miny = float("inf")
    maxx = maxy = float("-inf")
    with open(GEOJSON, encoding="utf-8") as f:
        for linha in f:
            linha = linha.strip().rstrip(",")
            if not linha.startswith('{"type":"Feature"'):
                continue
            ring = json.loads(linha)["geometry"]["coordinates"][0]
            for x, y in ring:
                if x < minx: minx = x
                if x > maxx: maxx = x
                if y < miny: miny = y
                if y > maxy: maxy = y
    return minx, miny, maxx, maxy


def main():
    img_old = cv2.imread(PNG_OLD, cv2.IMREAD_GRAYSCALE)
    img_tif = cv2.imread(TIF, cv2.IMREAD_GRAYSCALE)
    print("PNG antigo:", img_old.shape, "| TIF:", img_tif.shape)
    M_old_tif, n_inl, resid_px = registrar(img_old, img_tif)

    minx, miny, maxx, maxy = limites_geojson()
    escala = (maxx - minx) / img_tif.shape[1]  # metros por pixel do TIF
    print(f"extensao TIF (via GeoJSON): larg={maxx-minx:.1f} m alt={maxy-miny:.1f} m "
          f"escala={escala:.5f} m/px")

    # PNG -> TIF (3x3) -> EPSG:3857 (x = minx + col*escala ; y = maxy - row*escala)
    A_old_tif = np.eye(3); A_old_tif[:2, :] = M_old_tif
    A_tif_3857 = np.array([[escala, 0, minx], [0, -escala, maxy], [0, 0, 1.0]])
    A = A_tif_3857 @ A_old_tif            # oldpx -> 3857
    Ainv = np.linalg.inv(A)               # 3857 -> oldpx

    def old_para_3857(p):
        v = A @ np.array([p[0], p[1], 1.0])
        return float(v[0]), float(v[1])

    def old_para_lonlat(p):
        return lonlat_de_3857(*old_para_3857(p))

    # Checagem com os GCPs: 3857 -> oldpx pela inversa, comparado a hipotese
    # (fonte = render 150 DPI retrato 4967x7021; rotacao 270 -> x_old=srcX*4493/7021,
    #  yTop_old=-srcY*3179/4967). Distancias em pixels antigos.
    gcp_check = []
    try:
        linhas = open(GCP_FILE, encoding="utf-8", errors="replace").readlines()
        for lin in linhas[2:]:
            p = lin.strip().split(",")
            if len(p) < 5:
                continue
            mx, my, sx, sy = float(p[0]), float(p[1]), float(p[2]), float(p[3])
            v = Ainv @ np.array([mx, my, 1.0])
            hipotese = (sx * OLD_W / 7021.0, -sy * OLD_H / 4967.0)
            dist = math.hypot(v[0] - hipotese[0], v[1] - hipotese[1])
            gcp_check.append({
                "map3857": [round(mx, 1), round(my, 1)],
                "viaInversa_oldpx": [round(float(v[0]), 1), round(float(v[1]), 1)],
                "viaHipoteseHipotese_oldpx": [round(hipotese[0], 1), round(hipotese[1], 1)],
                "distancia_px": round(dist, 1),
            })
    except FileNotFoundError:
        gcp_check = []
    print("checagem GCP (inversa vs hipotese):",
          [g["distancia_px"] for g in gcp_check])

    # Zona 07: todos os vertices (externo da 1a area) -> lon/lat e caixa
    zona07 = None
    try:
        zs = json.load(open(ZONAS_FILE, encoding="utf-8"))
        zona07 = next((z for z in zs if "07" in str(z.get("rotulo", ""))), None)
    except Exception:
        zona07 = None
    zona_info = None
    if zona07:
        pts = zona07["geometria"][0]["externo"]
        lls = [old_para_lonlat(p) for p in pts]
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        zona_info = {
            "rotulo": zona07.get("rotulo"),
            "nVertices": len(pts),
            "centroide_oldpx": [round(cx, 1), round(cy, 1)],
            "centroide_lonlat": [round(v, 6) for v in old_para_lonlat((cx, cy))],
            "bbox_lonlat": {
                "oeste": round(min(v[0] for v in lls), 6), "leste": round(max(v[0] for v in lls), 6),
                "sul": round(min(v[1] for v in lls), 6), "norte": round(max(v[1] for v in lls), 6),
            },
        }
        print("Zona 07 validacao:", json.dumps(zona_info, ensure_ascii=False))

    cantos = {}
    for nome, p in [("NO", (0, 0)), ("NE", (OLD_W, 0)), ("SE", (OLD_W, OLD_H)), ("SO", (0, OLD_H))]:
        lon, lat = old_para_lonlat(p)
        cantos[nome] = [round(lon, 6), round(lat, 6)]

    dados = {
        "descricao": "Afinidade pixels do sistema (imagem.png 4493x3179, origem superior-esquerda) <-> EPSG:3857 (metros). X3857 = a*x + b*yTop + c ; Y3857 = d*x + e*yTop + f",
        "pixel_antigo_para_3857": {
            "a": float(A[0, 0]), "b": float(A[0, 1]), "c": float(A[0, 2]),
            "d": float(A[1, 0]), "e": float(A[1, 1]), "f": float(A[1, 2]),
        },
        "epsg3857_para_pixel_antigo": {
            "a": float(Ainv[0, 0]), "b": float(Ainv[0, 1]), "c": float(Ainv[0, 2]),
            "d": float(Ainv[1, 0]), "e": float(Ainv[1, 1]), "f": float(Ainv[1, 2]),
        },
        "metodo": "Registro ORB imagem.png <-> imagem_modificado.tif (afim, RANSAC), composto com o geotransform do TIF (extensao via limites do geojosn.geojson)",
        "registro": {"inliers": n_inl, "residuo_medio_px_tif": round(resid_px, 2),
                     "escala_m_por_px_tif": float(escala),
                     "extensao_tif_3857": {"minx": minx, "miny": miny, "maxx": maxx, "maxy": maxy}},
        "cantos_da_folha_lonlat": cantos,
        "checagem_gcp": gcp_check,
        "zona07": zona_info,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(dados, f, indent=2, ensure_ascii=False)
    print("escrito:", OUT)


if __name__ == "__main__":
    main()
