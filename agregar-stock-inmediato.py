"""Agrega los 4 productos nuevos y marca el stock inmediato en productos.json.

Uso (desde la carpeta del repo catalogo-mateverso, donde esta productos.json):
    python agregar-stock-inmediato.py

Es seguro correrlo dos veces: no duplica productos y solo cambia lo que hace falta.
Despues se publica con el administrador (boton Publicar cambios) o con git.
"""
import json
import re
import shutil
import sys
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
ARCHIVO = RAIZ / "productos.json"
FOTOS_ORIGEN = RAIZ / "fotos-stock-inmediato"
IMAGENES = RAIZ / "imagenes"

NUEVOS = [
    {"nombre": "Imperial Cuero Crudo", "categoria": "Imperiales", "subcategoria": "Cuero Crudo", "precio": 56000},
    {"nombre": "Camionero Cuero Crudo Virola Invertida Doble Aro de Bronce", "categoria": "Camioneros",
     "subcategoria": "Cuero Crudo", "precio": 58000, "galeria": True},
    {"nombre": "Camionero Repujado con Base y Pelotas", "categoria": "Camioneros",
     "subcategoria": "Base Alpaca y Pelotas Bronce", "precio": 54000},
    {"nombre": "Bombillon Pico Rey Alpaca/Bronce", "categoria": "Bombillas", "subcategoria": "Pico Rey", "precio": 36000},
]

# Productos que ya estaban cargados. Lista vacia = todas las variantes; con nombres = solo esas.
STOCK_EXISTENTES = {
    "Bombilla Acero con Pala": [],
    "Bombillon Cincelado Alpaca/Bronce": ["Pico Rey"],
    "Bombillon Premium Mini": ["Pico Rey"],
    "Bombillon Mini 100% Alpaca": [],
    "Bombilla Acero/Bronce con Pala": [],
    "Chaulata Yerbero/Azucarero de Cuerina": [],
}
AGOTADOS = ["Bombillon Simple Alpaca/Bronce"]


def slug(texto):
    t = unicodedata.normalize("NFD", texto.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def main():
    crudo = ARCHIVO.read_text(encoding="utf-8")
    productos = json.loads(crudo)
    por_nombre = {p["nombre"]: p for p in productos}
    avisos = []

    for datos in NUEVOS:
        s = slug(datos["nombre"])
        if datos["nombre"] in por_nombre:
            p = por_nombre[datos["nombre"]]
            print(f"Ya existe: {datos['nombre']} (solo se marca el stock)")
        else:
            p = {"id": max(x["id"] for x in productos) + 1, "slug": s, "nombre": datos["nombre"],
                 "categoria": datos["categoria"], "subcategoria": datos["subcategoria"],
                 "precio": datos["precio"], "variantes": [], "foto": f"imagenes/{s}.jpg"}
            if datos.get("galeria"):
                p["galeria"] = [f"imagenes/{s}.jpg", f"imagenes/{s}-2.jpg"]
            productos.append(p)
            por_nombre[p["nombre"]] = p
            print(f"Nuevo: {p['nombre']} (id {p['id']}, ${p['precio']:,})".replace(",", "."))
        p["stock"] = True
        for origen in FOTOS_ORIGEN.glob(f"{s}*.jpg"):
            shutil.copy2(origen, IMAGENES / origen.name)

    for nombre, variantes in STOCK_EXISTENTES.items():
        p = por_nombre.get(nombre)
        if not p:
            avisos.append(f"No encontre '{nombre}' en productos.json (marcalo desde el administrador).")
            continue
        p["stock"] = True
        if variantes:
            faltan = [v for v in variantes if v not in p["variantes"]]
            if faltan:
                avisos.append(f"'{nombre}' no tiene la variante {', '.join(faltan)}; quedo con stock en todas.")
            else:
                p["stockVariantes"] = variantes
        else:
            p.pop("stockVariantes", None)

    for nombre in AGOTADOS:
        p = por_nombre.get(nombre)
        if p:
            p["agotado"] = True
            p.pop("stock", None)
            p.pop("stockVariantes", None)
        else:
            avisos.append(f"No encontre '{nombre}' para marcarlo agotado.")

    terminado = "\n" if crudo.endswith("\n") else ""
    temporal = ARCHIVO.with_suffix(".json.tmp")
    temporal.write_text(json.dumps(productos, indent=2, ensure_ascii=False) + terminado, encoding="utf-8")
    temporal.replace(ARCHIVO)
    for a in avisos:
        print("Aviso:", a)
    print("Listo. Ahora abri el administrador y toca Publicar cambios.")


if __name__ == "__main__":
    if not ARCHIVO.exists() or not FOTOS_ORIGEN.exists():
        sys.exit("Correlo desde la carpeta del repo, junto a productos.json y la carpeta fotos-stock-inmediato.")
    main()
