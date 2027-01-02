# Prueba en paralelo

Variantes que puntúan cada día las mismas candidatas que la red, sin cambiar la lista que se muestra. Lo genera `python -m red_momentos.paralelo medir`.

Días cerrados: **2 de 60** antes de decidir (listas del 2026-12-20 al 2026-12-21).

| Variante | Llegaron a +50 % | Diferencia (IC 95 %) | Cayeron −20 % sin llegar | Ganancia +50/−20 | Diferencia (IC 95 %) | Ganancia +30/−15 |
|---|---:|---:|---:|---:|---:|---:|
| Actual (la que se muestra) | 2 de 6: 33,3 % | – | 0,0 % | +16,7 % | – | +10,0 % |
| Logística con 2021-2022 | 2 de 6: 33,3 % | +0,0 | 0,0 % | +16,7 % | +0,0 | +10,0 % |
| Logística y árboles con 2021-2022 | 3 de 6: 50,0 % | +16,7 | 0,0 % | +25,1 % | +8,4 | +15,1 % |

Ganancia media por operación con 0,2 % de coste, desde el precio y la hora de la lista, con velas de 15 minutos; sin funding ni deslizamiento. Las diferencias son en puntos frente a la actual.

Con menos de 20 días cerrados no se da intervalo: las diferencias son casi todo azar.
