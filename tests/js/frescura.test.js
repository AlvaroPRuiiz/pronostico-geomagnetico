// Prueba del texto de frescura del seguimiento: node tests/js/frescura.test.js
const fs = require("fs"), vm = require("vm"), assert = require("assert");
const codigo = fs.readFileSync(__dirname + "/../../src/pronostico_geomagnetico/web_assets/monitor.js", "utf8");
const anadidos = [];
const falso = () => new Proxy(function () {}, {
  get: (t, k) => k === Symbol.toPrimitive ? () => "" : (k in t ? t[k] : falso()), set: (t, k, v) => { t[k] = v; return true; }, apply: () => falso()
});
const contexto = {
  document: { getElementById: id => id === "metricas-operativas" ? { append: n => anadidos.push(n) } : falso(),
    createElement: () => ({ dataset: {} }), addEventListener: () => {}, hidden: false, querySelectorAll: () => [] },
  window: {}, Node: function () {}, console, Intl, Math, Number, Promise, JSON, AbortController, URLSearchParams,
  encodeURIComponent, Option: function () {}, setInterval: () => 0, clearTimeout: () => {}, setTimeout: () => 0,
  fetch: async () => ({ ok: true, status: 200, json: async () => ({}) })
};
vm.createContext(contexto);
try { vm.runInContext(codigo, contexto); } catch (e) { /* el arranque usa nodos simulados */ }
contexto.f = { estado: "retrasada", ultima_emision_automatica: "2026-11-30T12:01:30+00:00",
  ultima_emision: "2026-11-30T12:10:00+00:00", proxima_emision_esperada: "2026-11-30T15:01:30+00:00" };
vm.runInContext("pintarFrescura(f)", contexto);
const p = anadidos[anadidos.length - 1];
assert.ok(p.textContent.includes("retrasada") && p.textContent.includes("11/30 12:01 UTC") && p.textContent.includes("11/30 15:01 UTC"), p.textContent);
assert.strictEqual(p.dataset.estado, "retrasada");
vm.runInContext("pintarFrescura(undefined)", contexto);
assert.strictEqual(anadidos.length, 1, "sin dato de frescura no añade nada");
console.log("ok");
