"use strict";

const el = id => document.getElementById(id);
const texto = (id, valor) => { el(id).textContent = valor; };
const numero = (valor, decimales = 2) => valor == null ? "—" : Number(valor).toLocaleString("es-ES", {
  minimumFractionDigits: decimales, maximumFractionDigits: decimales
});
const fecha = new Intl.DateTimeFormat("es-ES", { timeZone: "UTC", day: "numeric", month: "short",
  hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
const sello = marca => marca ? marca.slice(0, 19).replace("T", " ") + " UTC" : "—";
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
  datos_incompletos: "GFZ aún no contiene los tres bloques requeridos. Vuelve a consultar tras unos minutos.",
  datos_caducados: "El último bloque encontrado cerró hace más de tres horas.",
  cambio_bloque: "Empezó el bloque durante la consulta. Actualiza para calcular el siguiente.",
  modelo_no_disponible: "El modelo local no está cargado.",
  reloj_inconsistente: "El reloj del servidor cambió durante la consulta. Vuelve a intentarlo.",
  inferencia_invalida: "El modelo devolvió un valor fuera de la escala de Kp.",
  archivo_omni_invalido: "El archivo OMNI no se pudo procesar.",
  ventanas_omni_incompletas: "El archivo falta o no tiene ventanas completas para ese día."
};

async function api(url, method = "GET") {
  const respuesta = await fetch(url, { method });
  if (!respuesta.ok) {
    const datos = await respuesta.json().catch(() => ({}));
    throw new Error(typeof datos.detail === "string" ? datos.detail : "Error HTTP " + respuesta.status + ".");
  }
  return respuesta.json();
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

const MODELO_DEFECTO = "gradient_boosting";
let modeloElegido = MODELO_DEFECTO, revisionModelo = 0;
let vencimiento;
function mostrarDirecto(r) {
  clearTimeout(vencimiento);
  const valido = r.estado === "emitido";
  if (r.experimental) {
    texto("nota-modelo", (r.nombre_modelo_usado || "Sistema mixto experimental") + ". " +
      (r.aviso_modelo || "Viento completo y Kp pasado.").replace(/\s*$/, "") + " " +
      "Validación retrospectiva con OMNI revisado, no con NOAA en vivo. Detección de tormentas no concluyente. " +
      "Su seguimiento solo crece con consultas manuales (botón o cambio de modelo) y se reinicia con el disco efímero del servidor. " +
      "El modo sin viento es habitual justo tras cada cierre: se exigen 60/60 minutos de NOAA por hora y el dato en vivo llega con retraso.");
    texto("nota-ventana", "B es el próximo bloque completo. Kp: retardos de 6 h a 7 días. Viento: bloques B−9 a B−6 h y B−6 a B−3 h. Sin viento, usa Kp ampliado y lo indica.");
  } else {
    texto("nota-modelo", "Gradient boosting (clase): tres Kp pasados. El seguimiento corresponde al modelo elegido.");
    texto("nota-ventana", "B es el inicio del próximo bloque UTC completo.");
  }
  el("diagrama-ventana").hidden = !!r.experimental;
  badge("estado-pronostico", valido ? "Emitido" : "Sin pronóstico", valido ? "bueno" : "aviso");
  texto("kp-operativo", numero(r.kp_previsto));
  texto("intervalo", intervalo(r.objetivo_inicio, r.objetivo_fin));
  texto("anticipo", horasMinutos(r.anticipacion_segundos));
  texto("emision", sello(r.emision));
  texto("fuente", r.fuente || "GFZ Potsdam · observatorios terrestres");
  texto("ventana", intervalo(r.ventana_inicio, r.ventana_fin));
  el("fila-viento").hidden = !r.experimental;
  if (r.experimental) {
    texto("ventana-viento", r.modo_modelo === "kp_ampliado"
      ? "Sin viento: modo Kp ampliado declarado"
      : intervalo(r.ventana_viento_inicio, r.ventana_viento_fin));
  }
  texto("recepcion", sello(r.recepcion));
  el("fila-edad").hidden = r.antiguedad_segundos == null;
  if (r.antiguedad_segundos != null) texto("edad", horasMinutos(r.antiguedad_segundos));
  badge("cobertura", r.bloques_validos + "/" + r.bloques_esperados + " bloques", valido ? "bueno" : "aviso");
  texto("mensaje-pronostico", valido ? "Persistencia al emitir: Kp " + numero(r.kp_persistencia) + ". La observación llegará tras el cierre."
    : motivos[r.motivo] || "Pronóstico no disponible.");
  if (valido && r.experimental) {
    texto("mensaje-pronostico", "Persistencia al emitir: Kp " + numero(r.kp_persistencia) +
      ". Indicio experimental: " + (r.indicio_tormenta ? "sí" : "no") +
      " (corte de decisión " + numero(r.corte_tormenta) + ", no cambia el umbral físico Kp 5). No es una alerta operativa.");
  }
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
      texto("kp-operativo", "—");
      texto("anticipo", "—");
      marcador.hidden = true;
      marcador.parentElement.style.setProperty("--kp-position", "0%");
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
function pintarMetricas(id, c, operativo = false) {
  const contenedor = el(id);
  contenedor.replaceChildren();
  if (!c.modelo) return;
  contenedor.append(nodo("h3", operativo ? "Métricas de los pares disponibles" : "Métricas en todo el periodo"));
  const recuento = c.bloques + "/" + c.esperados + " bloques comunes · " + numero(c.cobertura * 100, 1) +
    " % de cobertura · " + c.modelo.tormentas + " tormentas observadas (Kp ≥ 5)";
  contenedor.append(nodo("p", recuento));
  const comparacion = nodo("div");
  comparacion.className = "metric-bars";
  const escalas = [["Error medio global", "mae"], ["Error medio en tormentas", "mae_tormentas"]];
  const maximo = Math.max(1, ...escalas.flatMap(([, k]) => [c.modelo[k], c.persistencia[k]]));
  for (const [titulo, k] of escalas) {
    const grupo = nodo("div");
    grupo.append(nodo("h4", titulo));
    for (const [nombre, valor, clase] of [
      ["Boosting", c.modelo[k], "boosting"], ["Persistencia", c.persistencia[k], "persistencia"]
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
  for (const [nombre, met] of [["Boosting", c.modelo], ["Persistencia", c.persistencia]]) {
    filaTabla(cuerpo, [nombre, ...metricas.map(([, k]) => numero(met[k], 3)), met.matriz.flat().join(" / ")]);
  }
  const caja = nodo("div"); caja.className = "table-wrap";
  caja.tabIndex = 0; caja.setAttribute("role", "region");
  caja.setAttribute("aria-label", "Tabla con desplazamiento horizontal");
  caja.append(tabla);
  const pista = nodo("p", "Desliza o usa las flechas para ver todas las columnas");
  pista.className = "scroll-hint"; pista.setAttribute("aria-hidden", "true");
  caja.append(pista);
  contenedor.append(caja, nodo("p", "VN: verdaderos negativos · FP: falsos positivos · FN: falsos negativos · VP: verdaderos positivos."));
  if (c.modelo.tormentas && c.modelo.matriz[1][1] === 0) {
    contenedor.append(nodo("p", "Con el umbral de Kp previsto ≥ 5, el Boosting no detectó ninguna tormenta de esta muestra."));
  }
}

async function actualizarSeguimiento() {
  const revision = revisionModelo;
  const r = await api("/api/seguimiento?dias=" + el("rango-operativo").value + "&modelo=" + modeloElegido);
  if (revision !== revisionModelo) return r;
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
let automatico, fallos = 0, objetivoMostrado = 0, consultaPendiente = false, modeloEnCurso = null;

/* Al cerrar cada bloque UTC de 3 h se calcula solo el pronóstico del siguiente.
   GFZ tarda unos minutos en publicar, así que se espera 90 s y, si aún no hay
   datos, se reintenta cada 2 min, hasta 5 reintentos (6 intentos en total).
   La emisión automática usa siempre el modelo de clase: con el mixto seleccionado
   no hay emisiones automáticas; el mixto emite solo por botón o al cambiar el selector. */
function programarAutomatico(espera) {
  clearTimeout(automatico);
  const cierre = Math.ceil((Date.now() + 1) / BLOQUE_MS) * BLOQUE_MS;
  automatico = setTimeout(() => pronosticar(true), espera ?? cierre + ESPERA_GFZ_MS - Date.now());
}

async function pronosticar(auto = false) {
  if (auto && modeloElegido !== MODELO_DEFECTO) { programarAutomatico(); return; }
  const boton = el("actualizar");
  if (boton.disabled) {
    // Consulta en curso: solo se encadena otra si la pide una persona o el modelo
    // cambió durante la consulta. Un temporizador automático sin cambio de modelo
    // nunca provoca otra emisión (en particular, nunca una del mixto).
    if (!auto || (modeloEnCurso && modeloElegido !== modeloEnCurso)) { consultaPendiente = true; return; }
    programarAutomatico(REINTENTO_MS);  // red de seguridad: el ciclo no muere, pero no emite
    return;
  }
  const revision = revisionModelo, modeloConsulta = modeloElegido;
  modeloEnCurso = modeloConsulta;
  await accion(boton, "mensaje-pronostico", async () => {
    badge("estado-pronostico", "Consultando GFZ", "aviso");
    try {
      const r = await api("/api/pronostico?modelo=" + modeloConsulta, "POST");
      if (revision !== revisionModelo) return;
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
  modeloEnCurso = null;
  if (consultaPendiente) {  // el modelo cambió durante la consulta: relanza sin esperar al ciclo
    consultaPendiente = false;
    await pronosticar(false);
    return;
  }
  if (auto && fallos > 0 && fallos <= MAX_REINTENTOS) programarAutomatico(REINTENTO_MS);
  else { fallos = 0; programarAutomatico(); }
}

el("modelo-elegido").onchange = () => {
  modeloElegido = el("modelo-elegido").value;
  revisionModelo += 1;
  clearTimeout(vencimiento);
  fallos = 0;
  texto("kp-operativo", "—");
  el("marcador").hidden = true;
  texto("nota-modelo", "Cambiando de modelo; la consulta anterior se conserva solo en su registro.");
  pronosticar(false);  // un cambio de selector emite una vez con el modelo elegido
};

/* Cada opción del selector se habilita según el estado real del servidor:
   un modelo sin artefactos en este despliegue aparece deshabilitado. */
api("/api/modelos").then(r => {
  const select = el("modelo-elegido");
  for (const m of r.modelos) {
    const opcion = select.querySelector('option[value="' + m.id + '"]');
    if (!opcion) continue;
    if (m.estado !== "cargado") {
      opcion.disabled = true;
      opcion.textContent += " (no disponible en este servidor)";
    }
  }
  if (select.selectedOptions[0] && select.selectedOptions[0].disabled) {
    select.value = r.defecto;
    modeloElegido = r.defecto;
  }
}).catch(() => {});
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
    (clave === "omni" ? "Proyecto II, fechas de evaluación anteriores."
      : "Nowcasts archivados como entradas, Kp definitivo como referencia." +
        (informe.corresponde_modelo_cargado ? "" : " El artefacto cargado difiere del evaluado.")));
  pintarMetricas("metricas-eval", p);
  grafica("eval-linea", r.serie);
  grafica("eval-dispersion", r.serie, [SERIES[1], SERIES[2]]);
}

function cambiarPeriodo() {
  const p = informe.periodos[el("periodo-eval").value];
  const control = el("fecha-eval");
  control.min = p.inicio;
  control.max = new Date(Date.parse(p.fin_exclusivo) - 86400000).toISOString().slice(0, 10);
  control.value = p.dia_demo;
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

api("/health").then(r => badge("salud", r.modelo_operativo.estado === "cargado" ? "Servicio operativo" :
  "Modelo operativo no disponible", r.modelo_operativo.estado === "cargado" ? "bueno" : "aviso"))
  .catch(() => badge("salud", "Servicio no disponible", "aviso"));
actualizarSeguimiento().then(r => {
  if (r.vigente && !el("actualizar").disabled) mostrarDirecto(r.vigente);
}).catch(error => texto("resumen-operativo", error.message));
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
