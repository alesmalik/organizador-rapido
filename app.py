"""Organizador Rápido: un servidor local que mueve y copia archivos con seguridad.

Solo usa la librería estándar de Python. Se abre en el navegador y no sale a internet.
"""

import hashlib
import json
import mimetypes
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

CARPETA_APP = Path(__file__).resolve().parent
RUTA_CONFIG = Path(os.environ.get("ORGANIZADOR_CONFIG", CARPETA_APP / "config.json"))
PUERTO = int(os.environ.get("ORGANIZADOR_PUERTO", "8765"))

# Clave nueva en cada arranque: impide que otra web abierta en tu navegador
# pueda dar órdenes a este servidor.
CLAVE = secrets.token_urlsafe(24)

AUDIO = {".wav", ".aif", ".aiff", ".mp3", ".flac", ".m4a"}
PRESET = [
    "Drums/Kicks", "Drums/Snares", "Drums/Claps", "Drums/Hi-Hats", "Drums/Percs",
    "Bass-808", "Loops-Melodias", "Vocals", "FX", "MIDI", "Otros",
]

historial = []  # acciones de esta sesión; cada una puede incluir varios archivos
candado = threading.Lock()  # una sola operación con archivos a la vez
candado_config = threading.Lock()  # y un solo cambio de config.json a la vez


# ---------- Configuración ----------

def leer_config():
    config = {"origen": "", "modo": "mover", "base_preset": "", "favoritas": []}
    try:
        config.update(json.loads(RUTA_CONFIG.read_text(encoding="utf-8")))
    except FileNotFoundError:
        pass
    except (ValueError, OSError):
        # Si está dañado, lo apartamos en vez de machacarlo.
        os.replace(RUTA_CONFIG, str(RUTA_CONFIG) + ".danado")
    return config


def guardar_config(config):
    temporal = Path(str(RUTA_CONFIG) + ".tmp")
    temporal.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(temporal, RUTA_CONFIG)


def limpiar_ruta(texto):
    """Admite rutas pegadas con comillas, espacios escapados o ~."""
    texto = (texto or "").strip()
    if len(texto) > 1 and texto[0] == texto[-1] and texto[0] in "'\"":
        texto = texto[1:-1]
    if not os.path.exists(texto):
        texto = re.sub(r"\\(.)", r"\1", texto)
    if not texto:
        return ""
    return os.path.abspath(os.path.expanduser(texto))


def exigir_carpeta(texto):
    ruta = limpiar_ruta(texto)
    if not os.path.isdir(ruta):
        raise ValueError(f"No encuentro la carpeta: {ruta or '(vacía)'}. ¿Está conectado el disco?")
    return ruta


def anadir_favorita(config, ruta, nombre=None):
    if all(f["ruta"] != ruta for f in config["favoritas"]):
        config["favoritas"].append({"ruta": ruta, "nombre": nombre or os.path.basename(ruta) or ruta})


# ---------- Mover, copiar y deshacer ----------

def reservar_nombre(carpeta, nombre):
    """Crea un archivo vacío con un nombre libre (nombre, nombre_1, nombre_2...).

    El modo "x" falla si el archivo ya existe, así que es imposible pisar otro.
    """
    base, extension = os.path.splitext(nombre)
    numero = 0
    while True:
        sufijo = f"_{numero}" if numero else ""
        destino = os.path.join(carpeta, f"{base}{sufijo}{extension}")
        try:
            open(destino, "x").close()
            return destino
        except FileExistsError:
            numero += 1


def transferir(origen, carpeta, nombre, mover):
    """Mueve o copia un archivo y devuelve la ruta final."""
    destino = reservar_nombre(carpeta, nombre)
    try:
        if mover and os.stat(origen).st_dev == os.stat(carpeta).st_dev:
            os.replace(origen, destino)  # mismo disco: instantáneo
            return destino
        shutil.copyfile(origen, destino)
        if os.path.getsize(origen) != os.path.getsize(destino):
            raise OSError("la copia quedó incompleta")
        try:
            shutil.copystat(origen, destino)  # conserva las fechas
        except OSError:
            pass  # algunos discos externos no lo permiten
        if mover:
            os.remove(origen)  # solo ahora que la copia está comprobada
    except BaseException:
        # Si el original sigue ahí, lo que hay en destino es un resto nuestro.
        if os.path.exists(origen):
            os.remove(destino)
        raise
    return destino


