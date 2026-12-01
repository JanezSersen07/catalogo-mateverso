#!/usr/bin/env python3
"""
Administrador del catálogo de Mateverso.

Abre en tu navegador una pantalla para ver, cambiar y agregar productos,
ajustar precios, subir fotos y publicar los cambios, sin tocar productos.json a mano.

Uso (dentro de la carpeta del repo del catálogo):
    python admin-catalogo.py

Después abrí http://localhost:5090 . Para cerrarlo: Ctrl+C.
Solo funciona en tu computadora; no es parte del sitio publicado (GitHub Actions ignora los .py).
"""
import json
import os
import re
import subprocess
import sys
import unicodedata
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

RAIZ = Path(__file__).resolve().parent
ARCHIVO = RAIZ / "productos.json"
IMAGENES = RAIZ / "imagenes"
PUERTO = 5090
MAX_FOTO = 6 * 1024 * 1024  # 6 MB: el navegador ya la achica a ~900 px antes de enviarla
CAMPOS_BANDERA = ("verano", "popular", "agotado", "stock")


class ErrorAdmin(Exception):
    def __init__(self, mensaje, codigo=400):
        super().__init__(mensaje)
        self.codigo = codigo


# ---------- Datos ----------

def leer():
    with open(ARCHIVO, encoding="utf-8") as f:
        texto = f.read()
    productos = json.loads(texto)
    if not isinstance(productos, list):
        raise ErrorAdmin("productos.json no tiene el formato esperado (una lista de productos).", 500)
    return productos, texto.endswith("\n")


def guardar(productos, termina_con_salto):
    """Escribe con el mismo formato que ya tiene el archivo, así git solo muestra lo que cambió."""
    texto = json.dumps(productos, ensure_ascii=False, indent=2)
    if termina_con_salto:
        texto += "\n"
    temporal = ARCHIVO.with_suffix(".json.tmp")
    with open(temporal, "w", encoding="utf-8", newline="\n") as f:
        f.write(texto)
    os.replace(temporal, ARCHIVO)


def hacer_slug(nombre):
    base = unicodedata.normalize("NFD", nombre)
    base = "".join(c for c in base if unicodedata.category(c) != "Mn").lower()
    base = re.sub(r"[^a-z0-9]+", "-", base).strip("-")
    return base or "producto"


def slug_seguro(valor):
    """Nombre de archivo permitido: minúsculas, números y guiones (nunca una ruta)."""
    if not isinstance(valor, str) or not re.fullmatch(r"[a-z0-9]+(-{1,2}[a-z0-9]+)*", valor):
        raise ErrorAdmin("Nombre de archivo no válido.")
    return valor


def ruta_imagen_valida(ruta):
    if not isinstance(ruta, str) or not re.fullmatch(r"imagenes/[a-z0-9\-]+\.jpg", ruta):
        raise ErrorAdmin("Ruta de foto no válida.")
    return ruta


def limpiar(datos, existente=None):
    """Valida lo que manda la pantalla y devuelve los campos del producto."""
    if not isinstance(datos, dict):
        raise ErrorAdmin("Datos no válidos.")
    nombre = str(datos.get("nombre", "")).strip()
    categoria = str(datos.get("categoria", "")).strip()
    if not nombre:
        raise ErrorAdmin("El producto necesita un nombre.")
    if not categoria:
        raise ErrorAdmin("El producto necesita una categoría.")
    try:
        precio = int(datos.get("precio"))
    except (TypeError, ValueError):
        raise ErrorAdmin("El precio tiene que ser un número entero, sin puntos ni signo $.")
    if precio < 0:
        raise ErrorAdmin("El precio no puede ser negativo.")

    variantes = []
    for v in datos.get("variantes") or []:
        v = str(v).strip()
        if v and v not in variantes:
            variantes.append(v)

    fotos_variantes = {}
    for nombre_variante, ruta in (datos.get("fotosVariantes") or {}).items():
        if nombre_variante in variantes and ruta:
            fotos_variantes[nombre_variante] = ruta_imagen_valida(ruta)

    campos = {
        "nombre": nombre,
        "categoria": categoria,
        "subcategoria": str(datos.get("subcategoria", "")).strip(),
        "precio": precio,
        "variantes": variantes,
    }
    foto = datos.get("foto")
    if foto:
        campos["foto"] = ruta_imagen_valida(foto)
    elif fotos_variantes:
        campos["foto"] = next(iter(fotos_variantes.values()))
    campos["fotosVariantes"] = fotos_variantes
    # Variantes con stock inmediato: solo se guarda si son unas pocas (vacío = todas)
    en_stock = [v for v in (datos.get("stockVariantes") or []) if v in variantes]
    campos["stockVariantes"] = en_stock if (datos.get("stock") is True and 0 < len(en_stock) < len(variantes)) else []
    for bandera in CAMPOS_BANDERA:
        campos[bandera] = datos.get(bandera) is True
    return campos


