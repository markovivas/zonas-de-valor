# -*- coding: utf-8 -*-
"""
Gera a piramide de tiles (256x256, z = 0..6) da planta cadastral a partir do
PDF vetorial original (imagem.pdf), renderizando a pagina a 300 DPI com
PyMuPDF e fatiando/redimensionando com Pillow.

Saida: tiles/{z}/{x}/{y}.png  (y = linha a partir da BASE, y=0 na faixa inferior,
como na grade do Leaflet com CRS.Simple — origem no canto inferior-esquerdo;
ancorar no topo deslocaria a planta em (altura % 256) variando por nivel)
Uso:   python gerar_tiles.py

Requer: pip install PyMuPDF Pillow
"""
import json
import math
import os
import sys
import time

import pymupdf
from PIL import Image

BASE = os.path.dirname(os.path.abspath(__file__))
PDF = os.path.join(BASE, "imagem.pdf")
OUT = os.path.join(BASE, "tiles")
DPI = 300
TILE = 256
MAX_ZOOM = 6


def main():
    ini = time.time()
    doc = pymupdf.open(PDF)
    if doc.page_count < 1:
        sys.exit("PDF sem paginas")
    page = doc[0]
    print(f"pagina 0: rect={page.rect} rotation={page.rotation}")

    # Renderiza a pagina inteira a 300 DPI (respeitando a rotacao da pagina).
    pix = page.get_pixmap(dpi=DPI, alpha=False)
    full_w, full_h = pix.width, pix.height
    print(f"render @{DPI} DPI: {full_w}x{full_h}px")
    img = Image.frombytes("RGB", (full_w, full_h), pix.samples)
    del pix

    levels = {}
    total_tiles = 0
    for z in range(MAX_ZOOM, -1, -1):
        fator = 2 ** (MAX_ZOOM - z)
        w = max(1, round(full_w / fator))
        h = max(1, round(full_h / fator))
        nivel = img if z == MAX_ZOOM else img.resize((w, h), Image.LANCZOS)
        nx = math.ceil(w / TILE)
        ny = math.ceil(h / TILE)
        zdir = os.path.join(OUT, str(z))
        os.makedirs(zdir, exist_ok=True)
        # Linhas ancoradas na BASE: ty=0 e a faixa inferior (y1 = h, y0 = h-256);
        # a faixa do topo, quando parcial, fica com o conteudo no topo do tile.
        for ty in range(ny):
            y1 = h - ty * TILE
            y0 = max(0, y1 - TILE)
            # Estrutura tiles/{z}/{x}/{y}.png: primeiro nivel de pasta = x (coluna).
            for tx in range(nx):
                coldir = os.path.join(OUT, str(z), str(tx))
                os.makedirs(coldir, exist_ok=True)
                x0 = tx * TILE
                recorte = nivel.crop((x0, y0, min(x0 + TILE, w), y1))
                if recorte.size != (TILE, TILE):
                    # Faixa parcial (so a do topo, na grade ancorada na base):
                    # o conteudo fica EMBAIXO no tile (padding branco no topo),
                    # para o topo da imagem coincidir com o topo geografico real.
                    t = Image.new("RGB", (TILE, TILE), (255, 255, 255))
                    t.paste(recorte, (0, TILE - recorte.size[1]))
                    recorte = t
                recorte.save(os.path.join(coldir, f"{ty}.png"), optimize=True)
                total_tiles += 1
        levels[str(z)] = {"width": w, "height": h, "tilesX": nx, "tilesY": ny}
        print(f"z={z}: {w}x{h}px, grade {nx}x{ny} = {nx*ny} tiles")
        if nivel is not img:
            nivel.close()

    info = {
        "fonte": os.path.basename(PDF),
        "dpi": DPI,
        "rotation": page.rotation,
        "width": full_w,
        "height": full_h,
        "tileSize": TILE,
        "maxZoom": MAX_ZOOM,
        "yOrigin": "bottom",
        "levels": levels,
    }
    with open(os.path.join(OUT, "info.json"), "w", encoding="utf-8") as f:
        json.dump(info, f, indent=2, ensure_ascii=False)
    print(f"total: {total_tiles} tiles em {time.time() - ini:.1f}s -> {OUT}")


if __name__ == "__main__":
    main()