def organizar(archivos, carpeta, modo):
    if modo not in ("mover", "copiar"):
        raise ValueError("Modo desconocido")
    carpeta = exigir_carpeta(carpeta)
    hechos, errores = [], []
    with candado:
        for origen in archivos:
            nombre = os.path.basename(origen)
            try:
                if not os.path.isfile(origen) or os.path.islink(origen):
                    raise ValueError("ya no existe o no es un archivo normal")
                if os.path.samefile(os.path.dirname(origen), carpeta):
                    raise ValueError("ya está en esa carpeta")
                destino = transferir(origen, carpeta, nombre, modo == "mover")
                info = os.stat(destino)
                hechos.append({"origen": origen, "destino": destino,
                               "tamano": info.st_size, "fecha": info.st_mtime})
            except (OSError, ValueError) as error:
                errores.append(f"{nombre}: {error}")
        if hechos:
            historial.append({"modo": modo, "hora": time.strftime("%H:%M:%S"), "archivos": hechos})
    return {"hechos": hechos, "errores": errores}


def deshacer():
    with candado:
        if not historial:
            raise ValueError("No hay nada que deshacer")
        accion = historial[-1]
        restaurados, errores, pendientes = [], [], []
        for archivo in reversed(accion["archivos"]):
            origen, destino = archivo["origen"], archivo["destino"]
            try:
                if not os.path.isfile(destino):
                    raise ValueError("ya no está donde lo dejé")
                if accion["modo"] == "mover":
                    carpeta, nombre = os.path.split(origen)
                    os.makedirs(carpeta, exist_ok=True)
                    restaurados.append(transferir(destino, carpeta, nombre, True))
                else:
                    # Deshacer una copia = borrarla, pero solo si no la has tocado
                    # y el original sigue existiendo.
                    info = os.stat(destino)
                    if (info.st_size, info.st_mtime) != (archivo["tamano"], archivo["fecha"]):
                        raise ValueError("la copia ha cambiado; no la borro")
                    if not os.path.isfile(origen):
                        raise ValueError("el original ya no está; no borro la copia")
                    os.remove(destino)
                    restaurados.append(origen)
            except (OSError, ValueError) as error:
                errores.append(f"{os.path.basename(destino)}: {error}")
                pendientes.append(archivo)
        if pendientes:
            accion["archivos"] = pendientes[::-1]  # se podrá reintentar
        else:
            historial.pop()
    return {"restaurados": restaurados, "errores": errores}


# ---------- Leer carpetas y audio ----------

def listar(carpeta):
    carpeta = exigir_carpeta(carpeta)
    carpetas, archivos = [], []
    with os.scandir(carpeta) as entradas:
        for entrada in entradas:
            if entrada.name.startswith(".") or entrada.is_symlink():
                continue
            if entrada.is_dir():
                carpetas.append({"nombre": entrada.name, "ruta": entrada.path})
            elif entrada.is_file():
                archivos.append({
                    "nombre": entrada.name,
                    "ruta": entrada.path,
                    "tamano": entrada.stat().st_size,
                    "audio": os.path.splitext(entrada.name)[1].lower() in AUDIO,
                })
    orden = lambda e: e["nombre"].lower()
    return {"carpeta": carpeta, "padre": os.path.dirname(carpeta),
            "carpetas": sorted(carpetas, key=orden), "archivos": sorted(archivos, key=orden)}