def aplicar(producto, campos):
    """Pone los campos en el producto. Lo que la pantalla no maneja (galeria, etc.) no se toca."""
    for clave in ("nombre", "categoria", "subcategoria", "precio", "variantes"):
        producto[clave] = campos[clave]
    if "foto" in campos:
        producto["foto"] = campos["foto"]
    if campos["fotosVariantes"]:
        producto["fotosVariantes"] = campos["fotosVariantes"]
    else:
        producto.pop("fotosVariantes", None)
    if campos["stockVariantes"]:
        producto["stockVariantes"] = campos["stockVariantes"]
    else:
        producto.pop("stockVariantes", None)
    for bandera in CAMPOS_BANDERA:
        if campos[bandera]:
            producto[bandera] = True
        else:
            producto.pop(bandera, None)


def ordenar_claves(producto):
    """Mantiene el orden de campos de siempre para que el diff de git sea chico."""
    orden = ["id", "slug", "nombre", "categoria", "subcategoria", "precio", "variantes", "foto",
             "fotosVariantes", "verano", "popular", "agotado", "stock", "stockVariantes", "galeria"]
    resto = [k for k in producto if k not in orden]
    return {k: producto[k] for k in orden + resto if k in producto}


# ---------- Operaciones ----------

def crear_producto(datos):
    productos, salto = leer()
    campos = limpiar(datos)
    slug = hacer_slug(campos["nombre"])
    existentes = {p["slug"] for p in productos}
    candidato, n = slug, 2
    while candidato in existentes:
        candidato = f"{slug}-{n}"
        n += 1
    producto = {"id": max([p["id"] for p in productos] + [0]) + 1, "slug": candidato}
    aplicar(producto, campos)
    productos.append(ordenar_claves(producto))
    guardar(productos, salto)
    return productos[-1]


def editar_producto(id_producto, datos):
    productos, salto = leer()
    for i, p in enumerate(productos):
        if p["id"] == id_producto:
            aplicar(p, limpiar(datos, p))
            productos[i] = ordenar_claves(p)
            guardar(productos, salto)
            return productos[i]
    raise ErrorAdmin("No existe ese producto.", 404)


def borrar_producto(id_producto):
    productos, salto = leer()
    nuevos = [p for p in productos if p["id"] != id_producto]
    if len(nuevos) == len(productos):
        raise ErrorAdmin("No existe ese producto.", 404)
    guardar(nuevos, salto)


def cambiar_precios(cambios):
    if not isinstance(cambios, list) or not cambios:
        raise ErrorAdmin("No hay precios para cambiar.")
    nuevos = {}
    for c in cambios:
        try:
            nuevos[int(c["id"])] = int(c["precio"])
        except (KeyError, TypeError, ValueError):
            raise ErrorAdmin("Datos de precios no válidos.")
        if nuevos[int(c["id"])] < 0:
            raise ErrorAdmin("Un precio no puede ser negativo.")
    productos, salto = leer()
    cantidad = 0
    for p in productos:
        if p["id"] in nuevos and p["precio"] != nuevos[p["id"]]:
            p["precio"] = nuevos[p["id"]]
            cantidad += 1
    guardar(productos, salto)
    return cantidad


def guardar_foto(nombre, contenido):
    slug_seguro(nombre)
    if len(contenido) > MAX_FOTO:
        raise ErrorAdmin("La foto es demasiado pesada.")
    if not contenido.startswith(b"\xff\xd8\xff"):
        raise ErrorAdmin("La foto tiene que ser un JPG.")
    IMAGENES.mkdir(exist_ok=True)
    destino = IMAGENES / (nombre + ".jpg")
    with open(destino, "wb") as f:
        f.write(contenido)
    return "imagenes/" + nombre + ".jpg"


# ---------- Git ----------

def git(*argumentos, timeout=120):
    entorno = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    try:
        r = subprocess.run(["git", "-C", str(RAIZ), *argumentos], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout, env=entorno)
    except FileNotFoundError:
        raise ErrorAdmin("No encuentro Git en esta computadora.", 500)
    except subprocess.TimeoutExpired:
        raise ErrorAdmin("Git tardó demasiado. Probá desde PowerShell.", 500)
    return r.returncode, (r.stdout + r.stderr).strip()


def estado_git():
    codigo, salida = git("status", "--porcelain", "--", "productos.json", "imagenes")
    if codigo != 0:
        return {"disponible": False, "cambios": 0}
    return {"disponible": True, "cambios": len([l for l in salida.splitlines() if l.strip()])}


def publicar(mensaje):
    mensaje = " ".join(str(mensaje or "").split())[:100] or "Actualizo el catálogo"
    registro = []

    def paso(*argumentos):
        codigo, salida = git(*argumentos)
        registro.append("$ git " + " ".join(argumentos) + ("\n" + salida if salida else ""))
        return codigo

    if paso("add", "productos.json", "imagenes") != 0:
        return {"ok": False, "registro": registro}
    if estado_git()["cambios"] == 0:
        return {"ok": True, "registro": registro + ["No hay cambios para publicar."]}
    if paso("commit", "-m", mensaje) != 0:
        return {"ok": False, "registro": registro}
    if paso("pull", "--rebase") != 0:
        return {"ok": False, "registro": registro, "ayuda": "No se pudo traer lo último de GitHub. Revisá en PowerShell con git status."}
    if paso("push") != 0:
        return {"ok": False, "registro": registro}
    return {"ok": True, "registro": registro}


