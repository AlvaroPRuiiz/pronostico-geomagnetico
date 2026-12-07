"use strict";

const el = id => document.getElementById(id);
const texto = (id, valor) => { el(id).textContent = valor; };
const numero = (valor, decimales = 2) => valor == null ? "—" : Number(valor).toLocaleString("es-ES", {
  minimumFractionDigits: decimales, maximumFractionDigits: decimales
});
const fecha = new Intl.DateTimeFormat("es-ES", { timeZone: "UTC", day: "numeric", month: "short",
  hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
const sello = marca => marca ? marca.slice(0, 19).replace("T", " ") + " UTC" : "—";
// Tabla fija de rangos, fijada a mano con la validación (2024-2025): rango de Kp
// real observado en esa validación para cada tramo de previsión.
const RANGOS_RIESGO = [
  { desde: 4, hasta: 4.5, bajo: 2.67, alto: 5.67 },
  { desde: 4.5, hasta: 5, bajo: 3.33, alto: 6.67 },
  { desde: 5, hasta: 6, bajo: 3, alto: 7 },
  { desde: 6, hasta: Infinity, bajo: 4.33, alto: 8.67 },
];
const tramoRiesgo = kp => typeof kp === "number" && kp >= 4
  ? RANGOS_RIESGO.find(t => kp >= t.desde && kp < t.hasta) : null;
const intervalo = (inicio, fin) => inicio && fin
  ? fecha.format(new Date(inicio)) + " – " + fecha.format(new Date(fin)) + " UTC" : "—";
const horasMinutos = segundos => {
  if (segundos == null) return "—";
  const min = Math.floor(segundos / 60);
  if (min < 1) return Math.floor(segundos) + " s";
  return min >= 60 ? Math.floor(min / 60) + " h " + min % 60 + " min" : min + " min";
};
const motivos = {
  fuente_no_disponible: "No se pudo consultar la fuente. Vuelve a intentarlo.",
  datos_incompletos: "GFZ aún no contiene los bloques de Kp que necesita el modelo (hasta nueve bloques históricos, según el modo). Vuelve a consultar tras unos minutos.",
  datos_caducados: "El último bloque encontrado cerró hace más de tres horas.",
  cambio_bloque: "Empezó el bloque durante la consulta. Actualiza para calcular el siguiente.",
  modelo_no_disponible: "El modelo local no está cargado.",
  reloj_inconsistente: "El reloj del servidor cambió durante la consulta. Vuelve a intentarlo.",
  inferencia_invalida: "El modelo devolvió un valor fuera de la escala de Kp.",
  archivo_omni_invalido: "El archivo OMNI no se pudo procesar.",
  ventanas_omni_incompletas: "El archivo falta o no tiene ventanas completas para ese día."
};

const PLAZO_LECTURA_MS = 30000, PLAZO_EMISION_MS = 90000;  // 90 s cubre el arranque en frío de Render

async function api(url, method = "GET") {
  // Sin plazo, una petición colgada dejaría el botón deshabilitado y el refresco automático parado.
  const control = new AbortController();
  const plazo = setTimeout(() => control.abort(), method === "GET" ? PLAZO_LECTURA_MS : PLAZO_EMISION_MS);
  try {
    const respuesta = await fetch(url, { method, signal: control.signal });
    if (!respuesta.ok) {
      const datos = await respuesta.json().catch(() => ({}));
      throw new Error(typeof datos.detail === "string" ? datos.detail : "Error HTTP " + respuesta.status + ".");
    }
    return await respuesta.json();
  } catch (error) {
    if (error && error.name === "AbortError") throw new Error("El servidor tardó demasiado en responder. Inténtalo de nuevo.");
    throw error;
  } finally {
    clearTimeout(plazo);
  }
}

async function accion(boton, estado, ejecutar, inicio = "Consultando…") {
  boton.disabled = true;
  if (estado) texto(estado, inicio);
  try { await ejecutar(); }
  catch (error) { if (estado) texto(estado, error.message); }
  finally { boton.disabled = false; }
}

function badge(id, leyenda, estado) {
  texto(id, leyenda);
  el(id).dataset.estado = estado;
}

function nodo(etiqueta, valor) {
  const elemento = document.createElement(etiqueta);
  if (valor !== undefined) elemento.textContent = valor;
  return elemento;
}

const SERIES = [
  { campo: "kp_persistencia", etiqueta: "Persistencia", color: "#3d5264", trazo: [5, 5] },
  { campo: "kp_observado", etiqueta: "Observado", color: "#714312", trazo: [] },
  { campo: "kp_previsto", etiqueta: "Previsto", color: "#26564c", trazo: [] }
];

function grafica(id, filas, campos = SERIES) {
  const area = el(id);
  area.resize?.disconnect();
  area.replaceChildren();
  const dispersion = area.dataset.grafica === "dispersion";
  const datos = dispersion ? filas.filter(r => r.kp_observado != null && r.kp_previsto != null) : filas;
  if (!datos.some(r => campos.some(c => r[c.campo] != null))) {
    const aviso = nodo("p", "Sin valores para mostrar en este periodo.");
    aviso.className = "vacio";
    area.append(aviso);
    return;
  }
  const figura = nodo("figure");
  const canvas = nodo("canvas");
  canvas.tabIndex = 0;
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", dispersion ? "Kp observado frente a previsto. Usa las flechas para recorrer puntos."
    : "Serie temporal UTC de Kp. Usa las flechas para recorrer bloques.");
  const info = nodo("output", "Pasa el cursor o usa ← → para consultar los valores.");
  figura.append(canvas, info);
  area.append(figura);
  const ctx = canvas.getContext("2d");
  const tiempos = datos.map(r => Date.parse(r.objetivo_inicio));
  let seleccion = -1;
  let posiciones = [];

  function dibujar() {
    const w = canvas.clientWidth, h = canvas.clientHeight, escala = devicePixelRatio || 1;
    if (!w || !h) return;
    canvas.width = w * escala;
    canvas.height = h * escala;
    ctx.scale(escala, escala);
    const l = 33, d = w - 19, t = 14, b = h - 35;
    const y = kp => b - (b - t) * kp / 9;
    const desde = tiempos[0], hasta = tiempos.at(-1);
    const desplazamiento = k => l + (d - l) * k;
    const xt = ms => desplazamiento(hasta === desde ? .5 : (ms - desde) / (hasta - desde));
    const xo = kp => desplazamiento(kp / 9);
    posiciones = datos.map((r, i) => dispersion ? [xo(r.kp_observado), y(r.kp_previsto)] : [xt(tiempos[i]), 0]);
    ctx.font = "12px ui-monospace, Consolas, monospace";
    ctx.fillStyle = "#344f52";
    ctx.textAlign = "right";
    for (const kp of [0, 3, 5, 7, 9]) {
      ctx.strokeStyle = kp === 5 ? "#9c7655" : "#a2b4ac";
      ctx.setLineDash(kp === 5 ? [3, 3] : []);
      ctx.beginPath(); ctx.moveTo(l, y(kp)); ctx.lineTo(d, y(kp)); ctx.stroke();
      ctx.fillText(String(kp), l - 6, y(kp) + 3);
    }
    ctx.setLineDash([]);
    ctx.textAlign = "center";
    if (dispersion) {
      for (const kp of [0, 3, 6, 9]) ctx.fillText(String(kp), xo(kp), b + 14);
      ctx.fillText("Kp observado", (l + d) / 2, b + 28);
      ctx.textAlign = "left";
      ctx.fillText("Kp previsto", l + 8, t + 11);
      ctx.strokeStyle = "#3d5264";
      ctx.setLineDash([4, 4]);
      ctx.beginPath(); ctx.moveTo(xo(0), y(0)); ctx.lineTo(xo(9), y(9)); ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = "#26564caa";
      for (const [x, v] of posiciones) {
        ctx.beginPath(); ctx.arc(x, v, 3.4, 0, Math.PI * 2); ctx.fill();
      }
    } else {
      const estrecho = w < 560;
      const etiquetas = hasta === desde ? [desde] : estrecho ? [desde, hasta] : [desde, (desde + hasta) / 2, hasta];
      etiquetas.forEach((ms, i) => {
        ctx.textAlign = etiquetas.length === 1 ? "center" : i === 0 ? "left" : etiquetas.length === 3 && i === 1 ? "center" : "right";
        ctx.fillText(fecha.format(new Date(ms)), xt(ms), b + 18);
      });
      for (const c of campos) {
        ctx.lineWidth = 1.7;
        ctx.strokeStyle = ctx.fillStyle = c.color;
        ctx.setLineDash(c.trazo);
        let anterior = null;
        datos.forEach((r, i) => {
          const valor = r[c.campo];
          if (valor == null) { anterior = null; return; }
          const x = posiciones[i][0], v = y(valor);
          if (anterior && tiempos[i] - anterior[2] <= 10800000) {
            ctx.beginPath(); ctx.moveTo(anterior[0], anterior[1]); ctx.lineTo(x, v); ctx.stroke();
          }
          if (datos.length < 60 || !anterior) {
            ctx.beginPath(); ctx.arc(x, v, 2.9, 0, Math.PI * 2); ctx.fill();
          }
          anterior = [x, v, tiempos[i]];
        });
        ctx.setLineDash([]);
      }
    }
    if (seleccion >= 0) {
      ctx.strokeStyle = "#202e30";
      ctx.lineWidth = 1;
      const [x, v] = posiciones[seleccion];
      ctx.beginPath();
      if (dispersion) ctx.arc(x, v, 6, 0, 2 * Math.PI);
      else { ctx.moveTo(x, t); ctx.lineTo(x, b); }
      ctx.stroke();
    }
  }

  function seleccionar(i) {
    seleccion = i;
    const fila = datos[i];
    const partes = campos.filter(c => fila[c.campo] != null).map(c => c.etiqueta + " " + numero(fila[c.campo]));
    info.textContent = fecha.format(new Date(tiempos[i])) + " UTC · " + (partes.join(" · ") || "sin dato");
    dibujar();
  }
  canvas.addEventListener("pointermove", evento => {
    const rect = canvas.getBoundingClientRect();
    const x = evento.clientX - rect.left, y = evento.clientY - rect.top;
    const distancia = ([px, py]) => dispersion ? Math.hypot(px - x, py - y) : Math.abs(px - x);
    const i = posiciones.reduce((mejor, punto, indice) =>
      distancia(punto) < distancia(posiciones[mejor]) ? indice : mejor, 0);
    if (i !== seleccion) seleccionar(i);
  });
  canvas.addEventListener("keydown", evento => {
    if (!["ArrowLeft", "ArrowRight"].includes(evento.key)) return;
    evento.preventDefault();
    const i = seleccion < 0 ? 0 : seleccion + (evento.key === "ArrowRight" ? 1 : -1);
    seleccionar(Math.max(0, Math.min(datos.length - 1, i)));
  });
  area.resize = new ResizeObserver(dibujar);
  area.resize.observe(canvas);
  dibujar();
}

function filaTabla(contenedor, celdas) {
  const fila = nodo("tr");
  for (const celda of celdas) {
    const td = nodo("td");
    if (celda instanceof Node) td.append(celda);
    else td.textContent = celda;
    fila.append(td);
  }
  contenedor.append(fila);
}

function estadoObservacion(r) {
  if (r.estado === "disponible") return "Kp " + numero(r.kp_observado) + " · " +
    (r.calidad === "def" ? "definitivo" : "provisional") + " · " + sello(r.objetivo_inicio);
  return {
    bloque_abierto: "El bloque sigue abierto.",
    observacion_pendiente: "GFZ aún no ofrece un valor válido para ese bloque.",
    fuente_no_disponible: "GFZ no está disponible."
  }[r.estado] || "Observación no disponible.";
}

let vencimiento;
let resumenPedido = null;
// El pronóstico se muestra primero. El texto lo redacta Groq aparte y, si falla,
// llega una plantilla local; el Kp nunca depende de este paso.
function cargarResumen(r) {
  const caja = el("resumen-ia");
  if (r.estado !== "emitido" || !r.auditoria_id) { resumenPedido = null; caja.hidden = true; return; }
  if (resumenPedido === r.auditoria_id) return;
  const id = r.auditoria_id;
  resumenPedido = id;
  texto("resumen-ia-texto", "Generando resumen…");
  texto("resumen-ia-origen", "");
  caja.hidden = false;
  api("/api/pronosticos/" + id + "/resumen").then(x => {
    if (resumenPedido !== id) return; // llegó tarde: ya hay otro pronóstico en pantalla
    texto("resumen-ia-texto", x.texto);
    texto("resumen-ia-origen", x.generado_con_ia ? "(generado con IA: Groq)" : "(texto de plantilla local, sin IA)");
    caja.hidden = false;
  }).catch(() => { if (resumenPedido === id) { resumenPedido = null; caja.hidden = true; } });
}

function mostrarDirecto(r) {
  clearTimeout(vencimiento);
  cargarResumen(r);
  const valido = r.estado === "emitido";
  const sinViento = r.modo_modelo === "kp_ampliado";
  texto("nota-ventana", "B es el próximo bloque completo. Entradas: Kp de bloques cerrados y viento solar de L1 en vivo." +
    (sinViento ? " Ahora mismo el viento no llega completo: respaldo con Kp ampliado." : ""));
  // La línea de riesgo solo aparece con previsión vigente de 4 o más: mismo
  // sitio y estilo que la nota de la ventana, sin elementos nuevos.
  const tramo = valido ? tramoRiesgo(r.kp_previsto) : null;
  el("nota-riesgo").hidden = !tramo;
  if (tramo) texto("nota-riesgo-texto", "con una previsión como esta, en la validación 2024-2025 el Kp real quedó entre " +
    numero(tramo.bajo, 1) + " y " + numero(tramo.alto, 1) + " (rango observado, no una garantía).");
  badge("estado-pronostico", valido ? "Emitido" : "Sin pronóstico", valido ? "bueno" : "aviso");
  texto("kp-operativo", numero(r.kp_previsto));
  texto("intervalo", intervalo(r.objetivo_inicio, r.objetivo_fin));
  texto("anticipo", horasMinutos(r.anticipacion_segundos));
  texto("emision", sello(r.emision));
  texto("fuente", r.fuente || "GFZ Potsdam · observatorios terrestres");
  texto("ventana", intervalo(r.ventana_inicio, r.ventana_fin));
  const conViento = !sinViento && Boolean(r.ventana_viento_inicio && r.ventana_viento_fin);
  el("fila-viento").hidden = !conViento;
  if (conViento) texto("ventana-viento", intervalo(r.ventana_viento_inicio, r.ventana_viento_fin));
  texto("recepcion", sello(r.recepcion));
  el("fila-edad").hidden = r.antiguedad_segundos == null;
  if (r.antiguedad_segundos != null) texto("edad", horasMinutos(r.antiguedad_segundos));
  badge("cobertura", (r.bloques_validos ?? "—") + "/" + (r.bloques_esperados ?? "—") + " bloques", valido ? "bueno" : "aviso");
  texto("mensaje-pronostico", valido ? "Persistencia al emitir: Kp " + numero(r.kp_persistencia) + ". La observación llegará tras el cierre."
    : motivos[r.motivo] || "Pronóstico no disponible.");
  el("mensaje-pronostico").dataset.estado = valido ? "bueno" : "aviso";
  const marcador = el("marcador");
  marcador.hidden = !valido;
  const posicion = valido ? (100 * r.kp_previsto / 9) + "%" : "0%";
  marcador.parentElement.style.setProperty("--kp-position", posicion);
  if (valido) {
    marcador.style.left = posicion;
    texto("marcador-valor", numero(r.kp_previsto));
    vencimiento = setTimeout(() => {
      badge("estado-pronostico", "Bloque iniciado", "aviso");
      resumenPedido = null;  // invalida un resumen pendiente: ya no hay pronóstico vigente
      el("resumen-ia").hidden = true;
      texto("kp-operativo", "—");
      texto("anticipo", "—");
      marcador.hidden = true;
      marcador.parentElement.style.setProperty("--kp-position", "0%");
      el("nota-riesgo").hidden = true;
      el("mensaje-pronostico").dataset.estado = "aviso";
      texto("mensaje-pronostico", "El intervalo mostrado ya empezó. Se calculará el próximo en cuanto GFZ publique el bloque cerrado.");
    }, Math.max(0, Date.parse(r.objetivo_inicio) - Date.now()));
  }
  el("mediciones").hidden = !valido;
  el("lista-mediciones").replaceChildren(...(r.mediciones || []).map(m => nodo("li",
    intervalo(m.inicio, m.fin) + " · Kp " + numero(m.kp) + (m.calidad === "def" ? " definitivo" : " provisional"))));
}

const metricas = [["MAE", "mae"], ["RMSE", "rmse"], ["R²", "r2"], ["MAE en tormentas", "mae_tormentas"],
  ["Precisión", "precision"], ["Recall", "recall"], ["F1", "f1"]];
/* Precisión, recall y F1 no se pueden calcular sin casos: se muestra "—" en vez de 0,000. */
function valorMetrica(k, met) {
  const [[, fp], [fn, vp]] = met.matriz;
  const indefinida = {precision: vp + fp === 0, recall: vp + fn === 0, f1: 2 * vp + fp + fn === 0};
  return indefinida[k] ? "—" : numero(met[k], 3);
}
function pintarMetricas(id, c, operativo = false) {
  const contenedor = el(id);
  contenedor.replaceChildren();
  if (!c.modelo) {
    if (operativo && c.esperados) contenedor.append(nodo("p", "Cobertura de observación: 0/" + c.esperados + " bloques cerrados (0,0 %)."));
    return;
  }
  contenedor.append(nodo("h3", operativo ? "Métricas de los pares disponibles" : "Métricas en todo el periodo"));
  const recuento = c.bloques + "/" + c.esperados + " bloques comunes · " + numero(c.cobertura * 100, 1) +
    (operativo ? " % de cobertura de observación · " : " % de cobertura · ") + c.modelo.tormentas + " tormentas observadas (Kp ≥ 5)";
  contenedor.append(nodo("p", recuento));
  const comparacion = nodo("div");
  comparacion.className = "metric-bars";
  const escalas = [["Error medio global", "mae"], ["Error medio en tormentas", "mae_tormentas"]];
  const maximo = Math.max(1, ...escalas.flatMap(([, k]) => [c.modelo[k], c.persistencia[k]]));
  for (const [titulo, k] of escalas) {
    const grupo = nodo("div");
    grupo.append(nodo("h4", titulo));
    for (const [nombre, valor, clase] of [
      ["Modelo", c.modelo[k], "boosting"], ["Persistencia", c.persistencia[k], "persistencia"]
    ]) {
      const barra = nodo("div");
      barra.className = "metric-bar " + clase;
      const carril = nodo("div"), relleno = nodo("span");
      carril.className = "metric-rail";
      carril.setAttribute("aria-hidden", "true");
      relleno.style.width = valor == null ? "0%" : (100 * valor / maximo) + "%";
      carril.append(relleno);
      barra.append(nodo("span", nombre), carril, nodo("strong", numero(valor, 3)));
      grupo.append(barra);
    }
    comparacion.append(grupo);
  }
  contenedor.append(comparacion);
  const tabla = nodo("table");
  const cabeza = nodo("thead"), cabecera = nodo("tr"), cuerpo = nodo("tbody");
  tabla.append(cabeza, cuerpo);
  cabeza.append(cabecera);
  for (const valor of ["Método", ...metricas.map(m => m[0]), "VN / FP / FN / VP"]) {
    const th = nodo("th", valor); th.scope = "col"; cabecera.append(th);
  }
  for (const [nombre, met] of [["Modelo", c.modelo], ["Persistencia", c.persistencia]]) {
    filaTabla(cuerpo, [nombre, ...metricas.map(([, k]) => valorMetrica(k, met)), met.matriz.flat().join(" / ")]);
  }
  const caja = nodo("div"); caja.className = "table-wrap";
  caja.tabIndex = 0; caja.setAttribute("role", "region");
  caja.setAttribute("aria-label", "Tabla con desplazamiento horizontal");
  caja.append(tabla);
  const pista = nodo("p", "Desliza o usa las flechas para ver todas las columnas");
  pista.className = "scroll-hint"; pista.setAttribute("aria-hidden", "true");
  caja.append(pista);
  contenedor.append(caja, nodo("p", "VN: verdaderos negativos · FP: falsos positivos · FN: falsos negativos · VP: verdaderos positivos."));
  if (!c.modelo.tormentas) {
    contenedor.append(nodo("p", "Sin tormentas (Kp ≥ 5) en estos bloques: recall y F1 no se pueden calcular (—)."));
  }
  if (c.modelo.tormentas && c.modelo.matriz[1][1] === 0) {
    contenedor.append(nodo("p", "Con el umbral de Kp previsto ≥ 5, el modelo no detectó ninguna tormenta de esta muestra."));
  }
}

function horaUtc(iso) {
  return iso ? iso.slice(5, 10).replace("-", "/") + " " + iso.slice(11, 16) + " UTC" : "ninguna";
}

function pintarFrescura(f) {
  if (!f) return;
  const estados = {al_dia: "al día", en_ventana: "emisión en curso", retrasada: "retrasada", sin_datos: "sin emisiones"};
  const p = nodo("p", "Frescura: " + (estados[f.estado] || f.estado) +
    " · última emisión automática " + horaUtc(f.ultima_emision_automatica) +
    " · última emisión (cualquier origen) " + horaUtc(f.ultima_emision) +
    " · próxima esperada " + horaUtc(f.proxima_emision_esperada) + ".");
  p.id = "frescura-operativa";
  p.dataset.estado = f.estado;
  el("metricas-operativas").append(p);
}

function pintarAbstenciones(a) {
  if (!a) return;
  const detalle = Object.entries(a.por_motivo || {}).map(([motivo, n]) => motivo + ": " + n).join("; ");
  const p = nodo("p", "Abstenciones registradas en el periodo: " + a.total + (a.total ? " (" + detalle + ")." : "."));
  p.id = "abstenciones-operativas";
  el("metricas-operativas").append(p);
}

async function actualizarSeguimiento() {
  const r = await api("/api/seguimiento?dias=" + el("rango-operativo").value);
  const pares = r.comparacion.bloques;
  const cuenta = (n, singular, plural) => n + " " + (n === 1 ? singular : plural);
  const modos = Object.entries(r.modos || {}).map(([modo, n]) =>
    cuenta(n, "emisión", "emisiones") + (modo === "kp_ampliado" ? " en modo sin viento" : " con viento"));
  texto("resumen-operativo", (r.estado === "evaluacion_pendiente" ? "Evaluación operativa pendiente" : "Muestra operativa acumulada") +
    " · " + cuenta(r.emisiones, "emisión", "emisiones") + " · " + cuenta(r.serie.length, "bloque único", "bloques únicos") +
    " · " + pares + " con observación (" + cuenta(r.definitivos, "definitiva", "definitivas") + ")" +
    (modos.length ? " · " + modos.join(" · ") : ""));
  grafica("operativa", r.serie);
  pintarMetricas("metricas-operativas", r.comparacion, true);
  const ce = r.cobertura_emision;
  if (ce && ce.programados) el("metricas-operativas").append(nodo("p",
    "Cobertura de emisión: " + ce.emitidos + "/" + ce.programados + " bloques cerrados (" +
    numero(ce.cobertura * 100, 1) + " %)."));
  pintarFrescura(r.frescura);
  pintarAbstenciones(r.abstenciones);
  const cuerpo = el("tabla-operativa");
  cuerpo.replaceChildren();
  for (const fila of [...r.serie].reverse()) {
    const o = fila.observacion;
    let estado = o ? (o.calidad === "def" ? "Definitivo" : "Provisional") : "Bloque abierto";
    if (fila.cerrado && o?.calidad !== "def") {
      const boton = nodo("button", o ? "Revisar provisional" : "Incorporar Kp");
      boton.className = "secondary";
      boton.type = "button";
      boton.onclick = () => accion(boton, "mensaje-seguimiento", async () => {
        const obs = await api("/api/pronosticos/" + fila.auditoria_id + "/observacion", "POST");
        texto("mensaje-seguimiento", estadoObservacion(obs) + (obs.error_absoluto == null ? ""
          : " · error absoluto " + numero(obs.error_absoluto)));
        await actualizarSeguimiento();
      });
      estado = boton;
    }
    filaTabla(cuerpo, [intervalo(fila.objetivo_inicio, fila.objetivo_fin) +
      (fila.nombre_modelo_usado ? " · " + fila.nombre_modelo_usado : ""), numero(fila.kp_previsto),
      numero(fila.kp_persistencia), numero(fila.kp_observado), numero(o?.error_absoluto), estado]);
  }
  return r;
}

const BLOQUE_MS = 3 * 3600 * 1000, ESPERA_GFZ_MS = 90 * 1000, REINTENTO_MS = 120 * 1000, MAX_REINTENTOS = 5;
let automatico, fallos = 0, objetivoMostrado = 0, consultaPendiente = false;

/* La página calcula al abrirse y vuelve a consultar 90 s tras cada cierre de bloque UTC de 3 h.
   Si falla, reintenta cada 2 min, hasta 5 reintentos. El POST /api/pronostico llama a emitir()
   con el modelo mixto Kp+viento por defecto y usa el respaldo sin viento si falta viento.
   Con KP_EMISION_AUTO=1, el servidor también llama a emitir() por su cuenta tras cada cierre. */
function programarAutomatico(espera) {
  clearTimeout(automatico);
  const cierre = Math.ceil((Date.now() + 1) / BLOQUE_MS) * BLOQUE_MS;
  automatico = setTimeout(() => pronosticar(true), espera ?? cierre + ESPERA_GFZ_MS - Date.now());
}

async function pronosticar(auto = false) {
  const boton = el("actualizar");
  if (boton.disabled) {
    // Consulta en curso: solo se encadena otra si la pide una persona. Un
    // temporizador automático nunca provoca otra emisión: se reprograma.
    if (!auto) { consultaPendiente = true; return; }
    programarAutomatico(REINTENTO_MS);  // red de seguridad: el ciclo no muere, pero no emite
    return;
  }
  await accion(boton, "mensaje-pronostico", async () => {
    badge("estado-pronostico", "Consultando GFZ", "aviso");
    try {
      const r = await api("/api/pronostico", "POST");
      mostrarDirecto(r);
      objetivoMostrado = r.estado === "emitido" ? Date.parse(r.objetivo_inicio) : 0;
      fallos = r.estado === "emitido" ? 0 : fallos + 1;
    } catch (error) {
      fallos += 1;
      badge("estado-pronostico", "Error de consulta", "aviso");
      throw error;
    }
    await actualizarSeguimiento().catch(error => texto("resumen-operativo", error.message));
  });
  if (consultaPendiente) {  // alguien pidió otra consulta durante la anterior: relanza sin esperar al ciclo
    consultaPendiente = false;
    await pronosticar(false);
    return;
  }
  if (auto && fallos > 0 && fallos <= MAX_REINTENTOS) programarAutomatico(REINTENTO_MS);
  else { fallos = 0; programarAutomatico(); }
}

el("actualizar").onclick = () => { fallos = 0; pronosticar(); };
/* Al abrir la página, o al volver a ella tras suspender el equipo, se pone al día. */
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && Date.now() >= objetivoMostrado) pronosticar(true);
});
pronosticar(true);
el("ultimo").onclick = () => accion(el("ultimo"), "obs-ultimo", async () =>
  texto("obs-ultimo", estadoObservacion(await api("/api/observacion"))));
