"""Auditoría local de las emisiones y sus observaciones GFZ, con retención limitada."""

import json
import os
import time
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

import pandas as pd

from .evaluacion import resumen_comparacion


def guardar_auditoria(carpeta: Path, resultado: dict) -> str:
    carpeta.mkdir(parents=True, exist_ok=True)
    identificador = uuid4().hex
    ruta = carpeta / f"{identificador}.json"
    temporal = None
    try:
        with NamedTemporaryFile(dir=carpeta, delete=False, mode="w", encoding="utf-8") as archivo:
            temporal = Path(archivo.name)
            json.dump(resultado, archivo, ensure_ascii=False, indent=2, allow_nan=False)
        temporal.replace(ruta)
    finally:
        if temporal is not None:
            temporal.unlink(missing_ok=True)
    raiz = carpeta.parent if carpeta.name == "directo" else carpeta
    if carpeta.parent.name == "observaciones":
        raiz = carpeta.parent.parent
    podar_antiguos(raiz, int(os.getenv("KP_RETENCION_DIAS", "90")))
    return identificador


def _texto(valor) -> str | None:
    return None if valor is None else str(valor)


def guardar_abstencion(carpeta: Path, resultado: dict, ahora: pd.Timestamp) -> str | None:
    """Guarda por qué una emisión no produjo pronóstico, en `abstenciones/` (aparte de `directo/`).

    No cambia el seguimiento ni la cobertura: solo deja constancia consultable del motivo. Una
    emisión manual repetida con el mismo bloque y motivo no se vuelve a guardar; la automática
    guarda cada intento. Un fallo de escritura no debe romper la emisión."""
    registro = {
        "registrado": ahora.isoformat(), "estado": str(resultado.get("estado")),
        "motivo": str(resultado.get("motivo")), "origen": resultado.get("origen"),
        "modelo_id": resultado.get("modelo_id"),
        "objetivo_inicio": _texto(resultado.get("objetivo_inicio")), "objetivo_fin": _texto(resultado.get("objetivo_fin")),
    }
    destino = carpeta / "abstenciones"
    try:
        if registro["origen"] != "automatica":
            for ruta in destino.glob("*.json"):
                try:
                    r = leer_auditoria(ruta)
                except (ValueError, OSError):
                    continue
                if isinstance(r, dict) and all(r.get(k) == registro[k] for k in ("origen", "objetivo_inicio", "motivo", "modelo_id")):
                    return None
        return guardar_auditoria(destino, registro)
    except (OSError, ValueError, TypeError):
        return None


def resumen_abstenciones(carpeta: Path, desde: pd.Timestamp, limite: int = 10) -> dict:
    """Cuenta las abstenciones registradas desde `desde` y devuelve las más recientes."""
    filas = []
    for ruta in (carpeta / "abstenciones").glob("*.json"):
        try:
            r = leer_auditoria(ruta)
            if pd.Timestamp(r["registrado"]) >= desde:
                filas.append(r)
        except (ValueError, KeyError, TypeError, OSError):
            continue
    filas.sort(key=lambda r: r["registrado"], reverse=True)
    motivos = {}
    for r in filas:
        motivos[r.get("motivo")] = motivos.get(r.get("motivo"), 0) + 1
    return {"total": len(filas), "por_motivo": motivos, "recientes": filas[:limite]}


def podar_antiguos(carpeta: Path, dias: int) -> int:
    """Borra los JSON de auditoría con antigüedad (mtime) mayor que `dias`.
    Limita el volumen persistente del registro; el seguimiento solo ve esa ventana."""
    if dias <= 0 or not carpeta.is_dir():
        return 0
    limite = time.time() - dias * 86400
    borrados = 0
    for ruta in carpeta.rglob("*.json"):
        try:
            if ruta.stat().st_mtime < limite:
                ruta.unlink()
                borrados += 1
        except OSError:
            continue
    return borrados


def existe_emision(carpeta: Path, version: str | None, objetivo: pd.Timestamp, origen: str) -> bool:
    """True si ya hay una emisión de ese origen para el bloque objetivo y la versión del sistema.

    Hace idempotente la emisión programada: repetirla para el mismo bloque y versión no guarda
    otro registro. Las emisiones manuales no se ven afectadas. Un registro ilegible se ignora."""
    for ruta in (carpeta / "directo").glob("*.json"):
        try:
            r = leer_auditoria(ruta)
            if (r.get("origen") == origen and r["modelo"]["version"] == version
                    and pd.Timestamp(r["objetivo_inicio"]) == objetivo):
                return True
        except (ValueError, KeyError, TypeError, OSError):
            continue
    return False


def leer_auditoria(ruta: Path) -> dict:
    registro = json.loads(ruta.read_text(encoding="utf-8"))
    if not isinstance(registro, dict):
        raise ValueError("La auditoría no es un objeto JSON.")
    return registro


def carpeta_bloque(carpeta: Path, bloque: pd.Timestamp) -> Path:
    return carpeta / "observaciones" / bloque.strftime("%Y%m%d%H")


def mejor_observacion(carpeta: Path, bloque: pd.Timestamp) -> dict | None:
    registros = []
    for ruta in carpeta_bloque(carpeta, bloque).glob("*.json"):
        try:
            r = leer_auditoria(ruta)
            r["calidad"], r["recepcion"], r["kp_observado"]
        except (ValueError, KeyError, TypeError, OSError):
            continue  # una observación ilegible no tumba el seguimiento
        registros.append(r)
    return max(registros, key=lambda r: (r["calidad"] == "def", r["recepcion"]), default=None)


def con_observacion(pronostico: dict, observacion: dict) -> dict:
    return observacion | {
        "error_absoluto": abs(pronostico["kp_previsto"] - observacion["kp_observado"]),
        "error_persistencia": abs(pronostico["kp_persistencia"] - observacion["kp_observado"]),
    }


