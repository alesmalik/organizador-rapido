# Reglas del proyecto: Organizador Rápido

Quien usa este proyecto está aprendiendo a programar desde cero.

## Simplicidad
- Solo la librería estándar de Python + HTML, CSS y JavaScript sin frameworks.
- Nada de Electron, Node.js, `pip install` ni recursos de internet (CDN, fuentes, iconos).
- Queda poco espacio en el disco interno: no añadir dependencias ni generar archivos grandes.
- Pocos archivos, funciones cortas y nombres claros en español.
- Comentarios breves que expliquen el porqué.
- Explicar cada cambio en español claro, sin jerga sin definir.

## Seguridad de los archivos (no negociable)
- Nunca sobrescribir: si el nombre existe, añadir `_1`, `_2`...
- Nunca borrar un original sin tener antes una copia completa y comprobada.
- El servidor solo escucha en `127.0.0.1` y exige la clave de sesión.
- Probar siempre con archivos inventados en una carpeta temporal, nunca con la librería real.

## Comandos
- Abrir la app: doble clic en `abrir_organizador.command`
- Probar: `python3 -m unittest -v`

## Mapa
- `app.py`: servidor y operaciones con archivos
- `web/`: la pantalla (`index.html`, `style.css`, `app.js`)
- `config.json`: carpetas favoritas (personal, no se sube a Git)
