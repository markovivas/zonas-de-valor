# -*- coding: utf-8 -*-
"""
Teste da opcao 2 (alinhar melhor com a planta): compara transformacoes
pixels antigos (4493x3179) -> EPSG:3857 quanto ao alinhamento com o OSM.

Candidatos:
  atual      matriz da Fase 1 (transformacao.json)
  afim_refit afim refeita nos inliers ORB (PNG <-> TIF)
  afim_gcp   afim dos 4 GCPs do QGIS (imagem.pdf.points)
  tps        Thin Plate Spline sobre controles amostrados dos inliers

Metricas:
  1) residuo em holdout (20% dos inliers nao usados no ajuste)
  2) distancia das linhas da camada02 transformadas ate a rua OSM mais
     proxima (ruas-osm.geojson), em metros (mediana/p90/mean)

Saida: refino_transformacao.json (metricas + parametros do melhor candidato)
Requer: opencv-python, numpy, shapely
"""
import json
import math
import os
import random

import cv2
import numpy as np
from shapely.geometry import LineString, MultiLineString, Point
from shapely.strtree import STRtree

BASE = os.path.dirname(os.path.abspath(__file__))
R = 6378137.0
random.seed(42)
np.random.seed(42)


def lonlat_para_3857(lon, lat):
    return (R * math.radians(lon), R * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)))


def para_lonlat(X, Y):
    return [round(math.degrees(X / R), 6),
            round(math.degrees(2 * math.atan(math.exp(Y / R)) - math.pi / 2), 6)]


# ---------- correspondencias ORB (PNG antigo -> TIF -> EPSG:3857) ----------
def correspondencias_orb():
    transf = json.load(open(os.path.join(BASE, "transformacao.json"), encoding="utf-8"))
    ext = transf["registro"]["extensao_tif_3857"]
    escala = transf["registro"]["escala_m_por_px_tif"]
    img_old = cv2.imread(os.path.join(BASE, "imagem.png"), cv2.IMREAD_GRAYSCALE)
    img_tif = cv2.imread(os.path.join(BASE, "imagem_modificado.tif"), cv2.IMREAD_GRAYSCALE)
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
    src_i = src[inl.ravel() == 1].astype(float)
    dst_i = dst[inl.ravel() == 1].astype(float)
    map_pts = np.column_stack([ext["minx"] + dst_i[:, 0] * escala,
                               ext["maxy"] - dst_i[:, 1] * escala])
    return src_i, map_pts, transf


def ajuste_afim(S, D):
    A = np.column_stack([S, np.ones(len(S))])
    coef, *_ = np.linalg.lstsq(A, D, rcond=None)  # 3x2: [a,d],[b,e],[c,f] por linhas
    return coef


def pred_afim(coef, S):
    return np.column_stack([S, np.ones(len(S))]) @ coef


def stats_residuo(pred, real):
    d = np.linalg.norm(pred - real, axis=1)
    return {"media_m": round(float(d.mean()), 2), "mediana_m": round(float(np.median(d)), 2),
            "p90_m": round(float(np.percentile(d, 90)), 2)}


# ---------- TPS ----------
def k_tps(r):
    r = np.asarray(r, dtype=float)
    out = np.zeros_like(r)
    nz = r > 0
    out[nz] = r[nz] ** 2 * np.log(r[nz])
    return out


class TPS:
    def __init__(self, ctr, vals, lam):
        self.ctr = ctr
        n = len(ctr)
        diff = ctr[:, None, :] - ctr[None, :, :]
        K = k_tps(np.linalg.norm(diff, axis=2))
        P = np.column_stack([ctr, np.ones(n)])
        A = np.block([[K + lam * np.eye(n), P], [P.T, np.zeros((3, 3))]])
        rhs = np.vstack([vals, np.zeros((3, 2))])
        self.sol = np.linalg.solve(A, rhs)
        self.w = self.sol[:n]
        self.aff = self.sol[n:]

    def predict(self, pts):
        diff = pts[:, None, :] - self.ctr[None, :, :]
        K = k_tps(np.linalg.norm(diff, axis=2))
        P = np.column_stack([pts, np.ones(len(pts))])
        return K @ self.w + P @ self.aff


