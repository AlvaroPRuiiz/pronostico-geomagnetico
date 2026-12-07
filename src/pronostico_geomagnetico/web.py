"""API y página del pronóstico geomagnético."""

import asyncio
import hashlib
import io
import json
import os
import pickle
import time
import warnings
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from uuid import UUID, uuid4

import joblib
import pandas as pd
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.exceptions import InconsistentVersionWarning
from sklearn.utils.validation import check_is_fitted

from .ai_client import complete
from .exceptions import OmniLoadError, OmniValidationError
from .features import BLOQUE, ENTRADAS_MODELO, construir_dataset
from .fuentes import LOG, ahora_utc, descargar_json, observar_kp, observar_rango, revisar_viento
from .loader import load_omni
from .operativo import COLUMNAS_KP, METODO_KP, emitir_kp
from .modelos import MODELOS, MODELO_CLASE, MODELO_DEFECTO
from .operativo_tormentas import emitir_tormentas
from .preprocessor import preprocess_omni
from .resumen import Resumidor
from .registros import (carpeta_bloque, con_observacion, existe_emision, guardar_auditoria, leer_auditoria,
                       guardar_abstencion, mejor_observacion, seguimiento)
from .validator import validate_omni


_peticiones_post: dict[str, deque] = defaultdict(deque)


def limite_post(peticion: Request):
    """Límite de tasa por IP para los POST públicos (ventana deslizante en memoria,
    por proceso; en un despliegue gratuito de una instancia es la medida proporcionada).
    KP_LIMITE_POST peticiones por KP_VENTANA_POST_S segundos."""
    limite = int(os.getenv("KP_LIMITE_POST", "20"))
    ventana = int(os.getenv("KP_VENTANA_POST_S", "600"))
    ahora = time.monotonic()
    reenviada = peticion.headers.get("x-forwarded-for", "").split(",")[0].strip()
    ip = reenviada or (peticion.client.host if peticion.client else "desconocido")
    cola = _peticiones_post[ip]
    while cola and ahora - cola[0] > ventana:
        cola.popleft()
    if len(cola) >= limite:
        raise HTTPException(429, "Demasiadas peticiones seguidas; prueba de nuevo en unos minutos.",
                            headers={"Retry-After": str(ventana)})
    cola.append(ahora)


def cargar_modelo(ruta: Path, columnas=ENTRADAS_MODELO, contenido: bytes | None = None):
    if contenido is None:
        contenido = ruta.read_bytes()
    with warnings.catch_warnings():
        warnings.simplefilter("error", InconsistentVersionWarning)
        modelo = joblib.load(io.BytesIO(contenido))
    if not isinstance(modelo, HistGradientBoostingRegressor):
        raise ValueError("Se esperaba HistGradientBoostingRegressor.")
    check_is_fitted(modelo)
    if list(getattr(modelo, "feature_names_in_", [])) != columnas:
        raise ValueError("Las entradas del modelo no coinciden con su contrato.")
    return modelo, hashlib.sha256(contenido).hexdigest()


def reproducir_dia(dia, carpeta, modelo, reloj):
    inicio = pd.Timestamp(dia, tz="UTC")
    dias_busqueda = [(inicio - BLOQUE).year, inicio.year]
    rutas = [carpeta / f"omni2_{anio}.dat" for anio in dict.fromkeys(dias_busqueda)]
    if not rutas[-1].is_file():
        return [], []
    rutas = [ruta for ruta in rutas if ruta.is_file()]
    datos = pd.concat([load_omni(ruta) for ruta in rutas], ignore_index=True)
    validate_omni(datos)
    dataset = construir_dataset(preprocess_omni(datos), exigir_objetivo=False)
    bloques = pd.date_range(inicio, periods=8, freq=BLOQUE)
    bloques_cerrados = bloques[bloques + BLOQUE <= reloj()]
    dataset = dataset.reindex(bloques_cerrados)
    entradas = dataset[ENTRADAS_MODELO].dropna()
    predicciones = dict(zip(entradas.index, modelo.predict(entradas))) if len(entradas) else {}

    serie = []
    for bloque, fila in dataset.iterrows():
        observacion = fila["kp_objetivo"]
        prediccion = predicciones.get(bloque)
        serie.append({
            "objetivo_inicio": bloque.isoformat(),
            "objetivo_fin": (bloque + BLOQUE).isoformat(),
            "ventana_inicio": (bloque - BLOQUE).isoformat(),
            "ventana_fin": bloque.isoformat(),
            "referencia_retrospectiva": bloque.isoformat(),
            "emision": None,
            "recepcion_original": None,
            "horas_validas": 3 if prediccion is not None else None,
            "entradas": entradas.loc[bloque].to_dict() if prediccion is not None else None,
            "kp_previsto": float(prediccion) if prediccion is not None else None,
            "kp_observado": float(observacion) if pd.notna(observacion) else None,
        })
    return serie, [ruta.name for ruta in rutas]


