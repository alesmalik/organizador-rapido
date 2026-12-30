# Organizador Rápido

App local para organizar audios (y cualquier archivo) arrastrando o con el teclado.
Sin instalar nada y sin internet.

## Qué necesitas
Un Mac con Python 3 (compruébalo en Terminal con `python3 --version`).

## Descargar
```
git clone https://github.com/alesmalik/organizador-rapido.git
```
Si bajas el ZIP en vez de usar `git clone`, macOS puede bloquear el lanzador la primera
vez: permítelo en Ajustes del Sistema → Privacidad y seguridad.

## Abrir
Doble clic en `abrir_organizador.command`. Se abre una ventana de Terminal (es el
"motor" de la app; déjala abierta) y luego tu navegador. Para apagarla, cierra esa ventana.

Si macOS pide permiso para que Terminal acceda al disco externo, acéptalo.

## Usar
1. **Elegir carpeta…** o pega una ruta: es la carpeta que vas a ordenar.
2. Añade destinos con **+ Añadir carpeta…** o con **Preset de mi librería** (escribe
   antes la ruta de tu librería).
3. Haz clic en un audio para oírlo y envíalo con su número, o arrástralo al destino.

| Atajo | Acción |
|---|---|
| `Espacio` | Reproducir / pausar |
| `↑` `↓` | Archivo anterior / siguiente |
| `1`–`9`, `0` | Enviar a ese destino (el 11º es `Q`, el 12º `W`…) |
| `⌘`+clic, `⇧`+clic, `⌘A` | Seleccionar varios |
| `⌘Z` / `Ctrl+Z` | Deshacer |

Doble clic en una subcarpeta para entrar; `↑` (botón) para salir.

## Seguridad
- Nunca sobrescribe: añade `_1`, `_2`…
- Entre discos distintos, copia, comprueba el tamaño y solo entonces borra el original.
- Deshacer una copia borra la copia solo si no ha cambiado y el original sigue ahí.
- El registro y el deshacer duran mientras la app esté encendida.

## Las partes
| Archivo | Qué es |
|---|---|
| `app.py` | El motor (Python): lee carpetas, mueve, copia, deshace |
| `web/index.html` | La estructura de la pantalla |
| `web/style.css` | Los colores y el diseño |
| `web/app.js` | Lo que pasa al hacer clic, arrastrar o pulsar teclas |
| `config.json` | Tus favoritas (se crea solo; no se sube a Git) |
| `config.example.json` | Ejemplo vacío del formato de `config.json` |
| `abrir_organizador.command` | El botón de encendido |
| `test_app.py` | Pruebas automáticas: `python3 -m unittest -v` |
| `CLAUDE.md` | Las reglas que sigue Claude al modificar el proyecto |

## Límites
- Mueve archivos, no carpetas enteras.
- Se arrastra dentro de la app, no desde Finder.
- Los AIFF se convierten a un WAV temporal para poder oírlos (el original no cambia).
- Al mover entre discos se conservan las fechas, pero pueden perderse las etiquetas de Finder.