el("rango-operativo").onchange = () => actualizarSeguimiento().catch(error => texto("resumen-operativo", error.message));

let informe = {};
async function periodoInforme() {
  const clave = el("periodo-eval").value;
  const p = informe.periodos[clave];
  if (!p) return;
  const inicio = el("fecha-eval").value, dias = el("dias-eval").value;
  texto("estado-evaluacion", "Cargando periodo…");
  const r = await api("/api/evaluacion/" + clave + "?inicio=" + inicio + "&dias=" + dias);
  texto("estado-evaluacion", p.titulo + " · " + p.inicio + " a " + p.fin_exclusivo + " (fin excluido) · " +
    (clave === "omni" ? "Fechas de evaluación anteriores."
      : "Nowcasts archivados como entradas, Kp definitivo como referencia." +
        (informe.corresponde_modelo_cargado ? "" : " El artefacto cargado difiere del evaluado.")));
  pintarMetricas("metricas-eval", p);
  grafica("eval-linea", r.serie);
  grafica("eval-dispersion", r.serie, [SERIES[1], SERIES[2]]);
}

/* Inicio por defecto: la última ventana completa del periodo (sin salir de él). */
function inicioReciente(p, dias) {
  const ultimo = Date.parse(p.fin_exclusivo) - 86400000;
  return new Date(Math.max(Date.parse(p.inicio), ultimo - (Number(dias) - 1) * 86400000)).toISOString().slice(0, 10);
}
function cambiarPeriodo() {
  const p = informe.periodos[el("periodo-eval").value];
  const control = el("fecha-eval");
  control.min = p.inicio;
  control.max = new Date(Date.parse(p.fin_exclusivo) - 86400000).toISOString().slice(0, 10);
  control.value = inicioReciente(p, el("dias-eval").value);
  fechasIso();
  periodoInforme().catch(error => texto("estado-evaluacion", error.message));
}
el("periodo-eval").onchange = cambiarPeriodo;
el("form-evaluacion").onsubmit = evento => {
  evento.preventDefault();
  accion(evento.currentTarget.querySelector("button"), "estado-evaluacion", periodoInforme);
};

