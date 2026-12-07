// Prueba del refresco automático con reloj y red simulados: node tests/js/auto_actualizacion.test.js
const fs = require("fs"), vm = require("vm"), assert = require("assert");
const codigo = fs.readFileSync(__dirname + "/../../src/pronostico_geomagnetico/web_assets/monitor.js", "utf8");
const HORA = 3600e3;
let ahora = Date.UTC(2026, 10, 30, 11, 59, 0), pendientes = [], llamadas = [], respuestas = [];
const ocupado = { disabled: true };
const nodo = () => new Proxy(function () {}, {
  get: (t, k) => k === "disabled" || k === "hidden" ? t[k] || false : k === Symbol.toPrimitive ? () => "" : k === "children" || k === "dataset" || k === "style" ? nodo() : (k in t ? t[k] : nodo()),
  set: (t, k, v) => { t[k] = v; return true; }, apply: () => nodo()
});
const contexto = {
  document: { getElementById: nodo, createElement: nodo, addEventListener: () => {}, hidden: false, querySelectorAll: () => [] },
  window: {}, Node: function () {}, console, Date: class extends Date { static now() { return ahora; } },
  Intl, Math, Number, Promise, JSON, AbortController, URLSearchParams, encodeURIComponent, Option: function () {},
  setInterval: () => 0, clearTimeout: id => { pendientes = pendientes.filter(p => p.id !== id); },
  setTimeout: (f, ms) => { const id = pendientes.length + Math.random(); pendientes.push({ id, f, en: ahora + ms }); return id; },
  fetch: async (url, opcion = {}) => {
    llamadas.push((opcion.method || "GET") + " " + url);
    const cuerpo = url.startsWith("/api/pronostico") ? (respuestas.shift() || { estado: "emitido", objetivo_inicio: "2026-11-30T12:00:00Z" })
      : { filas: [], metricas: {}, emisiones: [] };
    return { ok: true, status: 200, json: async () => cuerpo };
  }
};
vm.createContext(contexto);
try { vm.runInContext(codigo, contexto); } catch (e) { console.error("script:", e.message); }
const emisiones = () => llamadas.filter(l => l.startsWith("POST /api/pronostico")).length;
const avanzar = async hasta => {
  for (;;) {
    pendientes.sort((a, b) => a.en - b.en);
    const p = pendientes[0];
    if (!p || p.en > hasta) break;
    pendientes.shift(); ahora = Math.max(ahora, p.en); p.f();
    for (let i = 0; i < 20; i++) await Promise.resolve();
    await new Promise(r => setImmediate(r));
  }
  ahora = hasta;
};
(async () => {
  await new Promise(r => setImmediate(r));
  assert.strictEqual(emisiones(), 1, "calcula al abrir la página");
  assert.ok(llamadas.every(l => !l.includes("/api/modelos") && !l.includes("modelo=")),
    "la página nunca elige modelo: toda consulta va al defecto del servidor");
  await avanzar(Date.UTC(2026, 10, 30, 12, 2, 0));
  assert.strictEqual(emisiones(), 2, "calcula 90 s después del cierre del bloque de las 12:00");
  respuestas.push({ estado: "sin_pronostico", motivo: "fuente_no_disponible" }, { estado: "sin_pronostico" });
  await avanzar(Date.UTC(2026, 10, 30, 15, 6, 0));
  assert.strictEqual(emisiones(), 5, "tras el cierre de las 15:00 reintenta cada 2 min hasta que hay datos");
  await avanzar(Date.UTC(2026, 10, 30, 17, 0, 0));
  assert.strictEqual(emisiones(), 5, "no consulta fuera de los cierres");
  // Consulta en curso cuando salta el temporizador: el ciclo debe reprogramarse, no cortarse.
  const antes = emisiones();
  contexto.document.getElementById = id => id === "actualizar" ? ocupado : nodo();
  pendientes.length = 0;
  await avanzar(ahora + 1);
  vm.runInContext("programarAutomatico()", contexto);
  await avanzar(ahora + HORA * 3 + 200e3);
  assert.strictEqual(emisiones(), antes, "con el botón ocupado no emite");
  assert.ok(pendientes.length > 0, "pero deja programado el siguiente intento");

  // Clic manual durante una consulta en curso: se marca para relanzar al terminar.
  vm.runInContext("consultaPendiente = false; pronosticar(false)", contexto);
  await new Promise(r => setImmediate(r));
  assert.strictEqual(vm.runInContext("consultaPendiente", contexto), true,
    "un clic con la consulta en curso marca el relanzamiento");
  // Un temporizador automático en la misma situación no encadena otra emisión.
  vm.runInContext("consultaPendiente = false; pronosticar(true)", contexto);
  await new Promise(r => setImmediate(r));
  assert.strictEqual(vm.runInContext("consultaPendiente", contexto), false,
    "el temporizador automático con el botón ocupado no marca consulta pendiente");

  // Una consulta que termina con otra marcada la relanza una vez, sin fijar modelo.
  const antesRelanzar = emisiones();
  contexto.document.getElementById = nodo;
  vm.runInContext("consultaPendiente = true; pronosticar(false)", contexto);
  for (let i = 0; i < 20; i++) await new Promise(r => setImmediate(r));
  assert.strictEqual(emisiones(), antesRelanzar + 2, "la consulta y la marcada emiten una vez cada una");
  assert.ok(!llamadas.some(l => l.startsWith("POST /api/pronostico?")), "y nunca fijan modelo en la URL");


  // Una petición que nunca responde se aborta al vencer el plazo y no deja la acción colgada.
  const fetchOriginal = contexto.fetch;
  contexto.fetch = (url, opcion = {}) => new Promise((_, rechazar) => {
    opcion.signal.addEventListener("abort", () => { const e = new Error("abortada"); e.name = "AbortError"; rechazar(e); });
  });
  let mensaje = null;
  const colgada = vm.runInContext('api("/api/seguimiento?dias=7")', contexto).catch(e => { mensaje = e.message; });
  await avanzar(ahora + 31000);
  await colgada;
  assert.ok(mensaje && mensaje.includes("tardó demasiado"), "una lectura colgada falla con mensaje claro tras 30 s");
  contexto.fetch = fetchOriginal;

  // La línea de riesgo solo existe desde previsto 4 y sigue la tabla fija calibrada en validación.
  assert.strictEqual(vm.runInContext("tramoRiesgo(3.9)", contexto), null, "por debajo de 4 no hay zona de riesgo");
  assert.strictEqual(vm.runInContext("[tramoRiesgo(4).bajo, tramoRiesgo(4).alto].join('/')", contexto), "2.67/5.67",
    "el primer tramo usa el rango calibrado en validación");
  assert.strictEqual(vm.runInContext("[tramoRiesgo(9).bajo, tramoRiesgo(9).alto].join('/')", contexto), "4.33/8.67",
    "el tramo máximo llega hasta Kp 9");
  console.log("ok");
})().catch(e => { console.error(e); process.exit(1); });

require("./frescura.test.js"); // el CI ejecuta solo este archivo: incluye la prueba del texto de frescura
require("./periodo_reciente.test.js"); // y la del periodo reciente y las métricas sin casos