def subamostrar_controles(S, D, celula=350):
    buckets = {}
    for i, (x, y) in enumerate(S):
        chave = (int(x // celula), int(y // celula))
        buckets.setdefault(chave, []).append(i)
    idx = []
    for chave, itens in buckets.items():
        cx, cy = (chave[0] + 0.5) * celula, (chave[1] + 0.5) * celula
        idx.append(min(itens, key=lambda i: (S[i][0] - cx) ** 2 + (S[i][1] - cy) ** 2))
    return S[idx], D[idx]


def main():
    S, D, transf = correspondencias_orb()
    print(f"inliers ORB: {len(S)}")

    # GCPs: pontos-fonte (hipotese rotacao 150 DPI) -> oldpx; mapa -> 3857
    gcp_src, gcp_dst = [], []
    with open(os.path.join(BASE, "imagem.pdf.points"), encoding="utf-8", errors="replace") as f:
        linhas_img = f.readlines()
    for lin in linhas_img[2:]:
        p = lin.strip().split(",")
        if len(p) < 5 or int(float(p[4])) != 1:
            continue
        gcp_src.append([float(p[2]) * 4493 / 7021.0, -float(p[3]) * 3179 / 4967.0])
        gcp_dst.append([float(p[0]), float(p[1])])
    gcp_src = np.array(gcp_src); gcp_dst = np.array(gcp_dst)

    # holdout 80/20
    idx = np.random.permutation(len(S))
    corte = int(len(S) * 0.8)
    tr, te = idx[:corte], idx[corte:]
    m = transf["pixel_antigo_para_3857"]

    def coef_de_matriz(mm):
        return np.array([[mm["a"], mm["d"]], [mm["b"], mm["e"]], [mm["c"], mm["f"]]])

    cand_holdout = {}
    cand_holdout["atual"] = stats_residuo(pred_afim(coef_de_matriz(m), S[te]), D[te])
    coef_refit = ajuste_afim(S[tr], D[tr])
    cand_holdout["afim_refit"] = stats_residuo(pred_afim(coef_refit, S[te]), D[te])
    coef_gcp = ajuste_afim(gcp_src, gcp_dst)
    cand_holdout["afim_gcp"] = stats_residuo(pred_afim(coef_gcp, S[te]), D[te])

    ctr, vals = subamostrar_controles(S[tr], D[tr])
    print(f"controles TPS (grade 350px): {len(ctr)}")
    melhor_tps = None
    for lam in (1e3, 1e5, 1e7):
        tps = TPS(ctr, vals, lam)
        st = stats_residuo(tps.predict(S[te]), D[te])
        cand_holdout[f"tps_lam{lam:g}"] = st
        if melhor_tps is None or st["mediana_m"] < melhor_tps[1]["mediana_m"]:
            melhor_tps = (lam, st, tps)
    lam_best, _, _ = melhor_tps
    print("holdout (residuos m):", json.dumps(cand_holdout, ensure_ascii=False))

    # Ajustes finais com todos os inliers (exceto TPS: mantem controles do treino? refaz com todos)
    coef_refit_all = ajuste_afim(S, D)
    ctr_all, vals_all = subamostrar_controles(S, D)
    tps_all = TPS(ctr_all, vals_all, lam_best)
    print(f"TPS final: {len(ctr_all)} controles, lambda={lam_best:g}")

    modelos = {
        "atual": lambda P: pred_afim(coef_de_matriz(m), P),
        "afim_refit": lambda P: pred_afim(coef_refit_all, P),
        "afim_gcp": lambda P: pred_afim(coef_gcp, P),
        "tps": lambda P: tps_all.predict(P),
    }

    # ---------- metrica OSM: distancia camada02 -> rua OSM mais proxima ----------
    ruas = json.load(open(os.path.join(BASE, "ruas-osm.geojson"), encoding="utf-8"))
    linhas_osm = []
    for f in ruas["features"]:
        g = f["geometry"]
        partes = g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]
        for parte in partes:
            pts = [lonlat_para_3857(c[0], c[1]) for c in parte]
            if len(pts) >= 2:
                linhas_osm.append(LineString(pts))
    tree = STRtree(linhas_osm)
    print("linhas OSM:", len(linhas_osm))

    inv = transf["epsg3857_para_pixel_antigo"]
    camada = json.load(open(os.path.join(BASE, "camada02.geojson"), encoding="utf-8"))
    amostras_old = []
    for f in camada["features"]:
        if f["properties"].get("tipo") != "linha":
            continue
        for parte in f["geometry"]["coordinates"]:
            for i, (lon, lat) in enumerate(parte):
                if i % 4:
                    continue
                X, Y = lonlat_para_3857(lon, lat)
                amostras_old.append([inv["a"] * X + inv["b"] * Y + inv["c"],
                                     inv["d"] * X + inv["e"] * Y + inv["f"]])
    amostras_old = np.array(amostras_old)
    print("pontos amostrados da camada02:", len(amostras_old))

    dists = {}
    for nome, fn in modelos.items():
        P = fn(amostras_old)
        ds = []
        for xy in P:
            near = tree.nearest(Point(xy))
            if isinstance(near, np.ndarray):
                near = linhas_osm[int(near.flat[0])]
            elif isinstance(near, (int, np.integer)):
                near = linhas_osm[int(near)]
            ds.append(Point(xy).distance(near))
        dists[nome] = np.array(ds)
    base = dists["atual"] < 50  # subconjunto justo: perto de alguma rua OSM
    metrica = {}
    for nome, ds in dists.items():
        sel = ds[base]
        metrica[nome] = {
            "n": int(base.sum()),
            "media_m": round(float(sel.mean()), 2),
            "mediana_m": round(float(np.median(sel)), 2),
            "p90_m": round(float(np.percentile(sel, 90)), 2),
        }
    print("distancia a rua OSM (m, subconjunto <50m pela atual):", json.dumps(metrica, ensure_ascii=False))

    saida = {
        "holdout_residuos_m": cand_holdout,
        "distancia_osm_m": metrica,
        "afim_refit_coef": coef_refit_all.tolist(),
        "afim_gcp_coef": coef_gcp.tolist(),
        "tps": {
            "lambda": lam_best,
            "controles_oldpx": [[round(float(x), 1), round(float(y), 1)] for x, y in ctr_all],
            "pesos": [[round(float(v), 6) for v in row] for row in tps_all.w],
            "afim": [[round(float(v), 6) for v in row] for row in tps_all.aff],
        },
    }
    with open(os.path.join(BASE, "refino_transformacao.json"), "w", encoding="utf-8") as f:
        json.dump(saida, f, indent=1, ensure_ascii=False)
    print("escrito: refino_transformacao.json")


if __name__ == "__main__":
    main()