el("form-observado").onsubmit = evento => {
  evento.preventDefault();
  accion(evento.currentTarget.querySelector("button"), "estado-observado", async () => {
    el("resultado-observado").hidden = true;
    const r = await api("/api/kp-observado?desde=" + el("fecha-obs").value + "&dias=" + el("dias-obs").value);
    const avisos = {
      sin_bloques_cerrados: "Ese periodo aún no tiene bloques cerrados.",
      observacion_pendiente: "GFZ aún no ofrece valores válidos para ese periodo.",
      fuente_no_disponible: "GFZ no está disponible. Vuelve a intentarlo."
    };
    if (r.estado !== "disponible") {
      el("estado-observado").dataset.estado = "aviso";
      texto("estado-observado", avisos[r.estado] || "Consulta no disponible.");
      return;
    }
    el("estado-observado").dataset.estado = "bueno";
    texto("estado-observado", r.fuente + " · " + r.con_valor + "/" + r.bloques + " bloques con Kp observado.");
    const cuerpo = el("tabla-observado");
    cuerpo.replaceChildren();
    for (const b of [...r.serie].reverse()) {
      filaTabla(cuerpo, [sello(b.objetivo_inicio), numero(b.kp_observado),
        b.calidad === "def" ? "Definitivo" : b.calidad === "pre" ? "Provisional" : "Sin dato"]);
    }
    el("resultado-observado").hidden = false;
    grafica("grafica-observado", r.serie, [SERIES[1]]);
  });
};
(function fechaObservadoInicial() {
  const control = el("fecha-obs");
  const hoy = new Date();
  control.max = hoy.toISOString().slice(0, 10);
  control.value = new Date(hoy.getTime() - 7 * 86400000).toISOString().slice(0, 10);
})();
el("viento").onclick = () => accion(el("viento"), "estado-viento", async () => {
  const r = await api("/api/viento");
  const detalle = r.motivo === "fuente_no_disponible" ? "No se pudo consultar NOAA." :
    r.minutos_validos + "/" + r.minutos_esperados + " minutos emparejados (" + (r.satelites.join(", ") || "sin satélite común") +
    "). Último minuto válido: " + sello(r.ultimo_dato) + ".";
  texto("estado-viento", detalle);
});

