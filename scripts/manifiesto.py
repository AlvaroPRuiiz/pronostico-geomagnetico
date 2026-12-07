"""Manifiesto de referencia: hashes SHA-256 de datos crudos y artefactos, y cortes publicados.

Uso:
  python scripts/manifiesto.py generar     # escribe manifiesto.json desde los archivos locales
  python scripts/manifiesto.py verificar   # falla (exit 1) si algun hash difiere del manifiesto

El manifiesto fija la IDENTIDAD de los insumos evaluados: quien reentrene con otra
version de dependencias obtendra artefactos distintos (cortes sensibles a la version,
ver README) y la verificacion lo hace visible. Los artefactos y datos no estan en Git.
"""
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DATOS = RAIZ / "data" / "raw"
ARTEFACTOS = sorted((RAIZ / "data" / "processed").glob("modelo_*.joblib"))
# Solo los artefactos que produce el build documentado (data/processed/, sin
# subdirectorios): el comando experimental escribe copias idénticas en
# data/processed/experimento/, cubiertas por los mismos hashes.


def sha256(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def contenido() -> dict:
    artefactos = {}
    for ruta in ARTEFACTOS:
        entrada = {"sha256": sha256(ruta), "bytes": ruta.stat().st_size}
        lado = ruta.with_suffix(".json")
        if lado.is_file():
            meta = json.loads(lado.read_text(encoding="utf-8"))
            if "corte_tormenta" in meta:
                entrada["corte_tormenta"] = meta["corte_tormenta"]
            if meta.get("sha256_modelo") and meta["sha256_modelo"] != entrada["sha256"]:
                entrada["aviso"] = "el sha256 del JSON lateral no coincide con el archivo"
        artefactos[str(ruta.relative_to(RAIZ))] = entrada
    datos = {ruta.name: sha256(ruta) for ruta in sorted(DATOS.glob("*")) if ruta.suffix in (".wdc", ".dat")}
    return {"version": 1,
            "generado": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "entorno": {"python": "3.12 (ver .python-version)",
                        "dependencias": "requirements-lock.txt (transitivas fijadas)",
                        "semilla_entrenamiento": 42},
            "datos": datos, "artefactos": artefactos}


def verificar(directorio_artefactos: Path | None = None, directorio_datos: Path | None = None) -> int:
    """Comprueba datos y artefactos contra manifiesto.json. Con
    `directorio_artefactos`, los artefactos se buscan por nombre de archivo en
    ese directorio (salida efectiva del build) en vez de su ruta canónica. Con
    `directorio_datos`, los datos se buscan en esa carpeta (la que usó el entrenamiento)
    en vez de en `data/raw`."""
    esperado = json.loads((RAIZ / "manifiesto.json").read_text(encoding="utf-8"))
    fallos = []
    for nombre, huella in esperado["datos"].items():
        ruta = (Path(directorio_datos) if directorio_datos is not None else DATOS) / nombre
        if not ruta.is_file() or sha256(ruta) != huella:
            fallos.append(f"dato {nombre}")
    for nombre, entrada in esperado["artefactos"].items():
        ruta = (Path(directorio_artefactos) / Path(nombre).name
                if directorio_artefactos is not None else RAIZ / nombre)
        if not ruta.is_file() or sha256(ruta) != entrada["sha256"]:
            fallos.append(f"artefacto {nombre}")
            continue
        lado = ruta.with_suffix(".json")
        meta = json.loads(lado.read_text(encoding="utf-8")) if lado.is_file() else {}
        if "corte_tormenta" in entrada and meta.get("corte_tormenta") != entrada["corte_tormenta"]:
            fallos.append(f"corte de {nombre} (lateral {meta.get('corte_tormenta')}, "
                          f"esperado {entrada['corte_tormenta']})")
        if meta.get("sha256_modelo") != entrada["sha256"]:
            fallos.append(f"sha256 del JSON lateral de {nombre}")
    if fallos:
        print("MANIFIESTO NO COINCIDE:", ", ".join(fallos))
        return 1
    print(f"Manifiesto verificado: {len(esperado['datos'])} datos y {len(esperado['artefactos'])} artefactos coinciden.")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("generar", "verificar"):
        sys.exit(__doc__)
    if sys.argv[1] == "generar":
        (RAIZ / "manifiesto.json").write_text(json.dumps(contenido(), indent=2, ensure_ascii=False) + "\n",
                                              encoding="utf-8")
        print("manifiesto.json escrito")
    else:
        sys.exit(verificar())
