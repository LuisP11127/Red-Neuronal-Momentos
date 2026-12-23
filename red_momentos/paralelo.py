"""Prueba en paralelo: qué habrían mostrado otras variantes de la red, sin cambiar la lista del día.

Las variantes puntúan las mismas candidatas de cada predicción, con las señales, la hora y el precio que guardó
``predicciones/AAAA-MM-DD.json``. Este módulo solo escribe en ``paralelo/``: no toca ``predicciones/``, ``modelo/``
ni la web.

- ``logistica_2021``: la misma regresión logística, entrenada también con 2021 y 2022.
- ``logistica_arboles_2021``: la media del puesto en su día de esa logística y de los árboles de gradiente,
  entrenados los dos también con 2021 y 2022.

    python -m red_momentos.paralelo entrenar   # paralelo/modelos.json
    python -m red_momentos.paralelo puntuar    # paralelo/listas/AAAA-MM-DD.json, las 3 de cada variante
    python -m red_momentos.paralelo medir      # paralelo/resultados.csv y paralelo/INFORME.md
    python -m red_momentos.paralelo historia   # rehace paralelo/filas-2021-2022.csv.gz (descarga velas diarias)

**Sin mirar el futuro.** Un día solo se puntúa con modelos entrenados con días cuyos 10 días ya habían terminado
cuando salió su lista, y una lista guardada no se vuelve a calcular.

**Ganancia.** Se entra al precio y la hora de la lista y se sale en el objetivo, en el stop o a los 10 días, con velas
de 15 minutos. Si objetivo y stop caen en la misma vela, cuenta el stop; si una vela abre por debajo del stop, se
sale a esa apertura. El informe resta ``COSTE`` por operación. No incluye el funding ni el deslizamiento.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Optional

import numpy as np

from . import aciertos, etiquetas, red, senales
from .aciertos import DIA_MS, INTERVALO, PASO, VENTANA
from .binance import Binance, Vela
from .etiquetas import _num

CARPETA = Path("paralelo")
HISTORIA = CARPETA / "filas-2021-2022.csv.gz"
MODELOS = CARPETA / "modelos.json"
LISTAS = CARPETA / "listas"
RESULTADOS = CARPETA / "resultados.csv"
INFORME = CARPETA / "INFORME.md"

ACTUAL = "actual"
# Variante → modelos cuyo puesto en el día se promedia.
VARIANTES = {"logistica_2021": ("logistica",), "logistica_arboles_2021": ("logistica", "arboles")}
NOMBRES = {ACTUAL: "Actual (la que se muestra)", "logistica_2021": "Logística con 2021-2022",
           "logistica_arboles_2021": "Logística y árboles con 2021-2022"}
SALIDAS = {"50_20": (50.0, 20.0), "30_15": (30.0, 15.0)}  # objetivo y stop, en %
COSTE = 0.2  # % por operación (compra y venta)
DIAS_REVISION = 60  # días cerrados antes de decidir
DIAS_INTERVALO = 20  # con menos no se da intervalo
BLOQUE = 10  # días seguidos que se remuestrean juntos: sus ventanas de 10 días se solapan
REMUESTREOS = 4000
COLUMNAS = ["fecha", "variante", "puesto", "moneda", "mercado", "simbolo", "hora", "precio", "estado", "pct_maximo",
            "pct_minimo", "ganancia_50_20", "salida_50_20", "ganancia_30_15", "salida_30_15"]


# --- Modelos --------------------------------------------------------------------------------------------

def entrenar_modelos(datos: red.Datos) -> dict[str, red.Red]:
    """Los modelos que usan las variantes, con la configuración y los pesos por racha de ``red``."""
    nombres = dict.fromkeys(n for partes in VARIANTES.values() for n in partes)
    return {n: red.entrenar_red(datos, red.CANDIDATOS[n], con_riesgo=False) for n in nombres}


def juntar(historia: red.Datos, todo: red.Datos) -> red.Datos:
    return red.Datos(*(np.concatenate([getattr(historia, k), getattr(todo, k)])
                       for k in ("fechas", "monedas", "x", "y", "caida")))


def guardar_modelos(ruta: Path, modelos: dict[str, red.Red], hasta: str, filas: int, ahora: datetime) -> None:
    datos = {"datos_hasta": hasta, "filas": filas, "entrenada": ahora.strftime("%Y-%m-%dT%H:%M:%SZ"), "modelos": {}}
    ruta.parent.mkdir(parents=True, exist_ok=True)
    for nombre, modelo in modelos.items():
        temporal = ruta.with_name(f".{nombre}.json")
        modelo.guardar(temporal, {})
        datos["modelos"][nombre] = json.loads(temporal.read_text(encoding="utf-8"))
        temporal.unlink()
    ruta.write_text(json.dumps(datos, separators=(",", ":")) + "\n", encoding="utf-8")


def cargar_modelos(ruta: Path) -> tuple[dict[str, red.Red], dict]:
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    modelos = {}
    for nombre, contenido in datos["modelos"].items():
        temporal = ruta.with_name(f".{nombre}.json")
        temporal.write_text(json.dumps(contenido), encoding="utf-8")
        modelos[nombre] = red.Red.cargar(temporal)
        temporal.unlink()
    return modelos, {k: datos[k] for k in ("datos_hasta", "filas", "entrenada")}


# --- Listas ---------------------------------------------------------------------------------------------

def puestos(puntos: np.ndarray) -> np.ndarray:
    """Puesto de cada puntuación entre las del día, de 0 a 1 (más = mejor); los empates comparten la media."""
    _, indice, cuantas = np.unique(puntos, return_inverse=True, return_counts=True)
    return ((np.cumsum(cuantas) - (cuantas - 1) / 2)[indice]) / len(puntos)


def elegir(prediccion: dict, modelos: dict[str, red.Red]) -> dict[str, list[str]]:
    """Las ``red.POR_DIA`` monedas de cada variante, de mejor a peor, entre las candidatas de una predicción."""
    monedas = prediccion.get("monedas", [])
    if not monedas:
        return {v: [] for v in VARIANTES}
    filas = [{**m["senales"], "mercado": m["mercado"]} for m in monedas]
    orden = {n: puestos(m.puntuar(red.matriz(filas, m.entradas))) for n, m in modelos.items()}
    return {v: [monedas[i]["moneda"] for i in
                np.argsort(-np.mean([orden[n] for n in partes], axis=0), kind="stable")[:red.POR_DIA]]
            for v, partes in VARIANTES.items()}


def se_puede_puntuar(fecha: str, datos_hasta: str) -> bool:
    """Si los 10 días del último día con que se entrenó ya habían terminado cuando salió la lista de ``fecha``."""
    return (date.fromisoformat(fecha) - date.fromisoformat(datos_hasta)).days >= VENTANA


def puntuar_pendientes(predicciones: Path, destino: Path, modelos: dict[str, red.Red], sello: dict,
                       ahora: datetime) -> list[dict]:
    """Guarda la lista de las variantes en cada día que todavía no la tiene."""
    nuevas = []
    for ruta in sorted(predicciones.glob("????-??-??.json")):
        if (destino / ruta.name).exists() or not se_puede_puntuar(ruta.stem, sello["datos_hasta"]):
            continue
        p = json.loads(ruta.read_text(encoding="utf-8"))
        lista = {"fecha": p["fecha"], "hora": p["hora"], "calculada": ahora.strftime("%Y-%m-%dT%H:%M:%SZ"),
                 "datos_hasta": sello["datos_hasta"], "entrenada": sello["entrenada"],
                 "variantes": {ACTUAL: [m["moneda"] for m in p.get("monedas", []) if m.get("mostrar")],
                               **elegir(p, modelos)}}
        destino.mkdir(parents=True, exist_ok=True)
        (destino / ruta.name).write_text(json.dumps(lista, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        nuevas.append(lista)
    return nuevas


# --- Resultados -----------------------------------------------------------------------------------------

def salida(precio: float, velas: list[Vela], objetivo: float, stop: float) -> tuple[float, str]:
    """Ganancia en % (sin costes) y cómo se salió: ``objetivo``, ``stop`` o ``plazo``."""
    arriba, abajo = precio * (1 + objetivo / 100), precio * (1 - stop / 100)
    for v in velas:
        if v.low <= abajo:
            return (min(v.open, abajo) / precio - 1) * 100, "stop"
        if v.high >= arriba:
            return objetivo, "objetivo"
    return (velas[-1].close / precio - 1) * 100, "plazo"


def medir(listas: Path, predicciones: Path, anteriores: list[dict], binance: Binance, ahora: int,
          hilos: int = 8) -> list[dict]:
    """Una fila por día cerrado, variante y moneda. Las ya medidas no se vuelven a calcular."""
    hechas = {(f["fecha"], f["variante"], f["moneda"]): f for f in anteriores}
    filas, por_par = dict(hechas), defaultdict(list)
    for ruta in sorted(listas.glob("????-??-??.json")):
        lista = json.loads(ruta.read_text(encoding="utf-8"))
        desde = aciertos.hora_ms(lista["hora"])
        if desde + VENTANA * DIA_MS + PASO > ahora:
            continue
        p = json.loads((predicciones / ruta.name).read_text(encoding="utf-8"))
        monedas = {m["moneda"]: m for m in p["monedas"]}
        for variante, elegidas in lista["variantes"].items():
            for puesto, nombre in enumerate(elegidas, start=1):
                m = monedas[nombre]
                if (lista["fecha"], variante, nombre) in hechas or not m.get("precio"):
                    continue
                por_par[(m["mercado"], m["simbolo"], desde, float(m["precio"]))].append(
                    {"fecha": lista["fecha"], "variante": variante, "puesto": str(puesto), "moneda": nombre,
                     "mercado": m["mercado"], "simbolo": m["simbolo"], "hora": lista["hora"], "precio": _num(m["precio"])})

    def uno(clave: tuple) -> tuple[tuple, Optional[dict]]:
        mercado, simbolo, desde, precio = clave
        inicio = -(-desde // PASO) * PASO
        ultima = (desde + VENTANA * DIA_MS - 1) // PASO * PASO
        velas, cubierto = binance.velas(mercado, simbolo, INTERVALO, inicio, ultima)
        r = aciertos.evaluar(precio, desde, {v.apertura: v for v in velas}, cubierto)
        if not velas or cubierto < ultima:  # aún sin publicar: se mide otro día
            return clave, None
        medida = {"estado": r.estado, "pct_maximo": _num(r.pct(r.maximo), 2), "pct_minimo": _num(r.pct(r.minimo), 2)}
        for nombre, (objetivo, stop) in SALIDAS.items():
            ganancia, como = salida(precio, velas, objetivo, stop)
            medida.update({f"ganancia_{nombre}": _num(ganancia, 2), f"salida_{nombre}": como})
        return clave, medida

    with ThreadPoolExecutor(max_workers=hilos) as pool:
        for clave, medida in pool.map(uno, sorted(por_par)):
            for f in por_par[clave] if medida else []:
                filas[(f["fecha"], f["variante"], f["moneda"])] = {**f, **medida}
    return sorted(filas.values(), key=lambda f: (f["fecha"], list(NOMBRES).index(f["variante"]), int(f["puesto"])))


def _sumas(filas: list[dict], variante: str, dias: list[str]) -> np.ndarray:
    """Por día: monedas, llegaron, cayeron −20 % sin llegar y las dos ganancias con el coste restado."""
    tabla = np.zeros((len(dias), 5))
    indice = {d: i for i, d in enumerate(dias)}
    for f in filas:
        if f["variante"] == variante and f["fecha"] in indice:
            llego = f["estado"] == "llego"
            tabla[indice[f["fecha"]]] += [1, llego, not llego and float(f["pct_minimo"]) <= red.CAIDA,
                                          float(f["ganancia_50_20"]) - COSTE, float(f["ganancia_30_15"]) - COSTE]
    return tabla


def comparar(filas: list[dict]) -> dict:
    """Medias de cada variante y su diferencia con la actual, con intervalo del 95 % (bloques de ``BLOQUE`` días).

    Solo cuentan los días con las monedas de todas las variantes medidas, para comparar los mismos días.
    """
    variantes = list(NOMBRES)
    por_dia: dict[str, set] = defaultdict(set)
    for f in filas:
        por_dia[f["fecha"]].add(f["variante"])
    dias = sorted(d for d, v in por_dia.items() if v >= set(variantes))
    tablas = {v: _sumas(filas, v, dias) for v in variantes}
    n = len(dias)
    muestras = None
    if n >= DIAS_INTERVALO:
        rng = np.random.default_rng(0)
        inicios = rng.integers(0, n, (REMUESTREOS, -(-n // BLOQUE)))
        muestras = ((inicios[:, :, None] + np.arange(BLOQUE)).reshape(REMUESTREOS, -1)[:, :n]) % n
    resultado = {"dias": n, "desde": dias[0] if dias else None, "hasta": dias[-1] if dias else None, "variantes": {}}
    medias = lambda s: s[..., 1:] / s[..., :1]
    for v in variantes if n else []:
        propia = medias(tablas[v].sum(axis=0))
        fila = {"monedas": int(tablas[v][:, 0].sum()), "llegaron": int(tablas[v][:, 1].sum()), "medias": propia.tolist(),
                "diferencias": (propia - medias(tablas[ACTUAL].sum(axis=0))).tolist(), "intervalos": None}
        if muestras is not None and v != ACTUAL:
            dif = medias(tablas[v][muestras].sum(axis=1)) - medias(tablas[ACTUAL][muestras].sum(axis=1))
            fila["intervalos"] = np.percentile(dif, [2.5, 97.5], axis=0).T.tolist()
        resultado["variantes"][v] = fila
    return resultado


def _es(valor: float, signo: bool = False) -> str:
    return f"{valor:{'+' if signo else ''}.1f}".replace("-", "−").replace(".", ",")


def informe(c: dict) -> str:
    lineas = ["# Prueba en paralelo", "",
              "Variantes que puntúan cada día las mismas candidatas que la red, sin cambiar la lista que se muestra. "
              "Lo genera `python -m red_momentos.paralelo medir`.", "",
              f"Días cerrados: **{c['dias']} de {DIAS_REVISION}** antes de decidir"
              + (f" (listas del {c['desde']} al {c['hasta']})." if c["dias"] else "."), ""]
    if not c["dias"]:
        return "\n".join(lineas + ["Todavía no hay ningún día con sus 10 días terminados."]) + "\n"
    lineas += ["| Variante | Llegaron a +50 % | Diferencia (IC 95 %) | Cayeron −20 % sin llegar | Ganancia +50/−20 | "
               "Diferencia (IC 95 %) | Ganancia +30/−15 |", "|---|---:|---:|---:|---:|---:|---:|"]
    for v, f in c["variantes"].items():
        llegaron, caidas, g50, g30 = f["medias"]

        def dif(k: int, escala: float) -> str:
            if v == ACTUAL:
                return "–"
            texto = _es(f["diferencias"][k] * escala, True)
            if f["intervalos"]:
                a, b = (_es(x * escala, True) for x in f["intervalos"][k])
                texto += f" ({a} a {b})"
            return texto

        lineas.append(f"| {NOMBRES[v]} | {f['llegaron']} de {f['monedas']}: {_es(llegaron * 100)} % | {dif(0, 100)} | "
                      f"{_es(caidas * 100)} % | {_es(g50, True)} % | {dif(2, 1)} | {_es(g30, True)} % |")
    lineas += ["", f"Ganancia media por operación con {_es(COSTE)} % de coste, desde el precio y la hora de la lista, con "
               "velas de 15 minutos; sin funding ni deslizamiento. Las diferencias son en puntos frente a la actual.", ""]
    if c["dias"] < DIAS_INTERVALO:
        lineas.append(f"Con menos de {DIAS_INTERVALO} días cerrados no se da intervalo: las diferencias son casi todo azar.")
    elif c["dias"] < DIAS_REVISION:
        lineas.append("Todavía no hay días suficientes para decidir.")
    else:
        ganan = [NOMBRES[v] for v, f in c["variantes"].items()
                 if v != ACTUAL and f["diferencias"][0] > 0 and f["diferencias"][2] > 0]
        lineas.append("Ganan a la actual en acierto y en ganancia: " + (", ".join(ganan) or "ninguna")
                      + ". Mira también los intervalos: si incluyen el cero, la diferencia puede ser azar.")
    return "\n".join(lineas) + "\n"


# --- Historia 2021-2022 ---------------------------------------------------------------------------------

class _SinFuturos:
    """2021 y 2022 van sin libro ni métricas: el modelo ya sabe tratar las señales que faltan."""

    def senales(self, simbolo: str, fecha: date, volumen_dia: float) -> dict[str, float]:
        return {}


def rehacer_historia(cache: Path, destino: Path, hilos: int = 12) -> int:
    from . import reconstruccion as rec

    binance = Binance()
    desde, fin, hasta = date(2021, 1, 1), date(2022, 12, 31), date(2023, 1, 20)
    rec.CALENTAMIENTO = date(2020, 1, 1)  # la caché tiene que ser otra que la de la reconstrucción
    pares = rec.universo(binance)
    velas = rec.descargar(binance, pares, hasta, cache, hilos)
    filas = [c for c in rec.candidatas(velas, desde) if c.fecha <= fin]
    por_simbolo = {(p.mercado, p.simbolo): v for p, v in velas.items()}
    usados = {(c.mercado, c.simbolo) for c in filas}
    primeras = rec._primeras(binance, [p for p in pares if (p.mercado, p.simbolo) in usados], cache / "primeras.json", hilos)
    resultado = rec.filas(filas, por_simbolo, hasta)
    con_senales = senales.calcular(filas, senales.en_que_listas(filas), por_simbolo, primeras,
                                   datetime.now(timezone.utc), _SinFuturos(), hilos)
    for fila, sen in zip(resultado, con_senales):
        fila.update({k: sen[k] for k in ["completa"] + senales.SENALES})
    rec.escribir(destino, rec.COLUMNAS + ["completa"] + senales.SENALES, resultado)
    return len(resultado)


# --- Línea de comandos ----------------------------------------------------------------------------------

def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Prueba en paralelo de otras variantes, sin cambiar la lista del día.")
    parser.add_argument("paso", choices=["entrenar", "puntuar", "medir", "historia"])
    parser.add_argument("--cache", type=Path, default=Path("cache/velas-1d-2021"), help="solo para historia")
    args = parser.parse_args(argv)
    ahora = datetime.now(timezone.utc)

    if args.paso == "historia":
        print(f"Historia: {rehacer_historia(args.cache, HISTORIA)} filas en {HISTORIA}")
    elif args.paso == "entrenar":
        todo = red.unir(red.leer_reconstruccion(), red.leer_reales())
        datos = juntar(red.leer_reconstruccion(HISTORIA), todo)
        hasta = datos.fechas.max().astype(date).isoformat()
        guardar_modelos(MODELOS, entrenar_modelos(datos), hasta, len(datos), ahora)
        print(f"Prueba en paralelo: modelos entrenados con {len(datos)} filas, hasta el {hasta}.")
    elif args.paso == "puntuar":
        if not MODELOS.exists():
            print("Prueba en paralelo: todavía no hay modelos (python -m red_momentos.paralelo entrenar).")
            return 0
        modelos, sello = cargar_modelos(MODELOS)
        for lista in puntuar_pendientes(aciertos.CARPETA, LISTAS, modelos, sello, ahora):
            print(f"Prueba en paralelo, {lista['fecha']}: "
                  + "; ".join(f"{NOMBRES[v]}: {', '.join(m) or 'ninguna'}" for v, m in lista["variantes"].items()))
    else:
        anteriores = []
        if RESULTADOS.exists():
            with RESULTADOS.open(encoding="utf-8", newline="") as fh:
                anteriores = list(csv.DictReader(fh))
        binance = Binance()
        filas = medir(LISTAS, aciertos.CARPETA, anteriores, binance, int(time.time() * 1000))
        CARPETA.mkdir(exist_ok=True)
        with RESULTADOS.open("w", encoding="utf-8", newline="") as fh:
            escritor = csv.DictWriter(fh, fieldnames=COLUMNAS, lineterminator="\n")
            escritor.writeheader()
            escritor.writerows(filas)
        texto = informe(comparar(filas))
        INFORME.write_text(texto, encoding="utf-8")
        print(texto)
        for aviso in binance.avisos:
            print(f"Aviso: {aviso}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