def crear_app(ruta_modelo=None, carpeta_omni=None, carpeta_auditoria=None,
              descargar=descargar_json, reloj=ahora_utc, *, ruta_operativo=None,
              carpeta_evaluacion=None, ruta_tormentas=None, completar=complete,
              ruta_informe_servido=None) -> FastAPI:
    load_dotenv()
    ruta_modelo = Path(ruta_modelo or os.getenv("KP_MODEL_PATH", "data/processed/modelo_kp.joblib"))
    carpeta_omni = Path(carpeta_omni or os.getenv("KP_OMNI_DIR", "data/raw"))
    carpeta_auditoria = Path(carpeta_auditoria or os.getenv("KP_AUDIT_DIR", "data/processed/predicciones"))
    carpeta_evaluacion = Path(carpeta_evaluacion or os.getenv("KP_EVAL_DIR", "data/processed"))
    ruta_informe_servido = Path(ruta_informe_servido or Path(__file__).parent / "informes" / "evaluacion_servido.json")
    ruta_operativo = Path(ruta_operativo or os.getenv(
        "KP_OPERATIVE_MODEL_PATH", str(carpeta_evaluacion / "modelo_operativo.joblib")
    ))

    def cargar(ruta, columnas, metodo, contenido=None):
        info = {"estado": "no_disponible", "version": None, "metodo": metodo}
        try:
            modelo, version = cargar_modelo(ruta, columnas, contenido)
            LOG.info("Modelo %s cargado: %s", metodo, version)
            return modelo, info | {
                "estado": "cargado", "version": version, "tipo": "HistGradientBoostingRegressor",
            }
        except (OSError, ValueError, TypeError, ImportError, AttributeError, EOFError,
                pickle.UnpicklingError, InconsistentVersionWarning) as error:
            LOG.warning("Modelo %s no disponible: %s", metodo, error)
            return None, info

    def elegir(clave):
        if clave not in MODELOS:
            raise HTTPException(422, "Modelo desconocido.")
        return app.state.modelos[clave]

    def emitir(clave=MODELO_DEFECTO, origen="manual"):
        modelo, info = elegir(clave)
        if clave == MODELO_CLASE:
            resultado = emitir_kp(modelo, descargar, reloj)
        else:
            if modelo is None:  # degradado sin componente con viento: se abstiene
                sin_modelo = {"estado": "sin_pronostico", "motivo": "modelo_no_disponible",
                              "modelo": info, "modelo_id": clave}
                guardar_abstencion(carpeta_auditoria, sin_modelo | {"origen": origen}, reloj())
                return sin_modelo
            resultado = emitir_tormentas(modelo, descargar, reloj, app.state.corte_tormentas,
                                         app.state.fallback, app.state.corte_fallback)
            if resultado.get("modo_modelo") == "kp_ampliado":
                info = app.state.info_fallback | {"version": info["version"], "version_sistema": info["version"]}
                resultado["modelo_usado_version"] = app.state.info_fallback["version"]
        resultado |= {"modelo": info, "modelo_id": clave, "origen": origen}
        if resultado["estado"] == "emitido":
            resultado["auditoria_id"] = guardar_auditoria(carpeta_auditoria / "directo", resultado)
        else:
            guardar_abstencion(carpeta_auditoria, resultado, reloj())
        LOG.info("Directo %s: %s", resultado["objetivo_inicio"],
                 resultado.get("motivo", resultado["estado"]))
        return resultado

    # Estado del ciclo automático en memoria (se reinicia con el servicio); /health lo muestra.
    ciclo = {"activo": os.getenv("KP_EMISION_AUTO") == "1", "ultimo_intento": None,
             "ultimo_estado": None, "ultima_emision": None}

    async def emision_automatica():
        """La emisión automática usa el modelo por defecto (el mixto Kp + viento solar,
        con su respaldo solo-Kp declarado); el modelo de clase queda como opción."""
        # Idempotente por bloque y versión: si el servicio ya emitió automáticamente para el
        # bloque objetivo (reintento tras un fallo posterior al guardado, dos instancias solapadas),
        # no guarda otra. Las emisiones manuales (web) no cuentan y siguen guardándose.
        objetivo = reloj().floor("3h") + BLOQUE
        version = elegir(MODELO_DEFECTO)[1].get("version")
        if await asyncio.to_thread(existe_emision, carpeta_auditoria, version, objetivo, "automatica"):
            LOG.info("Emisión automática omitida: el bloque %s ya tiene una emisión automática.", objetivo)
            return {"estado": "ya_emitido", "motivo": "emision_automatica_existente",
                    "objetivo_inicio": objetivo.isoformat(), "modelo_id": MODELO_DEFECTO}
        return await asyncio.to_thread(emitir, MODELO_DEFECTO, "automatica")

    async def ciclo_automatico():
        """Con KP_EMISION_AUTO=1 emite sola 90 s después de cada cierre de bloque de 3 h UTC.
        GFZ tarda en publicar: si no hay datos reintenta cada 2 min, hasta 5 reintentos (6 intentos en total).
        Si una pestaña abierta también emite en el mismo bloque, el seguimiento cuenta solo la primera emisión
        de cada bloque (registros.seguimiento)."""
        while True:
            cierre = reloj().ceil("3h") if reloj() != reloj().floor("3h") else reloj() + BLOQUE
            await asyncio.sleep(max(0, (cierre + pd.Timedelta(seconds=90) - reloj()).total_seconds()))
            for _ in range(6):
                ciclo["ultimo_intento"] = reloj().isoformat()
                try:
                    resultado = await emision_automatica()
                    ciclo["ultimo_estado"] = resultado["estado"]
                    if resultado["estado"] in ("emitido", "ya_emitido"):
                        if resultado["estado"] == "emitido":
                            ciclo["ultima_emision"] = ciclo["ultimo_intento"]
                        break
                except Exception as error:  # el ciclo no debe morir por un fallo puntual
                    ciclo["ultimo_estado"] = "error"
                    LOG.error("Emisión automática fallida: %s", error)
                await asyncio.sleep(120)

    @asynccontextmanager
    async def iniciar(app):
        app.state.modelo, app.state.info = cargar(ruta_modelo, ENTRADAS_MODELO, "OMNI2 histórico")
        app.state.operativo, app.state.info_operativo = cargar(ruta_operativo, COLUMNAS_KP, METODO_KP)
        ruta_b = Path(ruta_tormentas or os.getenv("KP_STORM_MODEL_PATH",
                                                 str(carpeta_evaluacion / MODELOS["kp_viento_solar"]["archivo"])))
        def validar_metadatos(ruta):
            """Coteja el hash y el corte ANTES de deserializar el Joblib; devuelve
            (corte, bytes) para deserializar exactamente lo verificado."""
            try:
                contenido = ruta.read_bytes()
                metadatos = json.loads(ruta.with_suffix(".json").read_text(encoding="utf-8"))
                if metadatos["sha256_modelo"] != hashlib.sha256(contenido).hexdigest():
                    raise ValueError("El umbral no corresponde al modelo.")
                corte = metadatos["corte_tormenta"]
                if type(corte) not in (int, float) or not 0 <= corte <= 9:
                    raise ValueError("Corte inválido.")
                return corte, contenido
            except (OSError, ValueError, KeyError, TypeError):
                return None, None

        def cargar_mixto(ruta, columnas, tipo):
            corte, contenido = validar_metadatos(ruta)
            if corte is None:
                return None, {"estado": "no_disponible", "version": None, "metodo": tipo,
                              "motivo": "metadatos_no_validos"}, None
            modelo, info = cargar(ruta, columnas, tipo, contenido)
            return modelo, info, corte if modelo is not None else None

        modelo_b, info_b, app.state.corte_tormentas = cargar_mixto(
            ruta_b, MODELOS["kp_viento_solar"]["entradas"], MODELOS["kp_viento_solar"]["tipo"])
        ruta_fallback = ruta_b.with_name("modelo_kp_ampliado.joblib")
        app.state.fallback, app.state.info_fallback, app.state.corte_fallback = cargar_mixto(
            ruta_fallback, MODELOS["kp_viento_solar"]["entradas"][:15], "Kp ampliado (sin viento)")
        # El mixto solo se ofrece cargado si sus dos componentes lo están; con uno, degradado.
        if info_b["estado"] == "cargado" or app.state.info_fallback["estado"] == "cargado":
            info_b = info_b | {"estado": "cargado" if info_b["estado"] == app.state.info_fallback["estado"] == "cargado" else "degradado",
                               "componentes": {"viento": info_b["estado"] if info_b["estado"] != "degradado" else "cargado",
                                               "respaldo": app.state.info_fallback["estado"]}}
        # Una versión del sistema mixto identifica ambos artefactos y sus cortes.
        info_b = info_b | {"version_viento": info_b["version"],
                           "version_fallback": app.state.info_fallback["version"],
                           "version": hashlib.sha256(json.dumps([info_b["version"],
                               app.state.info_fallback["version"], app.state.corte_tormentas,
                               app.state.corte_fallback]).encode()).hexdigest()}
        app.state.modelos = {MODELO_CLASE: (app.state.operativo, app.state.info_operativo),
                             MODELO_DEFECTO: (modelo_b, info_b)}
        app.state.emision_automatica = emision_automatica
        tarea = asyncio.create_task(ciclo_automatico()) if os.getenv("KP_EMISION_AUTO") == "1" else None
        yield
        if tarea:
            tarea.cancel()

    app = FastAPI(title="Pronóstico geomagnético", lifespan=iniciar)

    @app.middleware("http")
    async def registrar_peticion(request: Request, call_next):
        # Una línea por petición con request_id, ruta, código y duración. Sin cuerpo ni query.
        identificador = uuid4().hex[:12]
        inicio = time.perf_counter()
        try:
            respuesta = await call_next(request)
        except Exception:
            LOG.exception("peticion_fallida request_id=%s metodo=%s ruta=%s",
                          identificador, request.method, request.url.path)
            respuesta = JSONResponse(
                {"error": {"code": "internal_error", "message": "Error interno",
                           "request_id": identificador}}, status_code=500)
        nivel = LOG.error if respuesta.status_code >= 500 else LOG.info
        nivel("peticion request_id=%s metodo=%s ruta=%s estado=%d ms=%.1f", identificador,
              request.method, request.url.path, respuesta.status_code,
              (time.perf_counter() - inicio) * 1000)
        respuesta.headers["X-Request-ID"] = identificador
        return respuesta
    app.mount("/assets", StaticFiles(directory=Path(__file__).with_name("web_assets")), name="assets")

    @app.get("/", include_in_schema=False)
    def pagina():
        return FileResponse(Path(__file__).with_name("web.html"), media_type="text/html")

    @app.get("/health")
    def health():
        # El modelo principal de la aplicación es el sistema mixto (MODELO_DEFECTO):
        # el servicio solo está "ok" si ese sistema está cargado con sus dos componentes.
        info_mixto = app.state.modelos.get(MODELO_DEFECTO, (None, {"estado": "no_disponible"}))[1]
        estado_mixto = info_mixto.get("estado", "no_disponible")
        checks = {"modelo_historico": "ok" if app.state.modelo is not None else "no disponible",
                  "modelo_operativo": "ok" if app.state.operativo is not None else "no disponible",
                  "modelo_mixto": estado_mixto}
        return {"estado": "ok" if estado_mixto == "cargado" else "degradado", "checks": checks,
                "modelo": app.state.info, "modelo_operativo": app.state.info_operativo,
                "modelo_mixto": info_mixto, "ciclo_automatico": dict(ciclo)}

    @app.get("/api/modelos")
    def modelos():
        salida = {"defecto": MODELO_DEFECTO, "modelos": []}
        for clave, valor in MODELOS.items():
            info = elegir(clave)[1]
            entrada = {"id": clave, "nombre": valor["nombre"], "experimental": valor["experimental"],
                       "estado": info["estado"], "sha256": info["version"]}
            if clave == "kp_viento_solar":
                entrada |= {"sha256_viento": info.get("version_viento"),
                            "sha256_respaldo": app.state.info_fallback["version"],
                            "corte_tormenta": app.state.corte_tormentas,
                            "corte_respaldo": app.state.corte_fallback}
            salida["modelos"].append(entrada)
        return salida

    @app.post("/api/pronostico")
    def pronostico(modelo: str | None = None, model: str | None = None, _: None = Depends(limite_post)):
        # "model" queda como alias heredado del parámetro en español "modelo".
        try:
            return emitir(modelo or model or MODELO_DEFECTO)
        except OSError as error:
            LOG.error("No se pudo guardar la emisión: %s", error)
            raise HTTPException(503, "No se pudo registrar el pronóstico.") from error

    @app.get("/api/viento")
    def viento():
        return revisar_viento(descargar, reloj)

    @app.get("/api/seguimiento")
    def emisiones(dias: int = Query(7, ge=1, le=90), modelo: str | None = None,
                  model: str | None = None):
        ahora = reloj()
        return seguimiento(carpeta_auditoria, elegir(modelo or model or MODELO_DEFECTO)[1]["version"],
                           ahora - pd.Timedelta(days=dias), ahora)

    resumidor = Resumidor(completar)

    @app.get("/api/pronosticos/{identificador}/resumen")
    def resumen_pronostico(identificador: UUID):
        """Texto de la emisión redactado por Groq con contexto cerrado, o plantilla local.
        El Kp no sale de aquí: lo calculó el modelo y ya está en el registro."""
        ruta = carpeta_auditoria / "directo" / f"{identificador.hex}.json"
        if not ruta.is_file():
            raise HTTPException(404, "Pronóstico no encontrado.")
        return resumidor.resumen(leer_auditoria_tolerante(ruta, "Pronóstico no encontrado."))

    @app.post("/api/pronosticos/{identificador}/observacion")
    def actualizar_observacion(identificador: UUID, _: None = Depends(limite_post)):
        ruta = carpeta_auditoria / "directo" / f"{identificador.hex}.json"
        if not ruta.is_file():
            raise HTTPException(404, "No existe ese pronóstico.")
        pronostico = leer_auditoria_tolerante(ruta, "No existe ese pronóstico.")
        bloque = pd.Timestamp(pronostico["objetivo_inicio"])
        anterior = mejor_observacion(carpeta_auditoria, bloque)
        if anterior and anterior["calidad"] == "def":
            return con_observacion(pronostico, anterior)

        nueva = observar_kp(bloque, descargar, reloj)
        if nueva["estado"] == "disponible":
            try:
                guardar_auditoria(carpeta_bloque(carpeta_auditoria, bloque), nueva)
            except OSError as error:
                raise HTTPException(503, "No se pudo conservar la observación.") from error
            mejor = mejor_observacion(carpeta_auditoria, bloque)
            return con_observacion(pronostico, mejor)
        if anterior is not None:
            return con_observacion(pronostico, anterior) | {"actualizacion": nueva["estado"]}
        return nueva

    def leer_auditoria_tolerante(ruta, mensaje_404):
        try:
            return leer_auditoria(ruta)
        except (OSError, ValueError):
            LOG.warning("Auditoría corrupta o ilegible: %s", ruta)
            raise HTTPException(404, mensaje_404)

    @app.get("/api/evaluacion")
    def evaluacion():
        ruta = carpeta_evaluacion / "evaluacion.json"
        if not ruta.is_file():
            return {"estado": "informe_no_disponible", "periodos": {}}
        informe = leer_auditoria_tolerante(ruta, "Informe no disponible.")
        return informe | {
            "estado": "disponible",
            "corresponde_modelo_cargado": (
                informe.get("modelo_sha256") is not None
                and informe["modelo_sha256"] == app.state.info_operativo["version"]
            ),
        }

    @app.get("/api/evaluacion-servido")
    def evaluacion_servido():
        """Medida del sistema mixto servido (scripts/evaluar_artefacto_servido.py), versionada en el repo.
        Solo se da por válida si los hashes de los dos artefactos del informe son los cargados."""
        try:
            informe = json.loads(ruta_informe_servido.read_text(encoding="utf-8"))
            artefactos = informe["artefactos"]
            informe["periodos"]
            hashes = (artefactos["modelo_tormentas"]["sha256"], artefactos["modelo_kp_ampliado"]["sha256"])
            cortes = (artefactos["modelo_tormentas"].get("corte"), artefactos["modelo_kp_ampliado"].get("corte"))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return {"estado": "informe_no_disponible", "periodos": {}}
        cargados = (app.state.modelos[MODELO_DEFECTO][1].get("version_viento"),
                    app.state.info_fallback.get("version"))
        cortes_cargados = (app.state.corte_tormentas, app.state.corte_fallback)
        # Mismos artefactos (hash) y mismos umbrales de decisión: con otro corte el informe no describe lo servido.
        coincide = (None not in cargados and hashes == cargados
                    and None not in cortes and None not in cortes_cargados
                    and all(isinstance(c, (int, float)) and abs(c - k) < 1e-9
                            for c, k in zip(cortes, cortes_cargados)))
        return informe | {"estado": "disponible", "corresponde_modelo_cargado": coincide}

    @app.get("/api/evaluacion/{periodo}")
    def serie_evaluacion(periodo: str, inicio: date, dias: int = Query(7, ge=1, le=31)):
        if periodo not in {"validacion", "gfz2026", "omni"}:
            raise HTTPException(404, "Periodo de evaluación desconocido.")
        ruta = carpeta_evaluacion / f"evaluacion_{periodo}.csv"
        if not ruta.is_file():
            raise HTTPException(404, "Ese informe aún no está disponible.")
        datos = pd.read_csv(ruta)
        desde = pd.Timestamp(inicio, tz="UTC")
        marcas = pd.to_datetime(datos["bloque"], utc=True)
        seleccion = marcas.between(desde, desde + pd.Timedelta(days=dias), inclusive="left")
        serie = datos.loc[seleccion].rename(columns={"bloque": "objetivo_inicio"})
        return {"serie": json.loads(serie.to_json(orient="records"))}

    @app.post("/api/historico")
    def historico(dia: date, _: None = Depends(limite_post)):
        resultado = {"modo": "historico", "fuente": "NASA OMNI2 horario",
                     "modelo": app.state.info, "dia": dia.isoformat(), "serie": []}
        if app.state.modelo is None:
            return resultado | {"estado": "sin_pronostico", "motivo": "modelo_no_disponible"}
        if not 1963 <= dia.year <= reloj().year or dia > reloj().date():
            raise HTTPException(422, "Elige un día histórico UTC válido.")
        try:
            serie, archivos = reproducir_dia(dia, carpeta_omni, app.state.modelo, reloj)
        except (OmniLoadError, OmniValidationError, pd.errors.ParserError, ValueError, OSError) as error:
            LOG.warning("Error al reproducir %s: %s", dia, error)
            return resultado | {"estado": "sin_pronostico", "motivo": "archivo_omni_invalido"}
        resultado |= {"serie": serie, "archivos": archivos, "consulta_archivo": reloj().isoformat()}
        predichos = [fila for fila in serie if fila["kp_previsto"] is not None]
        if not predichos:
            return resultado | {"estado": "sin_pronostico", "motivo": "ventanas_omni_incompletas"}

        resultado["estado"] = "reproducido"
        try:
            resultado["auditoria_id"] = guardar_auditoria(carpeta_auditoria, resultado)
        except OSError as error:
            LOG.error("No se pudo guardar la auditoría histórica: %s", error)
            raise HTTPException(503, "No se pudo guardar la auditoría de la predicción.") from error
        resumen = complete("mock", f"Resume la reproducción OMNI de {dia} con {len(predichos)} bloques calculados.")
        LOG.info("Histórico %s: %d bloques, auditoría %s", dia, len(predichos), resultado["auditoria_id"])
        return resultado | {"ia": {"proveedor": resumen.provider, "texto": resumen.text, "simulada": True}}

    @app.get("/api/observacion")
    def observacion(bloque: str | None = None):
        if bloque is None:
            inicio = reloj().floor("3h") - BLOQUE
        else:
            inicio = pd.to_datetime(bloque, utc=True, errors="coerce")
            if pd.isna(inicio) or inicio != inicio.floor("3h"):
                raise HTTPException(422, "Indica el inicio UTC de un bloque de tres horas.")
        return observar_kp(inicio, descargar, reloj)

    @app.get("/api/kp-observado")
    def kp_observado(desde: date, dias: int = Query(7, ge=1, le=31)):
        inicio = pd.Timestamp(desde, tz="UTC")
        if inicio < pd.Timestamp("1932-01-01", tz="UTC"):
            raise HTTPException(422, "GFZ publica Kp desde 1932.")
        return observar_rango(inicio, dias, descargar, reloj)

    return app