function comprobarSalud() {
  api("/health").then(r => badge("salud", r.modelo_mixto.estado === "cargado" ? "Servicio operativo" :
    "Modelo principal no disponible", r.modelo_mixto.estado === "cargado" ? "bueno" : "aviso"))
    .catch(() => badge("salud", "Servicio no disponible", "aviso"));
}
comprobarSalud();
setInterval(comprobarSalud, 5 * 60 * 1000);
actualizarSeguimiento().then(r => {
  if (r.vigente && !el("actualizar").disabled) mostrarDirecto(r.vigente);
}).catch(error => texto("resumen-operativo", error.message));
/* Franja discreta con la medida del sistema servido (el del Directo), tomada de /api/evaluacion-servido. */
function textoServido(r) {
  const periodos = Object.entries((r && r.periodos) || {});
  const buscar = prefijo => (periodos.find(([k]) => k.startsWith(prefijo)) || [])[1];
  const a = buscar("Ene-oct 2026");
  if (!r || r.estado !== "disponible" || !a) return null;
  const par = (x, y, d) => numero(x, d) + " frente a " + numero(y, d);
  const m = a.mixto, q = a.persistencia, v = buscar("2024-2025");
  let t = "Sistema servido (el del Directo), ene-oct 2026, " + m.bloques.toLocaleString("es-ES") + " bloques y " + m.tormentas +
    " tormentas (Kp ≥ 5): MAE " + par(m.mae, q.mae, 3) + " (persistencia) · F1 " + par(m.f1, q.f1, 3) +
    " · aciertos / falsas alarmas / omisiones " + [m.aciertos, m.falsas_alarmas, m.omitidas].join(" / ") +
    " frente a " + [q.aciertos, q.falsas_alarmas, q.omitidas].join(" / ") + ".";
  if (v) t += " Validación 2024-2025, que elige el corte: MAE " + par(v.mixto.mae, v.persistencia.mae, 3) +
    " · F1 " + par(v.mixto.f1, v.persistencia.f1, 3) + ".";
  if (!r.corresponde_modelo_cargado) t += " Este informe no corresponde a los modelos cargados ahora.";
  return t;
}
function pintarServido(r) {
  const t = textoServido(r), nodo = el("franja-servido");
  nodo.hidden = !t;
  if (t) { nodo.textContent = t; nodo.dataset.estado = r.corresponde_modelo_cargado ? "" : "aviso"; }
}
api("/api/evaluacion-servido").then(pintarServido).catch(() => { el("franja-servido").hidden = true; });

