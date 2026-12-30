const $ = (id) => document.getElementById(id);
const CLAVE = document.querySelector('meta[name="clave"]').content;
const TECLAS = "1234567890qwertyuiop";
const audio = $("audio");

let config = { favoritas: [], modo: "mover", origen: "" };
let vista = { carpeta: "", padre: "", carpetas: [], archivos: [] };
let elegidos = new Set(); // rutas seleccionadas
let actual = -1;          // posición del archivo "activo" en la lista
let ocupado = false;      // evita lanzar dos movimientos a la vez
const duraciones = new Map();

// ---------- Hablar con el servidor ----------

async function pedir(orden, datos, parametros = {}) {
  const url = `/api/${orden}?` + new URLSearchParams({ clave: CLAVE, ...parametros });
  const opciones = datos && {
    method: "POST",
    headers: { "X-Clave": CLAVE },
    body: JSON.stringify(datos),
  };
  const respuesta = await fetch(url, opciones || {});
  const json = await respuesta.json();
  if (!respuesta.ok) throw new Error(json.error);
  return json;
}

let temporizador;
function avisar(texto) {
  $("aviso").textContent = texto;
  $("aviso").classList.add("visible");
  clearTimeout(temporizador);
  temporizador = setTimeout(() => $("aviso").classList.remove("visible"), 3500);
}

// Envuelve una acción para que los errores se vean en pantalla.
const seguro = (funcion) => async (...args) => {
  try { await funcion(...args); }
  catch (error) {
    avisar(error instanceof TypeError ? "El servidor está cerrado. Vuelve a abrir la app." : error.message);
  }
};

// ---------- Pintar la pantalla ----------

function elemento(etiqueta, clase, texto) {
  const el = document.createElement(etiqueta);
  if (clase) el.className = clase;
  if (texto !== undefined) el.textContent = texto; // textContent: los nombres nunca se ejecutan
  return el;
}

function tamano(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 ** 2) return `${(bytes / 1024).toFixed(0)} KB`;
  if (bytes < 1024 ** 3) return `${(bytes / 1024 ** 2).toFixed(1)} MB`;
  return `${(bytes / 1024 ** 3).toFixed(2)} GB`;
}

