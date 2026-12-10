# -*- coding: utf-8 -*-
"""
Fase 5 (sistema de 3 camadas): baixa as ruas nomeadas do OpenStreetMap para a
area da planta (Overpass), simplifica, cruza com as zonas desenhadas
(data/zonas.json, via matriz da Fase 1) e grava ruas-osm.geojson com o
trecho de cada rua recortado por zona quando houver intersecao.

Saida: ruas-osm.geojson (LineString/MultiLineString, lon/lat)
       propriedades: {nome, highway, zona}  (zona = rotulo ou null)

Uso: python extrair_ruas_osm.py   (requer shapely; so biblioteca padrao p/ rede)
"""
import json
import math
import os
import statistics
import urllib.parse
import urllib.request

from shapely.geometry import LineString, MultiLineString, Polygon
from shapely.ops import unary_union

BASE = os.path.dirname(os.path.abspath(__file__))
TRANSF = os.path.join(BASE, "transformacao.json")
ZONAS = os.path.join(BASE, "data", "zonas.json")
OUT = os.path.join(BASE, "ruas-osm.geojson")
R = 6378137.0

# Bbox (sul, oeste, norte, leste) em volta da folha (cantos da Fase 1) + margem
BBOX = (-21.744, -45.348, -21.643, -45.206)
VIAS_OK = {
    "motorway", "trunk", "primary", "secondary", "tertiary", "unclassified",
    "residential", "living_street", "service", "road", "bus_guideway",
}
GABARITO_Z07 = [
    "Avenida Amir Fileto de Oliveira", "Avenida F", "Avenida D",
    "Rua Joao Roberto Alves", "Rua Prof. Ana Maria Ramos Avellar",
    "Avenida Omar Pocahonga Vileta",
]


def lonlat_para_3857(lon, lat):
    return (R * math.radians(lon), R * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)))


def para_lonlat(X, Y):
    lon = math.degrees(X / R)
    lat = math.degrees(2 * math.atan(math.exp(Y / R)) - math.pi / 2)
    return [round(lon, 6), round(lat, 6)]


def matriz_old_para_3857():
    d = json.load(open(TRANSF, encoding="utf-8"))
    m = d["pixel_antigo_para_3857"]
    return m


def carregar_zonas_3857():
    m = matriz_old_para_3857()
    zonas = []
    try:
        lista = json.load(open(ZONAS, encoding="utf-8"))
    except Exception:
        return zonas
    for z in lista:
        polys = []
        for a in (z.get("geometria") or []):
            aneis = []
            for anel in [a.get("externo", [])] + (a.get("buracos") or []):
                pts = []
                for p in anel:
                    X = m["a"] * p[0] + m["b"] * p[1] + m["c"]
                    Y = m["d"] * p[0] + m["e"] * p[1] + m["f"]
                    pts.append((X, Y))
                if len(pts) >= 3:
                    aneis.append(pts)
            if aneis:
                polys.append(Polygon(aneis[0], aneis[1:]))
        if polys:
            geom = unary_union(polys)
            zonas.append({"id": z.get("id"), "rotulo": z.get("rotulo"), "geom": geom})
    return zonas


def baixar_osm():
    sul, oeste, norte, leste = BBOX
    query = f'[out:json][timeout:180];way["highway"]["name"]({sul},{oeste},{norte},{leste});out geom;'
    dados = urllib.parse.urlencode({"data": query}).encode()
    req = urllib.request.Request(
        "https://overpass-api.de/api/interpreter", data=dados,
        headers={"User-Agent": "sistema-zonas-pgv/1.0 (contato: local)"})
    with urllib.request.urlopen(req, timeout=240) as resp:
        return json.loads(resp.read().decode("utf-8"))


def normalizar(s):
    import unicodedata
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(s.lower().split())


def coords_lonlat(geom3857):
    """LineString/MultiLineString em 3857 -> coordenadas lon/lat."""
    if geom3857.geom_type == "LineString":
        partes = [list(geom3857.coords)]
    else:
        partes = [list(g.coords) for g in geom3857.geoms if not g.is_empty]
    return [[para_lonlat(x, y) for x, y in parte] for parte in partes if len(parte) >= 2]


def main():
    zonas = carregar_zonas_3857()
    print("zonas para cruzamento:", [z["rotulo"] for z in zonas])
    dados = baixar_osm()
    elementos = dados.get("elements", [])
    print("elementos OSM retornados:", len(elementos))

    features = []
    nomes = {}
    for el in elementos:
        if el.get("type") != "way":
            continue
        tags = el.get("tags", {})
        nome = (tags.get("name") or "").strip()
        highway = tags.get("highway", "")
        if not nome or highway not in VIAS_OK:
            continue
        pts_ll = [(p["lon"], p["lat"]) for p in el.get("geometry", [])]
        if len(pts_ll) < 2:
            continue
        pts = [lonlat_para_3857(lon, lat) for lon, lat in pts_ll]
        linha = LineString(pts).simplify(2.0, preserve_topology=False)
        if linha.is_empty or linha.length == 0:
            continue
        nomes.setdefault(normalizar(nome), nome)
        intersecoes = []
        for z in zonas:
            inter = linha.intersection(z["geom"])
            if not inter.is_empty and inter.length > 0:
                intersecoes.append((z, inter))
        if intersecoes:
            for z, inter in intersecoes:
                features.append({
                    "type": "Feature",
                    "properties": {"nome": nome, "highway": highway, "zona": z["rotulo"]},
                    "geometry": {"type": "MultiLineString" if inter.geom_type == "MultiLineString" else "LineString",
                                 "coordinates": coords_lonlat(inter) if inter.geom_type == "MultiLineString" else coords_lonlat(inter)[0]},
                })
        else:
            features.append({
                "type": "Feature",
                "properties": {"nome": nome, "highway": highway, "zona": None},
                "geometry": {"type": "LineString", "coordinates": coords_lonlat(linha)[0]},
            })

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "name": "ruas-osm", "features": features},
                  f, separators=(",", ":"), ensure_ascii=False)

    print(f"feicoes escritas: {len(features)} | nomes distintos: {len(nomes)}")
    print("MB:", round(os.path.getsize(OUT) / 1e6, 2))
    print("\ngabarito Zona 07 no OSM:")
    for g in GABARITO_Z07:
        ng = normalizar(g)
        achou = [v for k, v in nomes.items() if k == ng or ng in k or k in ng]
        # tambem casa por sobrenome principal (ultima palavra longa)
        if not achou:
            token = [t for t in ng.split() if len(t) >= 5]
            if token:
                achou = [v for k, v in nomes.items() if token[-1] in k]
        print(f"  {g!r} -> {achou[:3] if achou else 'NAO ENCONTRADA'}")


if __name__ == "__main__":
    main()