api("/api/evaluacion").then(r => {
  informe = r;
  const opciones = Object.entries(r.periodos);
  if (!opciones.length) {
    texto("estado-evaluacion", "El informe todavía no se ha generado.");
    el("form-evaluacion").hidden = true;
    return;
  }
  el("periodo-eval").replaceChildren(...opciones.map(([k, p]) => new Option(p.titulo, k)));
  if (r.periodos.gfz2026) el("periodo-eval").value = "gfz2026";
  cambiarPeriodo();
}).catch(error => texto("estado-evaluacion", error.message));

/* Reloj UTC del masthead: toda la aplicación trabaja en UTC. */
(function relojUtc() {
  const nodoReloj = document.getElementById("reloj-utc");
  if (!nodoReloj) return;
  const horaMadrid = new Intl.DateTimeFormat("es-ES", { timeZone: "Europe/Madrid", hour: "2-digit",
    minute: "2-digit", second: "2-digit", hourCycle: "h23" });
  const poner = () => {
    const ahora = new Date();
    nodoReloj.dateTime = ahora.toISOString();
    nodoReloj.textContent = horaMadrid.format(ahora) + " Madrid · " + ahora.toISOString().slice(11, 19) + " UTC";
  };
  poner();
  setInterval(poner, 1000);
})();

/* Los input type=date usan el formato regional del navegador; el texto
   plano junto a cada control muestra la fecha ISO seleccionada real. */
function fechasIso() {
  for (const id of ["fecha-eval", "fecha-obs"]) {
    const c = document.getElementById(id), s = document.getElementById(id + "-iso");
    if (c && s) s.textContent = c.value ? "Fecha seleccionada: " + c.value : "";
  }
}
for (const id of ["fecha-obs", "fecha-eval"]) {
  const c = document.getElementById(id);
  if (c) { c.addEventListener("input", fechasIso); c.addEventListener("change", fechasIso); }
}
fechasIso();
