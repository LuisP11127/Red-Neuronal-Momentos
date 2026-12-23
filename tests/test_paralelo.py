import json
from datetime import datetime, timezone

import numpy as np
import pytest

from red_momentos import paralelo, red, senales
from red_momentos.binance import Vela

AHORA = datetime(2026, 12, 22, 1, 0, tzinfo=timezone.utc)
SELLO = {"datos_hasta": "2026-12-10", "entrenada": "2026-12-21T01:10:00Z", "filas": 1}


class Falso:
    """Un modelo que puntúa con una señal."""

    def __init__(self, senal):
        self.entradas, self.senal = red.ENTRADAS, red.ENTRADAS.index(senal)

    def puntuar(self, x):
        return x[:, self.senal]


def _prediccion(fecha="2026-12-20", hora="2026-12-22T00:31:00Z"):
    # var_1d ordena A>B>C>D>E; rango_1d, al revés salvo E, que es la peor en las dos.
    valores = {"A": (5, 2), "B": (4, 3), "C": (3, 4), "D": (2, 5), "E": (1, 1)}
    return {"fecha": fecha, "hora": hora, "monedas": [
        {"moneda": m, "mercado": "spot", "simbolo": m + "USDT", "precio": 100.0, "mostrar": m in "CDE",
         "senales": {**{k: None for k in senales.SENALES}, "var_1d": a, "rango_1d": b}} for m, (a, b) in valores.items()]}


def _modelos():
    return {"logistica": Falso("var_1d"), "arboles": Falso("rango_1d")}


def vela(t, o, h, l, c):
    return Vela(t, o, h, l, c, 1.0, 1.0, 1, 0.5, 0.5)


def test_puestos_y_eleccion():
    assert np.allclose(paralelo.puestos(np.array([0.3, 0.1, 0.3, 0.9])), [2.5 / 4, 1 / 4, 2.5 / 4, 1])
    elegidas = paralelo.elegir(_prediccion(), _modelos())
    assert elegidas["logistica_2021"] == ["A", "B", "C"]
    assert set(elegidas["logistica_arboles_2021"]) == {"A", "B", "C"}  # empatan A-D: quedan las primeras de la lista
    assert paralelo.elegir({"monedas": []}, _modelos()) == {v: [] for v in paralelo.VARIANTES}


def test_puntua_solo_dias_que_el_modelo_no_pudo_ver_y_no_repite(tmp_path):
    predicciones, listas = tmp_path / "predicciones", tmp_path / "listas"
    predicciones.mkdir()
    for fecha in ("2026-12-19", "2026-12-20"):
        (predicciones / f"{fecha}.json").write_text(json.dumps(_prediccion(fecha)))
    antes = {r.name: r.read_bytes() for r in predicciones.iterdir()}
    nuevas = paralelo.puntuar_pendientes(predicciones, listas, _modelos(), SELLO, AHORA)
    assert [n["fecha"] for n in nuevas] == ["2026-12-20"]  # el 19 salió antes de que cerraran los datos del 10
    assert nuevas[0]["variantes"]["actual"] == ["C", "D", "E"]
    assert paralelo.puntuar_pendientes(predicciones, listas, _modelos(), SELLO, AHORA) == []
    assert {r.name: r.read_bytes() for r in predicciones.iterdir()} == antes  # la lista del día no se toca


def test_salida():
    sube = [vela(0, 100, 110, 95, 105), vela(1, 105, 151, 104, 150)]
    assert paralelo.salida(100, sube, 50, 20) == (50, "objetivo")
    assert paralelo.salida(100, [vela(0, 100, 160, 79, 150)], 50, 20) == (pytest.approx(-20), "stop")  # las dos: el stop
    assert paralelo.salida(100, [vela(0, 70, 75, 60, 72)], 50, 20) == (pytest.approx(-30), "stop")  # abre por debajo
    assert paralelo.salida(100, sube[:1], 50, 20) == (pytest.approx(5), "plazo")