# ---------- Servidor ----------

class Manejador(BaseHTTPRequestHandler):
    server_version = "AdminCatalogo"

    def log_message(self, formato, *args):
        pass  # sin ruido en la ventana

    def _responder(self, codigo, cuerpo, tipo="application/json; charset=utf-8"):
        if not isinstance(cuerpo, (bytes, bytearray)):
            cuerpo = json.dumps(cuerpo, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(cuerpo)

    def _permitido(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        if host not in ("localhost", "127.0.0.1"):
            return False
        if self.command != "GET":
            origen = self.headers.get("Origin") or ""
            if origen and urlparse(origen).hostname not in ("localhost", "127.0.0.1"):
                return False
        return True

    def _leer_cuerpo(self):
        largo = int(self.headers.get("Content-Length") or 0)
        if largo > MAX_FOTO + 1024:
            raise ErrorAdmin("El envío es demasiado grande.")
        return self.rfile.read(largo)

    def _json(self):
        try:
            return json.loads(self._leer_cuerpo() or b"{}")
        except json.JSONDecodeError:
            raise ErrorAdmin("Los datos enviados no son válidos.")

    def _manejar(self):
        if not self._permitido():
            self._responder(403, {"error": "No permitido."})
            return
        try:
            self._ruta()
        except ErrorAdmin as e:
            self._responder(e.codigo, {"error": str(e)})
        except Exception as e:  # error inesperado: se ve en la ventana y no tumba el programa
            print("Error inesperado:", repr(e))
            self._responder(500, {"error": "Algo salió mal. Mirá la ventana donde corre el administrador."})

    do_GET = do_POST = do_PUT = do_DELETE = _manejar

    def _ruta(self):
        url = urlparse(self.path)
        ruta, metodo = url.path, self.command
        consulta = parse_qs(url.query)

        if metodo == "GET" and ruta == "/":
            self._responder(200, PAGINA.encode("utf-8"), "text/html; charset=utf-8")
        elif metodo == "GET" and ruta == "/api/productos":
            productos, _ = leer()
            self._responder(200, {"productos": productos, "git": estado_git()})
        elif metodo == "POST" and ruta == "/api/productos":
            self._responder(201, crear_producto(self._json()))
        elif metodo == "POST" and ruta == "/api/precios":
            self._responder(200, {"cambiados": cambiar_precios(self._json().get("cambios"))})
        elif metodo == "POST" and ruta == "/api/foto":
            nombre = (consulta.get("nombre") or [""])[0]
            self._responder(201, {"ruta": guardar_foto(nombre, self._leer_cuerpo())})
        elif metodo == "POST" and ruta == "/api/publicar":
            self._responder(200, publicar(self._json().get("mensaje")))
        elif ruta.startswith("/api/productos/"):
            try:
                id_producto = int(ruta.rsplit("/", 1)[1])
            except ValueError:
                raise ErrorAdmin("Producto no válido.", 404)
            if metodo == "PUT":
                self._responder(200, editar_producto(id_producto, self._json()))
            elif metodo == "DELETE":
                borrar_producto(id_producto)
                self._responder(204, b"")
            else:
                raise ErrorAdmin("No existe.", 404)
        elif metodo == "GET" and ruta.startswith("/imagenes/"):
            nombre = unquote(ruta[len("/imagenes/"):])
            if not re.fullmatch(r"[a-z0-9\-]+\.jpg", nombre):
                raise ErrorAdmin("No existe.", 404)
            archivo = IMAGENES / nombre
            if not archivo.is_file():
                raise ErrorAdmin("No existe.", 404)
            self._responder(200, archivo.read_bytes(), "image/jpeg")
        else:
            raise ErrorAdmin("No existe.", 404)


def main():
    puerto = PUERTO
    if "--puerto" in sys.argv:
        puerto = int(sys.argv[sys.argv.index("--puerto") + 1])
    if not ARCHIVO.exists():
        sys.exit("No encuentro productos.json. Corré este programa dentro de la carpeta del catálogo.")
    try:
        servidor = ThreadingHTTPServer(("127.0.0.1", puerto), Manejador)
    except OSError:
        sys.exit(f"El puerto {puerto} está ocupado (¿ya lo tenés abierto?). Probá con: python admin-catalogo.py --puerto {puerto + 1}")
    url = f"http://localhost:{puerto}"
    print("Administrador del catálogo listo.")
    print("Abrilo en:", url)
    print("Para cerrarlo: Ctrl+C")
    if "--sin-navegador" not in sys.argv:
        webbrowser.open(url)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nCerrado.")


# ---------- Pantalla ----------

PAGINA = r"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Administrador del catálogo</title>
<style>
  :root { --verde:#243516; --yerba:#7a9a45; --claro:#e6ebd8; --papel:#fcfbf7; --bronce:#a9782b; --gris:#5d6556; --linea:rgba(36,53,22,.15); --error:#9b2c2c; }
  * { box-sizing: border-box; }
  body { margin:0; font:15px/1.45 "Segoe UI", system-ui, sans-serif; color:#1d2318; background:var(--papel); }
  header { background:var(--verde); color:#f2efe5; padding:16px 28px; display:flex; gap:16px; align-items:center; flex-wrap:wrap; position:sticky; top:0; z-index:5; }
  header h1 { margin:0; font-size:1.25rem; flex:1; }
  header small { opacity:.7; font-weight:400; margin-left:8px; }
  main { max-width:1100px; margin:0 auto; padding:24px 20px 60px; }
  button, input, select, textarea { font:inherit; color:inherit; }
  :focus-visible { outline:3px solid var(--bronce); outline-offset:2px; }
  .boton { border:1px solid var(--verde); background:var(--verde); color:#fff; padding:8px 14px; border-radius:8px; cursor:pointer; }
  header .boton { background:#f2efe5; color:var(--verde); border-color:#f2efe5; }
  header .boton.suave { background:transparent; color:#f2efe5; border-color:rgba(242,239,229,.5); }
  .boton.suave { background:transparent; color:var(--verde); }
  .boton.peligro { background:transparent; color:var(--error); border-color:var(--error); }
  .boton.chico { padding:3px 10px; font-size:.85rem; }
  .boton:disabled { opacity:.5; cursor:default; }
  .barra { display:flex; gap:10px; flex-wrap:wrap; margin-bottom:14px; align-items:end; }
  .barra label { display:flex; flex-direction:column; font-size:.8rem; color:var(--gris); gap:3px; }
  input, select, textarea { border:1px solid var(--linea); background:#fff; border-radius:8px; padding:8px 10px; min-width:0; }
  .caja { background:#fff; border:1px solid var(--linea); border-radius:12px; overflow-x:auto; }
  table { border-collapse:collapse; width:100%; }
  th, td { padding:8px 12px; text-align:left; border-top:1px solid var(--linea); vertical-align:middle; }
  thead th { border-top:0; color:var(--gris); font-weight:500; font-size:.8rem; }
  td.num, th.num { text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap; }
  tr.fila { cursor:pointer; } tr.fila:hover { background:#f2efe5; }
  .mini { width:44px; height:44px; object-fit:cover; border-radius:6px; background:var(--claro); display:block; }
  .etiqueta { display:inline-block; font-size:.72rem; padding:1px 8px; border-radius:999px; background:var(--claro); color:var(--verde); margin-right:4px; }
  .etiqueta.agotado { background:#f7e6e6; color:var(--error); }
  .sub { color:var(--gris); font-size:.85rem; }
  dialog { border:0; border-radius:14px; padding:0; width:min(720px, calc(100vw - 24px)); max-height:calc(100vh - 32px); background:var(--papel); box-shadow:0 20px 60px rgba(20,30,10,.35); }
  dialog::backdrop { background:rgba(29,35,24,.5); }
  .cab { display:flex; justify-content:space-between; align-items:center; padding:16px 22px; border-bottom:1px solid var(--linea); }
  .cab h2 { margin:0; font-size:1.15rem; }
  .cuerpo { padding:18px 22px; overflow-y:auto; max-height:calc(100vh - 190px); }
  .pie { padding:14px 22px; border-top:1px solid var(--linea); display:flex; gap:10px; justify-content:flex-end; flex-wrap:wrap; }
  .cerrar { border:0; background:transparent; font-size:1.5rem; cursor:pointer; color:var(--gris); }
  .campo { display:flex; flex-direction:column; gap:4px; margin-bottom:14px; font-size:.85rem; color:var(--gris); }
  .campo input, .campo select, .campo textarea { color:#1d2318; font-size:1rem; }
  .fila-campos { display:grid; grid-template-columns:repeat(auto-fit, minmax(170px, 1fr)); gap:12px; }
  .casillas { display:flex; gap:18px; flex-wrap:wrap; margin-bottom:14px; }
  .casillas label { display:flex; gap:6px; align-items:center; }
  .error { color:var(--error); background:#f7e6e6; border-radius:8px; padding:8px 12px; margin-bottom:12px; }
  .foto-bloque { display:flex; gap:14px; align-items:center; margin-bottom:14px; }
  .foto-bloque img, .foto-bloque .vacia { width:84px; height:84px; object-fit:cover; border-radius:8px; background:var(--claro); flex:none; }
  .variante { display:grid; grid-template-columns:44px 1fr auto auto; gap:10px; align-items:center; padding:6px 0; border-top:1px solid var(--linea); }
  .en-stock { font-size:.8rem; margin-right:6px; white-space:nowrap; }
  .variante:first-child { border-top:0; }
  #aviso { position:fixed; bottom:20px; left:50%; transform:translateX(-50%); background:var(--verde); color:#f2efe5; padding:10px 18px; border-radius:999px; opacity:0; pointer-events:none; transition:opacity .2s; z-index:20; max-width:90vw; }
  #aviso.visible { opacity:1; } #aviso.mal { background:var(--error); }
  pre.registro { background:#101a15; color:#dcebe2; padding:12px 14px; border-radius:8px; overflow:auto; max-height:260px; font-size:.82rem; white-space:pre-wrap; }
  .vacio { color:var(--gris); padding:10px 0; }
  .previa td { padding:4px 10px; }
  @media (prefers-reduced-motion: reduce) { #aviso { transition:none; } }
</style>
</head>
<body>
<header>
  <h1>Catálogo Mateverso<small>administrador</small></h1>
  <button class="boton suave" id="b-precios" type="button">Ajustar precios</button>
  <button class="boton suave" id="b-nuevo" type="button">Nuevo producto</button>
  <button class="boton" id="b-publicar" type="button">Publicar cambios</button>
</header>
<main>
  <div class="barra">
    <label>Buscar<input id="f-texto" type="search" placeholder="Nombre del producto" style="width:240px"></label>
    <label>Categoría<select id="f-cat"></select></label>
    <span class="sub" id="contador"></span>
  </div>
  <div class="caja"><table>
    <thead><tr><th></th><th>Producto</th><th>Categoría</th><th class="num">Precio</th><th>Estado</th></tr></thead>
    <tbody id="cuerpo"></tbody>
  </table></div>
</main>
<dialog id="dlg"></dialog>
<div id="aviso" role="status" aria-live="polite"></div>
<script>
"use strict";
const pesos = new Intl.NumberFormat("es-AR", { style: "currency", currency: "ARS", maximumFractionDigits: 0 });
let productos = [], git = { disponible: false, cambios: 0 };
const dlg = document.getElementById("dlg");

function h(tag, attrs, ...hijos) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === false || v == null) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "clase") el.className = v;
    else if (v === true) el.setAttribute(k, "");
    else el.setAttribute(k, v);
  }
  for (const hijo of hijos.flat()) if (hijo != null && hijo !== false) el.append(hijo.nodeType ? hijo : document.createTextNode(String(hijo)));
  return el;
}

async function api(ruta, { metodo = "GET", cuerpo, crudo } = {}) {
  const opciones = { method: metodo, headers: {} };
  if (crudo) { opciones.body = crudo; opciones.headers["Content-Type"] = "image/jpeg"; }
  else if (cuerpo !== undefined) { opciones.body = JSON.stringify(cuerpo); opciones.headers["Content-Type"] = "application/json"; }
  let r;
  try { r = await fetch(ruta, opciones); } catch { throw new Error("Se perdió la conexión con el administrador. ¿Sigue abierta la ventana de PowerShell?"); }
  if (r.status === 204) return null;
  let datos = null; try { datos = await r.json(); } catch {}
  if (!r.ok) throw new Error((datos && datos.error) || "Algo salió mal (" + r.status + ").");
  return datos;
}

let tAviso;
function avisar(texto, malo) {
  const a = document.getElementById("aviso"); a.textContent = texto; a.className = "visible" + (malo ? " mal" : "");
  clearTimeout(tAviso); tAviso = setTimeout(() => a.className = "", malo ? 6000 : 3000);
}

function abrir(titulo, cuerpo, pie) {
  dlg.replaceChildren(
    h("div", { clase: "cab" }, h("h2", {}, titulo), h("button", { clase: "cerrar", type: "button", "aria-label": "Cerrar", onclick: () => dlg.close() }, "×")),
    h("div", { clase: "cuerpo" }, cuerpo), pie ? h("div", { clase: "pie" }, pie) : null);
  if (!dlg.open) dlg.showModal();
}

// ---------- Lista ----------
async function cargar() {
  const d = await api("/api/productos");
  productos = d.productos; git = d.git;
  const cats = [...new Set(productos.map((p) => p.categoria))].sort((a, b) => a.localeCompare(b, "es"));
  const sel = document.getElementById("f-cat"), actual = sel.value;
  sel.replaceChildren(h("option", { value: "" }, "Todas"), ...cats.map((c) => h("option", { value: c, selected: c === actual }, c)));
  dibujar(); botonPublicar();
}

function botonPublicar() {
  const b = document.getElementById("b-publicar");
  b.textContent = git.cambios > 0 ? "Publicar cambios (" + git.cambios + ")" : "Publicar cambios";
}

function filtrados() {
  const t = document.getElementById("f-texto").value.trim().toLowerCase(), c = document.getElementById("f-cat").value;
  return productos.filter((p) => (!c || p.categoria === c) && (!t || p.nombre.toLowerCase().includes(t)));
}

function dibujar() {
  const lista = filtrados();
  document.getElementById("contador").textContent = lista.length + " de " + productos.length + " productos";
  document.getElementById("cuerpo").replaceChildren(...(lista.length ? lista.map((p) => {
    const tr = h("tr", { clase: "fila", tabindex: "0", onclick: () => editor(p), onkeydown: (e) => { if (e.key === "Enter") editor(p); } },
      h("td", {}, h("img", { clase: "mini", loading: "lazy", alt: "", src: "/" + (p.foto || "imagenes/" + p.slug + ".jpg") })),
      h("td", {}, h("div", {}, p.nombre), p.variantes.length ? h("div", { clase: "sub" }, p.variantes.length + " variantes") : null),
      h("td", {}, p.categoria, p.subcategoria ? h("div", { clase: "sub" }, p.subcategoria) : null),
      h("td", { clase: "num" }, pesos.format(p.precio)),
      h("td", {}, p.agotado ? h("span", { clase: "etiqueta agotado" }, "Agotado") : null, p.popular ? h("span", { clase: "etiqueta" }, "Más pedido") : null, p.verano ? h("span", { clase: "etiqueta" }, "Verano") : null, p.stock ? h("span", { clase: "etiqueta" }, p.stockVariantes ? "Stock: " + p.stockVariantes.join(", ") : "Stock inmediato") : null));
    return tr;
  }) : [h("tr", {}, h("td", { colspan: "5", clase: "vacio" }, "Ningún producto coincide con la búsqueda."))]));
}

// ---------- Foto: se achica en el navegador (máx. 900 px, JPG) ----------
function achicar(archivo) {
  return new Promise((resolver, rechazar) => {
    const url = URL.createObjectURL(archivo), img = new Image();
    img.onload = () => {
      const lado = Math.min(900 / Math.max(img.width, img.height), 1);
      const c = document.createElement("canvas"); c.width = Math.round(img.width * lado); c.height = Math.round(img.height * lado);
      const x = c.getContext("2d"); x.fillStyle = "#fff"; x.fillRect(0, 0, c.width, c.height); x.drawImage(img, 0, 0, c.width, c.height);
      URL.revokeObjectURL(url);
      c.toBlob((b) => b ? resolver(b) : rechazar(new Error("No se pudo procesar la foto.")), "image/jpeg", 0.85);
    };
    img.onerror = () => { URL.revokeObjectURL(url); rechazar(new Error("Ese archivo no es una imagen que se pueda abrir.")); };
    img.src = url;
  });
}

// ---------- Editor ----------
function editor(p) {
  const nuevo = !p;
  const cats = [...new Set(productos.map((x) => x.categoria))], subs = [...new Set(productos.map((x) => x.subcategoria).filter(Boolean))];
  const nombre = h("input", { type: "text", value: p ? p.nombre : "", maxlength: "120" });
  const categoria = h("input", { type: "text", value: p ? p.categoria : "", list: "l-cat" });
  const subcategoria = h("input", { type: "text", value: p ? p.subcategoria : "", list: "l-sub" });
  const precio = h("input", { type: "number", min: "0", step: "100", value: p ? p.precio : "", inputmode: "numeric" });
  const bandera = (clave) => h("input", { type: "checkbox", checked: !!(p && p[clave]) });
  const agotado = bandera("agotado"), popular = bandera("popular"), verano = bandera("verano"), stock = bandera("stock");
  const error = h("div", { clase: "error", hidden: true });

  // Foto principal
  let fotoNueva = null, fotoActual = p && p.foto ? p.foto : null;
  const vista = h("img", { alt: "", hidden: !fotoActual, src: fotoActual ? "/" + fotoActual + "?v=" + Date.now() : "" });
  const sinFoto = h("div", { clase: "vacia", hidden: !!fotoActual });
  const archivo = h("input", { type: "file", accept: "image/*" });
  archivo.addEventListener("change", async () => {
    if (!archivo.files[0]) return;
    try { fotoNueva = await achicar(archivo.files[0]); vista.src = URL.createObjectURL(fotoNueva); vista.hidden = false; sinFoto.hidden = true; }
    catch (e) { error.textContent = e.message; error.hidden = false; }
  });

  // Variantes: cada una con su nombre y, si quiere, su foto
  const filas = (p ? p.variantes : []).map((v) => ({ nombre: v, foto: (p.fotosVariantes || {})[v] || null, blob: null, stock: !p.stockVariantes || p.stockVariantes.includes(v) }));
  const zonaVar = h("div");
  function dibujarVariantes() {
    zonaVar.replaceChildren(...filas.map((f, i) => {
      const mini = h("img", { clase: "mini", alt: "", hidden: !f.foto && !f.blob, src: f.blob ? URL.createObjectURL(f.blob) : f.foto ? "/" + f.foto + "?v=" + Date.now() : "" });
      const input = h("input", { type: "text", value: f.nombre, maxlength: "80", "aria-label": "Nombre de la variante", oninput: (e) => { f.nombre = e.target.value; } });
      const sel = h("input", { type: "file", accept: "image/*", hidden: true, onchange: async (e) => {
        if (!e.target.files[0]) return;
        try { f.blob = await achicar(e.target.files[0]); dibujarVariantes(); } catch (er) { error.textContent = er.message; error.hidden = false; }
      } });
      const enStock = h("label", { clase: "en-stock", hidden: !stock.checked, title: "Esta variante está en stock inmediato" },
        h("input", { type: "checkbox", checked: f.stock, onchange: (e) => { f.stock = e.target.checked; } }), " En stock");
      return h("div", { clase: "variante" }, h("div", {}, mini), input, sel,
        h("span", {}, enStock, " ", h("button", { clase: "boton suave chico", type: "button", onclick: () => sel.click() }, f.foto || f.blob ? "Cambiar foto" : "Poner foto"), " ",
          h("button", { clase: "boton peligro chico", type: "button", onclick: () => { filas.splice(i, 1); dibujarVariantes(); } }, "Quitar")));
    }), ...(filas.length ? [] : [h("p", { clase: "vacio" }, "Sin variantes (colores, modelos o tamaños).")]));
  }
  dibujarVariantes();
  stock.addEventListener("change", dibujarVariantes);

  const guardar = h("button", { clase: "boton", type: "button" }, nuevo ? "Crear producto" : "Guardar cambios");
  guardar.addEventListener("click", async () => {
    error.hidden = true; guardar.disabled = true;
    try {
      const nombresVar = filas.map((f) => f.nombre.trim()).filter(Boolean);
      if (new Set(nombresVar).size !== nombresVar.length) throw new Error("Hay dos variantes con el mismo nombre.");
      const base = () => ({
        nombre: nombre.value, categoria: categoria.value, subcategoria: subcategoria.value, precio: precio.value,
        agotado: agotado.checked, popular: popular.checked, verano: verano.checked, stock: stock.checked,
        stockVariantes: filas.filter((f) => f.stock && f.nombre.trim()).map((f) => f.nombre.trim()),
      });
      // 1) se crea o se guarda lo básico (así, para un producto nuevo, se conoce su slug)
      let guardado = nuevo
        ? await api("/api/productos", { metodo: "POST", cuerpo: { ...base(), variantes: [], fotosVariantes: {} } })
        : p;
      // 2) fotos
      let foto = fotoActual; const fotosVar = {};
      if (fotoNueva) foto = (await api("/api/foto?nombre=" + guardado.slug, { metodo: "POST", crudo: fotoNueva })).ruta;
      for (const f of filas) {
        const n = f.nombre.trim(); if (!n) continue;
        if (f.blob) {
          const clave = guardado.slug + "--" + n.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
          fotosVar[n] = (await api("/api/foto?nombre=" + clave, { metodo: "POST", crudo: f.blob })).ruta;
        } else if (f.foto) fotosVar[n] = f.foto;
      }
      // 3) se guardan los datos completos
      await api("/api/productos/" + guardado.id, { metodo: "PUT", cuerpo: { ...base(), variantes: nombresVar, fotosVariantes: fotosVar, foto } });
      dlg.close(); avisar(nuevo ? "Producto creado." : "Cambios guardados."); await cargar();
    } catch (e) { error.textContent = e.message; error.hidden = false; guardar.disabled = false; }
  });

  const pie = [];
  if (!nuevo) pie.push(h("button", { clase: "boton peligro", type: "button", onclick: async () => {
    if (!confirm("¿Borrar “" + p.nombre + "” del catálogo? Las fotos quedan en la carpeta imagenes. Si te arrepentís antes de publicar, se deshace con git restore productos.json.")) return;
    try { await api("/api/productos/" + p.id, { metodo: "DELETE" }); dlg.close(); avisar("Producto borrado."); await cargar(); } catch (e) { avisar(e.message, true); }
  } }, "Borrar"));
  pie.push(h("button", { clase: "boton suave", type: "button", onclick: () => dlg.close() }, "Cancelar"), guardar);

  abrir(nuevo ? "Nuevo producto" : "Editar producto", [
    error,
    h("datalist", { id: "l-cat" }, cats.map((c) => h("option", { value: c }))), h("datalist", { id: "l-sub" }, subs.map((s) => h("option", { value: s }))),
    h("label", { clase: "campo" }, "Nombre", nombre),
    h("div", { clase: "fila-campos" }, h("label", { clase: "campo" }, "Categoría", categoria), h("label", { clase: "campo" }, "Subcategoría", subcategoria), h("label", { clase: "campo" }, "Precio (sin puntos ni $)", precio)),
    h("div", { clase: "casillas" }, h("label", {}, agotado, "Agotado"), h("label", {}, popular, "Más pedido"), h("label", {}, verano, "Sección Verano"), h("label", {}, stock, "Stock inmediato")),
    h("div", { clase: "campo" }, "Foto principal", h("div", { clase: "foto-bloque" }, vista, sinFoto, archivo)),
    h("div", { clase: "campo" }, "Variantes",
      zonaVar, h("div", {}, h("button", { clase: "boton suave chico", type: "button", onclick: () => { filas.push({ nombre: "", foto: null, blob: null, stock: true }); dibujarVariantes(); } }, "Agregar variante"))),
  ], pie);
  nombre.focus();
}

// ---------- Ajustar precios ----------
function ajustarPrecios() {
  const lista = filtrados();
  const porcentaje = h("input", { type: "number", step: "0.1", value: "10", style: "width:110px" });
  const redondeo = h("select", {}, [["100", "a los $100"], ["500", "a los $500"], ["1000", "a los $1.000"], ["1", "sin redondear"]].map(([v, t]) => h("option", { value: v, selected: v === "100" }, t)));
  const previa = h("div"); const error = h("div", { clase: "error", hidden: true });
  const calcular = (precio) => {
    const factor = 1 + Number(porcentaje.value || 0) / 100, paso = Number(redondeo.value);
    return Math.max(0, Math.round(precio * factor / paso) * paso);
  };
  function mostrar() {
    const cambios = lista.filter((p) => calcular(p.precio) !== p.precio);
    previa.replaceChildren(h("p", { clase: "sub" }, cambios.length + " de " + lista.length + " productos cambian de precio. Ejemplos:"),
      h("table", { clase: "previa" }, cambios.slice(0, 5).map((p) => h("tr", {}, h("td", {}, p.nombre), h("td", { clase: "num" }, pesos.format(p.precio) + " → " + pesos.format(calcular(p.precio)))))));
  }
  porcentaje.addEventListener("input", mostrar); redondeo.addEventListener("change", mostrar); mostrar();
  const aplicar = h("button", { clase: "boton", type: "button" }, "Aplicar");
  aplicar.addEventListener("click", async () => {
    const cambios = lista.map((p) => ({ id: p.id, precio: calcular(p.precio) })).filter((c, i) => c.precio !== lista[i].precio);
    if (!cambios.length) { error.textContent = "Ningún precio cambia con ese porcentaje."; error.hidden = false; return; }
    aplicar.disabled = true;
    try { const r = await api("/api/precios", { metodo: "POST", cuerpo: { cambios } }); dlg.close(); avisar(r.cambiados + " precios actualizados."); await cargar(); }
    catch (e) { error.textContent = e.message; error.hidden = false; aplicar.disabled = false; }
  });
  const cat = document.getElementById("f-cat").value, txt = document.getElementById("f-texto").value.trim();
  abrir("Ajustar precios", [error,
    h("p", {}, "Se aplica a los " + lista.length + " productos que ves ahora" + (cat ? " (categoría " + cat + ")" : "") + (txt ? " (búsqueda “" + txt + "”)" : "") + ". Para cambiar solo algunos, filtrá antes la lista."),
    h("div", { clase: "fila-campos" }, h("label", { clase: "campo" }, "Porcentaje (negativo = bajar)", porcentaje), h("label", { clase: "campo" }, "Redondear", redondeo)), previa],
    [h("button", { clase: "boton suave", type: "button", onclick: () => dlg.close() }, "Cancelar"), aplicar]);
}

// ---------- Publicar ----------
function publicar() {
  const mensaje = h("input", { type: "text", value: "Actualizo el catálogo", maxlength: "100" });
  const salida = h("div"); const boton = h("button", { clase: "boton", type: "button" }, "Publicar ahora");
  boton.addEventListener("click", async () => {
    boton.disabled = true; salida.replaceChildren(h("p", { clase: "sub" }, "Publicando… puede tardar unos segundos."));
    try {
      const r = await api("/api/publicar", { metodo: "POST", cuerpo: { mensaje: mensaje.value } });
      salida.replaceChildren(h("p", { clase: r.ok ? "sub" : "error" }, r.ok ? "Listo. En 1 o 2 minutos se actualiza la página (si ves lo viejo, Ctrl + F5)." : (r.ayuda || "Algo falló. Copiá el texto de abajo o sacale una captura.")), h("pre", { clase: "registro" }, r.registro.join("\n\n")));
      await cargar();
    } catch (e) { salida.replaceChildren(h("p", { clase: "error" }, e.message)); }
    boton.disabled = false;
  });
  abrir("Publicar cambios", [
    h("p", {}, git.cambios > 0 ? "Hay " + git.cambios + " archivos con cambios (productos y fotos). Se suben a GitHub y la página se actualiza sola." : "No hay cambios para publicar."),
    h("label", { clase: "campo" }, "Descripción del cambio", mensaje), salida],
    [h("button", { clase: "boton suave", type: "button", onclick: () => dlg.close() }, "Cerrar"), boton]);
}

document.getElementById("f-texto").addEventListener("input", dibujar);
document.getElementById("f-cat").addEventListener("change", dibujar);
document.getElementById("b-nuevo").addEventListener("click", () => editor(null));
document.getElementById("b-precios").addEventListener("click", ajustarPrecios);
document.getElementById("b-publicar").addEventListener("click", publicar);
cargar().catch((e) => avisar(e.message, true));
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