function tiempo(segundos) {
  if (segundos == null) return "–";
  if (segundos < 60) return `${segundos.toFixed(1)} s`;
  const t = Math.round(segundos);
  return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`;
}

// Las duraciones se piden solo para las filas visibles, de una en una.
let cola = [], midiendo = false;
const observador = new IntersectionObserver((entradas) => {
  for (const e of entradas) {
    if (!e.isIntersecting) continue;
    observador.unobserve(e.target);
    cola.push(e.target);
  }
  medir();
});

async function medir() {
  if (midiendo) return;
  midiendo = true;
  while (cola.length) {
    const celda = cola.shift();
    if (!celda.isConnected) continue;
    const ruta = celda.dataset.ruta;
    try {
      const { segundos } = await pedir("duracion", null, { ruta });
      duraciones.set(ruta, segundos);
      celda.textContent = tiempo(segundos);
    } catch { celda.textContent = "–"; }
  }
  midiendo = false;
}

function pintarLista() {
  cola = [];
  observador.disconnect();
  const filas = vista.carpetas.map((c) => {
    const li = elemento("li");
    li.append(elemento("span", "nombre", `📁 ${c.nombre}`));
    li.ondblclick = () => abrir(c.ruta);
    li.title = "Doble clic para entrar";
    return li;
  });
  vista.archivos.forEach((a, i) => {
    const li = elemento("li");
    li.dataset.i = i;
    li.draggable = true;
    li.title = a.nombre;
    const celda = elemento("span", "dato", a.audio ? "…" : "");
    if (a.audio) {
      celda.dataset.ruta = a.ruta;
      if (duraciones.has(a.ruta)) celda.textContent = tiempo(duraciones.get(a.ruta));
      else observador.observe(celda);
    }
    li.append(elemento("span", "nombre", `${a.audio ? "♪" : "·"} ${a.nombre}`),
              celda, elemento("span", "dato", tamano(a.tamano)));
    li.onclick = (e) => elegir(i, e);
    li.ondragstart = (e) => {
      if (!elegidos.has(a.ruta)) elegir(i, {}, false);
      e.dataTransfer.setData("text/plain", "organizador");
    };
    filas.push(li);
  });
  $("lista").replaceChildren(...filas);
  marcar();
}

function marcar() {
  for (const li of $("lista").querySelectorAll("li[data-i]")) {
    const i = Number(li.dataset.i);
    li.classList.toggle("elegido", elegidos.has(vista.archivos[i].ruta));
    li.classList.toggle("actual", i === actual);
    if (i === actual) li.scrollIntoView({ block: "nearest" });
  }
  const total = vista.archivos.length;
  $("resumen").textContent = vista.carpeta
    ? `${vista.carpeta} — ${total} archivos${elegidos.size > 1 ? `, ${elegidos.size} seleccionados` : ""}`
    : "Elige una carpeta para empezar";
}

function pintarDestinos() {
  $("destinos").replaceChildren(...config.favoritas.map((f, i) => {
    const li = elemento("li", f.existe ? "" : "falta");
    li.title = f.existe ? f.ruta : `No encontrada: ${f.ruta}`;
    const subir = elemento("button", "", "▲");
    const quitar = elemento("button", "", "✕");
    subir.title = "Subir (cambia su número)";
    quitar.title = "Quitar de la lista (no borra la carpeta)";
    subir.onclick = seguro(async (e) => { e.stopPropagation(); aplicar(await pedir("subir", { ruta: f.ruta })); });
    quitar.onclick = seguro(async (e) => { e.stopPropagation(); aplicar(await pedir("quitar", { ruta: f.ruta })); });
    li.append(elemento("kbd", "", (TECLAS[i] || "").toUpperCase()),
              elemento("span", "nombre", f.nombre), subir, quitar);
    li.onclick = () => enviar(f);
    li.ondragover = (e) => { e.preventDefault(); li.classList.add("encima"); };
    li.ondragleave = () => li.classList.remove("encima");
    li.ondrop = (e) => {
      e.preventDefault();
      li.classList.remove("encima");
      if (e.dataTransfer.getData("text/plain") === "organizador") enviar(f);
    };
    return li;
  }));
}

function pintarRegistro(historial) {
  const lineas = [];
  for (const accion of [...historial].reverse()) {
    for (const a of accion.archivos) {
      const carpeta = a.destino.split("/").slice(-2, -1)[0];
      const nombre = a.destino.split("/").pop();
      const li = elemento("li", "", `${accion.hora} · ${accion.modo === "mover" ? "Movido" : "Copiado"}: ${nombre} → ${carpeta}`);
      li.title = `${a.origen}\n→ ${a.destino}`;
      lineas.push(li);
    }
  }
  $("registro").replaceChildren(...lineas);
}

function aplicar(estado) {
  config = estado.config;
  for (const b of $("modo").children) b.classList.toggle("activo", b.dataset.modo === config.modo);
  if (document.activeElement !== $("base-preset")) $("base-preset").value = config.base_preset;
  pintarDestinos();
  pintarRegistro(estado.historial);
}

const refrescarEstado = async () => aplicar(await pedir("estado"));

// ---------- Carpeta origen y selección ----------

async function cargar(ruta) {
  vista = await pedir("listar", null, { ruta });
  elegidos.clear();
  actual = -1;
  $("origen").value = vista.carpeta;
  pintarLista();
}

const abrir = seguro(async (ruta) => {
  detener();
  await cargar(ruta);
  aplicar(await pedir("ajustes", { origen: vista.carpeta }));
});

function elegir(i, evento = {}, sonar = true) {
  const ruta = vista.archivos[i].ruta;
  if (evento.shiftKey && actual >= 0) {
    const [desde, hasta] = [actual, i].sort((a, b) => a - b);
    for (let n = desde; n <= hasta; n++) elegidos.add(vista.archivos[n].ruta);
  } else if (evento.metaKey || evento.ctrlKey) {
    elegidos.has(ruta) ? elegidos.delete(ruta) : elegidos.add(ruta);
  } else {
    elegidos = new Set([ruta]);
  }
  actual = i;
  marcar();
  if (sonar && !evento.shiftKey && !evento.metaKey && !evento.ctrlKey) reproducir(vista.archivos[i]);
}

// ---------- Reproductor ----------

function detener() {
  audio.pause();
  audio.removeAttribute("src");
  audio.load();
  $("sonando").textContent = "Nada sonando";
}

function reproducir(archivo) {
  if (!archivo || !archivo.audio) return detener();
  audio.src = "/audio?" + new URLSearchParams({ clave: CLAVE, ruta: archivo.ruta });
  $("sonando").textContent = archivo.nombre;
  audio.play().catch((e) => {
    // AbortError = has cambiado de archivo antes de que empezara: no es un fallo.
    if (e.name !== "AbortError") avisar("No se pudo reproducir. Pulsa Espacio.");
  });
}

function alternar() {
  if (!audio.getAttribute("src")) reproducir(vista.archivos[actual]);
  else if (audio.paused) audio.play().catch(() => {});
  else audio.pause();
}

// ---------- Mover, copiar y deshacer ----------

const enviar = seguro(async (favorita) => {
  const archivos = vista.archivos.filter((a) => elegidos.has(a.ruta)).map((a) => a.ruta);
  if (!archivos.length) return avisar("Primero selecciona un archivo");
  if (ocupado) return avisar("Espera: todavía estoy con el anterior");
  ocupado = true;
  try {
    const modo = config.modo;
    const primero = vista.archivos.findIndex((a) => elegidos.has(a.ruta));
    const ultimo = vista.archivos.findLastIndex((a) => elegidos.has(a.ruta));
    detener();
    const { hechos, errores } = await pedir("organizar", { archivos, carpeta: favorita.ruta, modo });
    const enviados = new Set(hechos.map((h) => h.origen));

    // Avance automático: al mover, el siguiente ocupa el hueco; al copiar, saltamos.
    await cargar(vista.carpeta);
    const siguiente = Math.min(modo === "mover" ? primero : ultimo + 1, vista.archivos.length - 1);
    if (enviados.size && siguiente >= 0) elegir(siguiente);
    await refrescarEstado();

    const verbo = modo === "mover" ? "Movidos" : "Copiados";
    avisar([enviados.size ? `${verbo} ${enviados.size} → ${favorita.nombre}` : "", ...errores]
      .filter(Boolean).join("\n"));
  } finally { ocupado = false; }
});

const deshacer = seguro(async () => {
  if (ocupado) return;
  ocupado = true;
  try {
    detener();
    const { restaurados, errores } = await pedir("deshacer", {});
    if (vista.carpeta) {
      await cargar(vista.carpeta);
      const i = vista.archivos.findIndex((a) => restaurados.includes(a.ruta));
      if (i >= 0) elegir(i);
    }
    await refrescarEstado();
    avisar([`Deshecho: ${restaurados.length} archivo(s)`, ...errores].join("\n"));
  } finally { ocupado = false; }
});

// ---------- Botones y teclado ----------

const elegirCarpeta = async () => (await pedir("elegir", {})).ruta;

$("form-origen").onsubmit = (e) => { e.preventDefault(); $("origen").blur(); abrir($("origen").value); };
$("btn-elegir-origen").onclick = seguro(async () => {
  const ruta = await elegirCarpeta();
  if (ruta) await abrir(ruta);
});
$("form-destino").onsubmit = seguro(async (e) => {
  e.preventDefault();
  aplicar(await pedir("favorita", { ruta: $("destino").value }));
  $("destino").value = "";
  $("destino").blur();
});
$("btn-elegir-destino").onclick = seguro(async () => {
  const ruta = await elegirCarpeta();
  if (ruta) aplicar(await pedir("favorita", { ruta }));
});
$("btn-preset").onclick = seguro(async () => {
  aplicar(await pedir("preset", { base: $("base-preset").value }));
  avisar("Preset añadido");
});
for (const boton of $("modo").children) {
  boton.onclick = seguro(async () => aplicar(await pedir("ajustes", { modo: boton.dataset.modo })));
}
$("btn-deshacer").onclick = deshacer;
$("btn-arriba").onclick = () => vista.padre && abrir(vista.padre);
$("btn-recargar").onclick = seguro(async () => {
  if (vista.carpeta) await cargar(vista.carpeta);
  await refrescarEstado();
});

// Que un botón pulsado no se quede "enfocado" y capture Espacio o Enter.
document.addEventListener("click", (e) => e.target.closest("button, summary")?.blur());

document.addEventListener("keydown", (e) => {
  if (e.target.matches("input")) return; // escribiendo una ruta
  const mando = e.metaKey || e.ctrlKey;
  const tecla = e.key.toLowerCase();

  if (mando && tecla === "z") {
    e.preventDefault();
    if (!e.repeat) deshacer();
  } else if (mando && tecla === "a") {
    e.preventDefault();
    elegidos = new Set(vista.archivos.map((a) => a.ruta));
    marcar();
  } else if (mando || e.altKey) {
    return; // el resto de atajos son del navegador
  } else if (e.code === "Space") {
    e.preventDefault();
    if (!e.repeat) alternar();
  } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    const paso = e.key === "ArrowDown" ? 1 : -1;
    const i = Math.max(0, Math.min(actual + paso, vista.archivos.length - 1));
    if (vista.archivos.length) elegir(i, { shiftKey: e.shiftKey });
  } else {
    const favorita = config.favoritas[TECLAS.indexOf(tecla)];
    if (tecla.length === 1 && favorita && !e.repeat) enviar(favorita);
  }
});

// ---------- Arranque ----------

seguro(async () => {
  await refrescarEstado();
  if (config.origen) await cargar(config.origen);
})();