class BinanceFalso:
    avisos: list = []

    def __init__(self):
        self.pedidos = 0

    def velas(self, mercado, simbolo, intervalo, desde, hasta):
        self.pedidos += 1
        alto = 151 if simbolo == "AUSDT" else 101
        bajo = 79 if simbolo == "EUSDT" else 99
        return [vela(desde, 100, 100, 100, 100), vela(desde + paralelo.PASO, 100, alto, bajo, 100),
                vela(hasta, 100, 100, 100, 100)], hasta


def test_medir_espera_al_cierre_y_no_repite(tmp_path):
    predicciones, listas = tmp_path / "predicciones", tmp_path / "listas"
    predicciones.mkdir()
    (predicciones / "2026-12-20.json").write_text(json.dumps(_prediccion()))
    paralelo.puntuar_pendientes(predicciones, listas, _modelos(), SELLO, AHORA)
    binance = BinanceFalso()
    hora = paralelo.aciertos.hora_ms("2026-12-22T00:31:00Z")
    assert paralelo.medir(listas, predicciones, [], binance, hora + 9 * paralelo.DIA_MS) == []
    luego = hora + 11 * paralelo.DIA_MS
    filas = paralelo.medir(listas, predicciones, [], binance, luego)
    assert len(filas) == 9 and binance.pedidos == 5  # cada moneda se pide una vez aunque esté en varias listas
    a = next(f for f in filas if f["moneda"] == "A")
    assert (a["estado"], a["ganancia_50_20"], a["salida_30_15"]) == ("llego", "50.00", "objetivo")
    e = next(f for f in filas if f["moneda"] == "E")
    assert (e["estado"], e["variante"], e["salida_50_20"]) == ("no_llego", "actual", "stop")
    assert paralelo.medir(listas, predicciones, filas, binance, luego) == filas and binance.pedidos == 5

    c = paralelo.comparar(filas)
    assert c["dias"] == 1 and c["variantes"]["actual"]["llegaron"] == 0
    assert c["variantes"]["logistica_2021"]["diferencias"][0] == pytest.approx(1 / 3)
    texto = paralelo.informe(c)
    assert "1 de 60" in texto and "no se da intervalo" in texto and "+33,3" in texto


def test_informe_con_intervalos_y_vacio():
    assert "Todavía no hay" in paralelo.informe(paralelo.comparar([]))
    filas = []
    for d in range(60):
        for v in paralelo.NOMBRES:
            gana = v == "logistica_2021"
            filas.append({"fecha": f"2027-{d // 28 + 1:02d}-{d % 28 + 1:02d}", "variante": v, "moneda": "A", "puesto": "1",
                          "estado": "llego" if gana else "no_llego", "pct_minimo": "-25",
                          "ganancia_50_20": "50" if gana else "-20", "ganancia_30_15": "30" if gana else "-15"})
    c = paralelo.comparar(filas)
    assert c["variantes"]["logistica_2021"]["intervalos"][2] == pytest.approx([70, 70])
    assert c["variantes"]["actual"]["medias"] == pytest.approx([0, 1, -20.2, -15.2])
    assert "acierto y en ganancia: Logística con 2021-2022." in paralelo.informe(c)


def test_guardar_y_cargar_modelos(tmp_path):
    rng = np.random.default_rng(0)
    x = rng.normal(size=(800, len(red.ENTRADAS)))
    y = (x[:, 0] > 0.8).astype(float)
    datos = red.Datos(np.repeat(np.arange("2026-01-01", "2026-03-22", dtype="datetime64[D]"), 10),
                      np.array([f"M{i % 10}" for i in range(800)]), x, y)
    modelos = paralelo.entrenar_modelos(datos)
    ruta = tmp_path / "modelos.json"
    paralelo.guardar_modelos(ruta, modelos, "2026-03-21", 800, AHORA)
    cargados, sello = paralelo.cargar_modelos(ruta)
    assert sello["datos_hasta"] == "2026-03-21" and [r.name for r in tmp_path.iterdir()] == ["modelos.json"]
    for nombre in modelos:
        assert np.allclose(cargados[nombre].puntuar(x), modelos[nombre].puntuar(x), atol=1e-6)