def duracion(ruta):
    """Pregunta la duración a `afinfo`, una herramienta incluida en macOS."""
    try:
        salida = subprocess.run(["afinfo", ruta], capture_output=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    dato = re.search(rb"estimated duration: ([\d.]+)", salida)
    return float(dato.group(1)) if dato else None


carpeta_temporal = None


def convertir_aiff(ruta):
    """Chrome y Firefox no reproducen AIFF: creamos una copia WAV temporal con macOS."""
    global carpeta_temporal
    with candado:
        carpeta_temporal = carpeta_temporal or tempfile.TemporaryDirectory(prefix="organizador-")
        info = os.stat(ruta)
        huella = hashlib.sha1(f"{ruta}{info.st_size}{info.st_mtime}".encode()).hexdigest()
        wav = os.path.join(carpeta_temporal.name, huella + ".wav")
        if not os.path.exists(wav):
            subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16", ruta, wav],
                           check=True, capture_output=True, timeout=60)
            # Guardamos como mucho 10 para no llenar el disco interno.
            viejos = sorted(Path(carpeta_temporal.name).glob("*.wav"), key=os.path.getmtime)
            for viejo in viejos[:-10]:
                viejo.unlink()
    return wav


def elegir_carpeta():
    """Abre la ventana nativa de macOS para elegir carpeta."""
    resultado = subprocess.run(
        ["osascript", "-e", "activate", "-e",
         'POSIX path of (choose folder with prompt "Elige una carpeta")'],
        capture_output=True, text=True)
    return resultado.stdout.strip().rstrip("/")  # vacío si se cancela


# ---------- Órdenes que envía la pantalla ----------

def estado():
    config = leer_config()
    for favorita in config["favoritas"]:
        favorita["existe"] = os.path.isdir(favorita["ruta"])
    return {"config": config, "historial": historial}


def ejecutar(orden, datos):
    if orden == "organizar":
        return organizar(datos["archivos"], datos["carpeta"], datos["modo"])
    if orden == "deshacer":
        return deshacer()
    if orden == "elegir":
        return {"ruta": elegir_carpeta()}
    with candado_config:
        return cambiar_config(orden, datos)


def cambiar_config(orden, datos):
    config = leer_config()
    if orden == "ajustes":
        if datos.get("modo") in ("mover", "copiar"):
            config["modo"] = datos["modo"]
        if "origen" in datos:
            config["origen"] = exigir_carpeta(datos["origen"])
    elif orden == "favorita":
        anadir_favorita(config, exigir_carpeta(datos["ruta"]))
    elif orden == "quitar":  # solo quita el acceso directo, no borra la carpeta
        config["favoritas"] = [f for f in config["favoritas"] if f["ruta"] != datos["ruta"]]
    elif orden == "subir":
        lista = config["favoritas"]
        i = next((n for n, f in enumerate(lista) if f["ruta"] == datos["ruta"]), 0)
        if i:
            lista[i - 1], lista[i] = lista[i], lista[i - 1]
    elif orden == "preset":
        base = exigir_carpeta(datos["base"])
        config["base_preset"] = base
        for nombre in PRESET:
            ruta = os.path.join(base, nombre)
            os.makedirs(ruta, exist_ok=True)  # crea solo las que falten
            anadir_favorita(config, ruta, nombre)
    else:
        raise ValueError("Orden desconocida")
    guardar_config(config)
    return estado()


# ---------- Servidor web ----------

