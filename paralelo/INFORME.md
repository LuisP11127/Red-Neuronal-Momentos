# Prueba en paralelo

Variantes que puntúan cada día las mismas candidatas que la red, sin cambiar la lista que se muestra. Lo genera `python -m red_momentos.paralelo medir`.

Días cerrados: **1 de 60** antes de decidir (listas del 2026-12-20 al 2026-12-20).

| Variante | Llegaron a +50 % | Diferencia (IC 95 %) | Cayeron −20 % sin llegar | Ganancia +50/−20 | Diferencia (IC 95 %) | Ganancia +30/−15 |
|---|---:|---:|---:|---:|---:|---:|
| Actual (la que se muestra) | 1 de 3: 33,3 % | – | 0,0 % | +17,2 % | – | +10,5 % |
| Logística con 2021-2022 | 1 de 3: 33,3 % | +0,0 | 0,0 % | +17,2 % | +0,0 | +10,5 % |
| Logística y árboles con 2021-2022 | 2 de 3: 66,7 % | +33,3 | 0,0 % | +33,7 % | +16,5 | +20,4 % |

Ganancia media por operación con 0,2 % de coste, desde el precio y la hora de la lista, con velas de 15 minutos; sin funding ni deslizamiento. Las diferencias son en puntos frente a la actual.

Con menos de 20 días cerrados no se da intervalo: las diferencias son casi todo azar.