# Emisión automática: 90 s tras el cierre y hasta 5 reintentos cada 2 min (ver web.ciclo_automatico).
ESPERA_CIERRE = pd.Timedelta(seconds=90)
VENTANA_EMISION = ESPERA_CIERRE + pd.Timedelta(minutes=10, seconds=30)


def frescura(emisiones: list, ahora: pd.Timestamp) -> dict:
    """Estado de frescura del servicio a partir de las emisiones registradas.

    `emisiones` son tuplas (momento de emisión, inicio del bloque objetivo, origen).
    Una emisión hecha a las HH:00:90 s apunta al bloque que empieza 3 h después del cierre.
    El estado es `al_dia` si el bloque esperado ya tiene emisión, `en_ventana` mientras
    la emisión automática aún puede llegar, `retrasada` si pasó esa ventana sin emisión
    y `sin_datos` si no hay ninguna emisión registrada."""
    bloque = pd.Timedelta(hours=3)
    cierre = ahora.floor("3h")
    if ahora < cierre + ESPERA_CIERRE:
        cierre -= bloque
    esperado = cierre + bloque
    proxima = cierre + bloque + ESPERA_CIERRE
    ultima = max(emisiones, key=lambda e: e[0], default=None)
    automaticas = [e for e in emisiones if e[2] == "automatica"]
    ultima_auto = max(automaticas, key=lambda e: e[0], default=None)
    if not emisiones:
        estado = "sin_datos"
    elif any(e[1] == esperado for e in emisiones):
        estado = "al_dia"
    elif ahora < cierre + VENTANA_EMISION:
        estado = "en_ventana"
    else:
        estado = "retrasada"
    return {
        "estado": estado,
        "bloque_esperado": esperado.isoformat(),
        "proxima_emision_esperada": proxima.isoformat(),
        "ultima_emision": ultima[0].isoformat() if ultima else None,
        "ultima_emision_objetivo": ultima[1].isoformat() if ultima else None,
        "ultima_emision_automatica": ultima_auto[0].isoformat() if ultima_auto else None,
        "ultima_emision_automatica_objetivo": ultima_auto[1].isoformat() if ultima_auto else None,
    }


def seguimiento(carpeta: Path, version: str | None, desde: pd.Timestamp, ahora: pd.Timestamp) -> dict:
    primeras = {}
    emisiones = 0
    modos = {}
    vigente = None
    todas = []
    for ruta in (carpeta / "directo").glob("*.json"):
        try:
            r = leer_auditoria(ruta)
            r["emision"]  # sin emisión el registro no sirve: se trata como ilegible
            if r["modelo"]["version"] != version or pd.Timestamp(r["objetivo_inicio"]) < desde:
                continue
        except (ValueError, KeyError, TypeError, OSError):
            continue  # un registro ilegible no tumba el seguimiento
        emisiones += 1
        todas.append((pd.Timestamp(r["emision"]), pd.Timestamp(r["objetivo_inicio"]), r.get("origen")))
        if r.get("modo_modelo"):
            modos[r["modo_modelo"]] = modos.get(r["modo_modelo"], 0) + 1
        bloque = r["objetivo_inicio"]
        r |= {"auditoria_id": ruta.stem}
        if bloque not in primeras or r["emision"] < primeras[bloque]["emision"]:
            primeras[bloque] = r
        if pd.Timestamp(bloque) > ahora and (vigente is None or r["emision"] > vigente["emision"]):
            vigente = r

    serie = []
    for bloque, pronostico in sorted(primeras.items()):
        observacion = mejor_observacion(carpeta, pd.Timestamp(bloque))
        serie.append(pronostico | {
            "kp_observado": observacion["kp_observado"] if observacion else None,
            "observacion": con_observacion(pronostico, observacion) if observacion else None,
            "cerrado": pd.Timestamp(pronostico["objetivo_fin"]) <= ahora,
        })

    cerrados = sum(fila["cerrado"] for fila in serie)
    # Cobertura de observación: solo bloques ya cerrados, que son los que pueden tener observación.
    de_cerrados = [fila for fila in serie if fila["cerrado"]]
    comparacion = (resumen_comparacion(pd.DataFrame(de_cerrados), len(de_cerrados))
                   if de_cerrados else {"bloques": 0, "esperados": 0, "cobertura": None})
    # Cobertura de emisión: bloques cerrados del periodo con al menos una emisión frente a
    # los que el servicio debía cubrir. Es distinta de la cobertura de observación
    # (pares pronóstico-observación sobre bloques emitidos), que está en "comparacion".
    primero = desde.ceil("3h")
    programados = len(pd.date_range(primero, ahora.floor("3h"), freq="3h", inclusive="left")) if ahora.floor("3h") > primero else 0
    emitidos = sum(1 for b in primeras if pd.Timestamp(b) >= primero and pd.Timestamp(b) + pd.Timedelta(hours=3) <= ahora)
    cobertura_emision = {"programados": programados, "emitidos": emitidos,
                         "cobertura": emitidos / programados if programados else None}
    definitivos = sum((fila["observacion"] or {}).get("calidad") == "def" for fila in serie)
    return {
        "serie": serie, "emisiones": emisiones, "cerrados": cerrados, "definitivos": definitivos,
        "modos": modos, "cobertura_emision": cobertura_emision,
        "vigente": vigente, "frescura": frescura(todas, ahora),
        "desde": desde.isoformat(), "comparacion": comparacion,
        "abstenciones": resumen_abstenciones(carpeta, desde),
        "estado": "evaluacion_pendiente" if comparacion["bloques"] < 30 else "muestra_operativa",
    }