class Peticion(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # no llenar la Terminal de mensajes

    def responder(self, codigo, cuerpo, tipo="application/json"):
        if tipo == "application/json":
            cuerpo = json.dumps(cuerpo).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(cuerpo)

    def host_valido(self):
        puerto = self.server.server_address[1]
        return self.headers.get("Host") in (f"127.0.0.1:{puerto}", f"localhost:{puerto}")

    def do_GET(self):
        url = urlsplit(self.path)
        consulta = {k: v[0] for k, v in parse_qs(url.query).items()}
        if not self.host_valido():
            return self.responder(403, {"error": "Acceso no permitido"})

        paginas = {"/": "index.html", "/style.css": "style.css", "/app.js": "app.js"}
        if url.path in paginas:
            archivo = CARPETA_APP / "web" / paginas[url.path]
            cuerpo = archivo.read_bytes().replace(b"__CLAVE__", CLAVE.encode()) \
                if url.path == "/" else archivo.read_bytes()
            tipo = mimetypes.guess_type(archivo.name)[0]
            return self.responder(200, cuerpo, f"{tipo}; charset=utf-8")
        if url.path == "/ping":
            return self.responder(200, {"app": "organizador-rapido"})

        if not secrets.compare_digest(consulta.get("clave", ""), CLAVE):
            return self.responder(403, {"error": "Recarga la página (clave caducada)"})
        try:
            if url.path == "/api/estado":
                return self.responder(200, estado())
            if url.path == "/api/listar":
                return self.responder(200, listar(consulta.get("ruta")))
            if url.path == "/api/duracion":
                return self.responder(200, {"segundos": duracion(consulta["ruta"])})
            if url.path == "/audio":
                return self.enviar_audio(consulta["ruta"])
            self.responder(404, {"error": "No existe"})
        except (BrokenPipeError, ConnectionResetError):
            pass  # el navegador cambió de audio a mitad de la descarga
        except Exception as error:
            self.responder(400, {"error": str(error)})

    def do_POST(self):
        clave = self.headers.get("X-Clave", "")
        if not self.host_valido() or not secrets.compare_digest(clave.encode(), CLAVE.encode()):
            return self.responder(403, {"error": "Recarga la página (clave caducada)"})
        try:
            largo = int(self.headers.get("Content-Length", 0))
            datos = json.loads(self.rfile.read(largo) or b"{}")
            orden = urlsplit(self.path).path.replace("/api/", "", 1)
            self.responder(200, ejecutar(orden, datos))
        except Exception as error:
            self.responder(400, {"error": str(error)})

    def enviar_audio(self, ruta):
        extension = os.path.splitext(ruta)[1].lower()
        if extension not in AUDIO:
            raise ValueError("No es un archivo de audio")
        if extension in (".aif", ".aiff"):
            ruta, extension = convertir_aiff(ruta), ".wav"
        tipos = {".wav": "audio/wav", ".mp3": "audio/mpeg",
                 ".flac": "audio/flac", ".m4a": "audio/mp4"}
        total = os.path.getsize(ruta)
        inicio, fin = 0, total - 1
        # "Range" es el navegador pidiendo un trozo, para poder saltar dentro del audio.
        rango = re.match(r"bytes=(\d*)-(\d*)$", self.headers.get("Range", ""))
        if rango and any(rango.groups()):
            a, b = rango.groups()
            if a:
                inicio, fin = int(a), min(int(b), fin) if b else fin
            else:
                inicio = max(total - int(b), 0)
        if total == 0 or inicio > fin:
            return self.responder(416, {"error": "Trozo no válido"})
        self.send_response(206 if rango else 200)
        self.send_header("Content-Type", tipos[extension])
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(fin - inicio + 1))
        if rango:
            self.send_header("Content-Range", f"bytes {inicio}-{fin}/{total}")
        self.end_headers()
        with open(ruta, "rb") as f:
            f.seek(inicio)
            quedan = fin - inicio + 1
            while quedan > 0:
                trozo = f.read(min(65536, quedan))
                if not trozo:
                    break
                self.wfile.write(trozo)
                quedan -= len(trozo)


def main():
    direccion = f"http://127.0.0.1:{PUERTO}"
    abrir = "--sin-navegador" not in sys.argv
    try:
        servidor = ThreadingHTTPServer(("127.0.0.1", PUERTO), Peticion)
    except OSError:
        print(f"Ya hay algo usando el puerto {PUERTO}: abro {direccion}")
        print("Si no es el organizador, cierra ese programa y vuelve a probar.")
        if abrir:
            webbrowser.open(direccion)
        return
    print(f"Organizador Rápido en {direccion}")
    print("Para cerrarlo: cierra esta ventana o pulsa Ctrl+C.")
    if abrir:
        webbrowser.open(direccion)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nHasta luego.")
    finally:
        servidor.server_close()
        if carpeta_temporal:
            carpeta_temporal.cleanup()


if __name__ == "__main__":
    main()
