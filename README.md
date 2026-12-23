# Red-Neuronal-Momentos

Red neuronal que, cada día después del cierre de la vela diaria (19:00 hora Lima), revisa las monedas que
salieron en las listas de seguimiento de [Momento-A](https://github.com/LuisP11127/Momento-A) y
[Momento-B](https://github.com/LuisP11127/Momento-B) y dice cuáles pueden llegar a **+50 % en los 10 días
siguientes**. [Scanner-pump](https://github.com/LuisP11127/Scanner-pump) se usa para comparar.

**Web:** https://luisp11127.github.io/Red-Neuronal-Momentos/ (cuando GitHub Pages esté activado, ver
[Workflows de GitHub](#workflows-de-github)).

## Días y velas

Todas las velas son las diarias de Binance, que abren a las **00:00 UTC** (19:00 en Lima). Las tres listas
nombran cada día con la fecha en que abre la vela en hora de Lima, que es la del día anterior:

| Día de la lista | Vela de Binance (UTC) | En Lima |
|---|---|---|
| 2026-10-15 | abre el 16 oct a las 00:00 UTC y cierra el 17 a las 00:00 UTC | del 15 oct a las 19:00 al 16 a las 19:00 |

## Datos

### `datos/listas/`

Copia de las listas de seguimiento, un archivo por día, tal como los guarda cada repositorio:

| Carpeta | Viene de | Qué trae cada moneda |
|---|---|---|
| `momento-a/` | `Momento-A/docs/seguimiento/` | precio y hora del escaneo; la estrella (si tiene) y, desde el 19 oct, el índice de giro (`giro`) y una foto del libro de órdenes (`libro`) |
| `momento-b/` | `Momento-B/docs/seguimiento/` | lo mismo, y las estrellas aparte en `estrellas.json` |
| `scanner-pump/` | `Scanner-pump/datos/seguimiento/` | la vela de la explosión (+10 % o más) y la del día de análisis |

Los días nuevos o cambiados se copian y los que se borran en el repositorio de origen (botón **Borrar** de
su web) se borran aquí. Un archivo que no se puede leer no se copia y se conserva la copia anterior. La
red no usa las estrellas: se copian para mostrar al lado de su lista si coinciden.

### `datos/etiquetas.csv`

Una fila por moneda y día de Momento-A y Momento-B. Si la misma moneda salió en spot y en futuros, o en las
dos listas, cuenta una vez (como **No repetidas**). Se toma futuros si salió en futuros, porque es el
mercado con historial del libro de órdenes.

**Regla:** el máximo de los 10 días siguientes llega a +50 % sobre el precio de referencia.

El precio de referencia es el de las **19:30 en Lima (00:30 UTC)** después del cierre de la vela del día de
la lista, la hora a la que la red da su lista; no el precio del escaneo. Para el día «2026-10-15», la vela
cierra el 16 a las 19:00 y la referencia es el precio del 16 a las 19:30; los 10 días van hasta el 26 a las
19:30. Se mide con velas de 30 minutos: la referencia es la apertura de la vela que empieza a las 19:30.

Si la subida se contara desde el escaneo, la red aprendería a señalar monedas que ya subieron antes de las
19:30, y esa subida ya no se puede aprovechar.

| Columna | Qué es |
|---|---|
| `fecha` | día de la lista |
| `moneda`, `mercado`, `simbolo` | la moneda (sin el multiplicador: 1000PEPE → PEPE) y el par que se usa |
| `listas` | en qué listas salió ese día |
| `vela_utc` | día UTC en que abre la vela de la lista |
| `referencia` | precio a las 19:30 (hora Lima) |
| `maximo`, `pct_maximo` | el máximo de los 10 días siguientes y cuánto es frente a la referencia |
| `minimo`, `pct_minimo` | lo mismo con el mínimo |
| `dias_hasta_50` | en qué día (1 a 10) llegó a +50 % |
| `dias_vistos` | cuántos de los 10 días ya pasaron |
| `estado` | `llego`, `no_llego`, `pendiente` (aún no pasaron los 10 días o aún no son las 19:30 de ese día) o `sin_datos` |
| `explosion_mismo_dia` | `1` si ese mismo día salió en Scanner-pump |
| `explosiones_despues` | días de los 10 siguientes en que salió en Scanner-pump |

Las filas que ya tienen resultado final no se vuelven a calcular.

### `datos/senales.csv`

Las señales de cada fila de `etiquetas.csv` **a las 19:30 (hora Lima)**, solo con lo que se sabía a esa
hora (la lista completa está en `red_momentos/senales.py`):

- **velas diarias** hasta la del día: distancia a las medias MA(7), MA(25) y MA(99), velas seguidas sobre
  la MA(7), variación y rango de la vela, mechas, variaciones de 3, 7 y 30 días, volatilidad, volumen frente
  a su media, número de operaciones, compras agresivas (*taker buy*), distancia al máximo y al mínimo,
  explosiones anteriores (velas de +10 % y de +50 % de mínimo a máximo) y edad del par;
- **listas**: en cuáles salió ese día y en cuántos de los 7 días anteriores;
- **futuros** (archivos de data.binance.vision): la última foto del **libro de órdenes** antes de las 00:30
  UTC (qué parte de lo que hay a ±0,2, 1, 2 y 5 % son compras, cuánto hay a ±2 % frente al volumen del día
  y cuánto está cerca del precio), y el **interés abierto** y las **relaciones long/short** (`metrics`).
  En spot quedan vacías.

`completa` vale 1 cuando ya estaba todo publicado; data.binance.vision publica cada día hacia las 08:00
UTC del día siguiente, así que las filas de los dos últimos días se completan después. A Binance le
faltan algunos días de libro (por ejemplo, el 8 de octubre de 2026): esas filas quedan sin libro.

### `datos/reconstruccion/filas.csv.gz`

Las listas de Momento-A y Momento-B **reconstruidas desde 2023** con las reglas por defecto de cada
escáner, sobre la vela diaria cerrada, con su etiqueta y sus señales. Va aparte de las listas reales: sirve
para que la red tenga más ejemplos, y sus aciertos se miden solo con las listas reales. Los filtros que se
eligen a mano en las webs no entran.

- **Momento-A:** MA(7) < MA(25) < MA(99), cierre a no más de 2 % por debajo de la MA(7) y vela verde.
- **Momento-B:** MA(7) > MA(25) y MA(7) < MA(99).

Se revisan todos los pares en USDT de spot y de futuros perpetuos que cotizaron desde 2023, **también los
que Binance ya retiró** (si no, solo quedarían las monedas que sobrevivieron), sin monedas estables, tokens
apalancados, acciones tokenizadas ni futuros que no son criptomonedas.

La etiqueta se calcula con velas diarias: la referencia es la apertura de las 00:00 UTC (19:00 en Lima) y el
máximo, el de las 10 velas diarias siguientes. En las listas reales coincide con la etiqueta exacta de las
19:30 en 834 de 835 casos.

Comparada con las listas reales del 30 de septiembre al 20 de octubre de 2026, la reconstrucción de
Momento-B tiene casi las mismas monedas (98 %). La de Momento-A coincide en el 38 %, porque la web mira la
vela en curso (muchas eran verdes al escanear y cerraron rojas) y porque a veces se usó «No exigir MA25 <
MA99».

## La red

`python -m red_momentos.red` entrena el modelo y escribe `modelo/red.json` (el modelo) y `modelo/INFORME.md` (los
resultados). Se guarda como cuantiles, pesos y árboles en JSON y predice con numpy, así no depende de la versión de
scikit-learn. Los cambios del 9 de noviembre de 2026 y por qué se hicieron están en
[Mejoras de la red](analisis/mejoras-de-la-red.md).

- **Qué muestra:** las **3 mejores de cada día** por puntuación. Antes mostraba las que pasaban un umbral, pero el
  umbral se elegía con un modelo y se aplicaba a otro, que puntuaba más bajo: del 21 de octubre al 4 de noviembre
  de 2026 no mostró ninguna moneda.
- **Modelos candidatos:** una red neuronal (64 y 32 neuronas, media de 3 semillas), una regresión logística y
  árboles de gradiente, con las mismas señales.
- **Elección en cortes:** cada candidato se entrena con todo lo anterior a cada uno de 6 cortes de 90 días (con 11
  días de separación: la etiqueta dura 10) y se mide en esos 90 días. Se queda el que más acierta con las 3 mejores
  de cada día, que es lo que se ve; el AUC solo desempata.
- **Prueba:** los últimos 90 días, o desde el inicio de las listas reales mientras lleven menos, con el modelo
  entrenado solo con lo anterior. Cada cifra del informe lleva su margen (intervalo del 90 %, remuestreando días).
- **Solo días cerrados:** solo cuentan los días cuyos 10 días ya terminaron. En un día con candidatas pendientes,
  las únicas con resultado son las que ya llegaron, y contarlas hacía creer que llegaban más.
- **Pesos por racha:** una moneda que sale muchos días seguidos es casi siempre la misma subida contada varias
  veces; cada fila pesa `1/√n`, con `n` los días de su racha.
- **Riesgo:** un segundo modelo, del mismo tipo, puntúa la probabilidad de caer −20 % en los 10 días sin llegar a
  +50 %. Se muestra al lado de cada moneda, pero no cambia el orden: de las 3 mejores de cada día, unas 4 de cada 10
  caían −20 % sin llegar, y ordenar por puntuación × (1 − riesgo) bajaba las caídas solo a costa de acertar menos.
- **Modelo final:** elegido el tipo, el que se usa cada día se entrena con todo lo que ya tiene resultado (también
  la prueba, con tus listas reales), así aprende de los últimos resultados. Las cifras del informe son las de los
  modelos que no habían visto esos días.
- No usa la banda de ±0,2 % del libro: Binance la publica solo desde enero de 2026 y el modelo aprendería la fecha
  y no la señal.
- El informe dice también en qué señales se apoya más el modelo.

## La predicción de cada día

`python -m red_momentos.prediccion` (paso del workflow **Diario**, programado a las 19:30 hora Lima) puntúa las monedas
de Momento-A y Momento-B del día cuya vela acaba de cerrar y guarda `predicciones/AAAA-MM-DD.json`: todas
las candidatas en el orden de la red, con su puntuación (+50 %), su riesgo (caer −20 % sin llegar), el precio a
esa hora, cuáles muestra (`mostrar`: las 3 primeras del día, `por_dia`) y sus señales.

Las listas anteriores al 9 de noviembre de 2026 se calcularon con el modelo antiguo, que mostraba las que
pasaban un umbral y no mostró ninguna. `python -m red_momentos.repuntuar` las puntuó otra vez con las señales que
guardó cada una y el tipo de modelo actual, entrenado solo con datos de antes de la primera de ellas (hasta el 10
de octubre), para que no haya visto esos días. El precio y la hora de la lista no cambian, y `repuntuada` guarda
con qué se puntuó y lo que había mostrado el modelo antiguo; la web lo dice en cada uno de esos días.

Las señales son las mismas que en `datos/senales.csv`, pero el libro y las métricas de futuros se toman de
la API en ese momento, porque los archivos de data.binance.vision salen al día siguiente. La foto del libro
de la API trae hasta 1000 niveles por lado: en las monedas muy líquidas no llega a ±5 % y esas bandas quedan
vacías. Como cada predicción guarda sus señales, se pueden comparar con las de `datos/senales.csv` de la
misma moneda cuando se publiquen. Si el día ya tiene predicción no se repite, así conserva el precio de la
primera.

**La hora real.** Con su horario, GitHub lanzaba el workflow con retraso (se vieron más de cuatro horas: la
lista del 22 de octubre se calculó a las 23:54 hora Lima). Ahora lo lanza a las 19:30 el reloj de Cloudflare
(ver [Workflows de GitHub](#workflows-de-github)), pero si un día falla, la lista sale igual con el horario de
GitHub, y cada lista guarda la hora en que se calculó.
`python -m red_momentos.aciertos` (el paso siguiente del **Diario**) mide cada lista **desde esa hora y el
precio de ese momento**, no desde las 19:30, para no contar como acierto una subida que pasó antes de que la
red diera su lista: el máximo de los 10 días siguientes llega a +50 % sobre ese precio, con velas de 15
minutos desde la primera que abre después de esa hora. Lo hace con todas las candidatas de cada lista, para
comparar con la misma regla, y lo guarda en `predicciones/resultados.csv` (una fila por candidata, con
`mostrada`, `hora`, `precio`, el máximo y el mínimo, `pct_1d`, `dias_hasta_50`, `dias_vistos` y `estado`).
`pct_1d` es la variación desde ese precio hasta el cierre de la vela diaria en curso (00:00 UTC, 19:00 hora
Lima): con la lista a las 19:30, unas 23,5 horas después. Queda vacío hasta que esa vela cierra. Las
etiquetas con las que se entrena la red siguen siendo las de `datos/etiquetas.csv` (19:30), porque ahí las
señales también son de las 19:30.

## Prueba en paralelo

`red_momentos/paralelo.py` guarda cada día las 3 monedas que habrían mostrado otras variantes de la red, **sin cambiar
la lista del día, el modelo ni la web**: solo escribe en `paralelo/`. Son dos, entrenadas también con las listas
reconstruidas de 2021 y 2022 (`paralelo/filas-2021-2022.csv.gz`, 61.154 filas con resultado, sin libro ni métricas de
futuros):

- la misma regresión logística;
- la media del puesto en su día de esa logística y de los árboles de gradiente.

Puntúan las candidatas de cada predicción con las señales, la hora y el precio que ya guardó, y solo con modelos
entrenados con días que habían terminado cuando salió la lista. A los 10 días se mide el acierto y la ganancia por
operación (+50 % con stop −20 % y +30 % con stop −15 %, velas de 15 minutos, 0,2 % de coste). `paralelo/INFORME.md`
compara las tres; hasta los 60 días cerrados no hay suficientes para decidir.

En la simulación de los 6 cortes de 90 días, añadir 2021-2022 a la logística subió el acierto de 20,9 % a 22,6 % (IC 95 %
de la diferencia: −0,1 a +3,6 puntos) y la ganancia de +1,3 % a +2,7 % por operación (+0,4 a +2,6 puntos); las listas
reales no lo confirmaron, y por eso se prueba antes de cambiar nada.

## La web

`python -m red_momentos.web sitio` genera la página (la publica el workflow **Web**). Tiene dos pestañas (recuerda la última elegida; `…/#historial` abre el historial):

- **Hoy**
  - **Lista del día:** las 3 mejores del día, cada una con su puntuación, su riesgo de caer −20 % sin llegar, el
    precio de la lista, el precio actual, el mínimo y el máximo desde la lista, la columna 1D, si ya llegó a
    +50 % y su gráfico. Debajo, «Ver todas las candidatas del día», en el orden de la red.
  - **Cómo decide:** qué modelo usa, cómo se eligió y cómo acertó en los cortes del pasado y con tus listas
    reales.
  - **Entrenar la red ahora:** lanza el workflow **Entrenar** sin esperar al lunes y muestra cómo va (y cuándo se
    entrenó la red actual). Para lanzarlo desde la página hace falta una clave de GitHub *fine-grained* con acceso
    solo a este repositorio y el permiso **Actions: Read and write**; se guarda solo en ese navegador y solo se envía
    a `api.github.com`. Sin clave, el mismo botón explica cómo lanzarlo en **Actions → Entrenar → Run workflow**.
    Al terminar, el workflow **Web** vuelve a publicar la página con la red nueva.
- **Historial**
  - Arriba, cuántos días hay, en cuántos mostró monedas la red, cuántas de las que mostró llegaron a +50 % y
    cuántas llegaron entre todas las candidatas de esos días, para comparar.
  - Dos vistas, con un selector «Por día» / «Llegaron a +50 %» (se recuerda la última elegida):
    - **Por día:** un apartado por día (el más reciente abierto; cada uno se dibuja al abrirlo) con **lo que
      mostró la red** y su resultado a 10 días (o, si no mostró ninguna, cuál fue la mejor puntuada) y **todas
      las candidatas** ordenadas por puntuación, con cuáles mostró, el mínimo y el máximo desde la lista y el
      resultado de cada una (de `predicciones/resultados.csv`, que se actualiza cada día). Verde si llegó a
      +50 %. Las dos tablas tienen también la **variación**: el precio actual frente al precio de la lista, que
      la página pide a Binance al abrirse (en «Lo que mostró la red», con el precio actual al lado), y la
      columna **1D**: la variación hasta el cierre de esa vela diaria (19:00 hora Lima). Mientras la vela siga
      abierta dice «en curso»; si la lista se calculó tarde y el tramo fue más corto que las 23,5 horas de
      siempre, lleva un asterisco (al pasar el ratón dice cuántas horas fueron).
    - **Llegaron a +50 %**, con su número al lado: las candidatas de todos los días que llegaron a +50 % en los
      10 días siguientes a su lista (de `predicciones/resultados.csv`), de la lista más reciente a la más
      antigua, con su puntuación, si la red la mostró, la variación, el mínimo, el máximo, la columna 1D y en
      cuántos días llegó. Una moneda que salió en varias listas aparece una vez por lista.

En las dos pestañas:

- **Tus estrellas** (★) al lado de cada moneda; la red no las usa.
- **Gráficos de velas de 1h, 2h, 4h, 8h, 12h o 1D** (1D por defecto; la temporalidad elegida vale para todos
  los gráficos y se recuerda). Se ven en hora Lima: la vela 1D de Binance abre a las 00:00 UTC (19:00 en
  Lima), así que la del día de la lista lleva su fecha. Llevan MA(7), MA(25) y MA(99) con los colores de
  Binance, una flecha «Lista» (en 1D, en la vela del día de la lista; en las demás, en la vela de la hora en
  que se calculó) y líneas en el precio de la lista y en su +50 %. Las monedas que muestra la red tienen su
  gráfico en la tarjeta, con las 1000 velas más recientes; cualquier moneda de las tablas se abre a pantalla
  completa (rueda o pellizco para acercar, `←` / `→` para pasar de moneda, `0` para ver todo el historial,
  `Esc` para cerrar), con el volumen (y sus medias MA(5) y MA(25), como en Binance) y los valores de cada vela
  al pasar el ratón. Las flechas pasan a la moneda siguiente del mismo día y de la misma tabla. A pantalla completa el gráfico abre con las 1000 velas
  más recientes y, mientras está abierto, sigue cargando hacia atrás (1000 por petición, sin mover lo que se
  ve) hasta la primera vela que tiene Binance o hasta 100 000 velas; el pie dice cuántas hay. Con 1h, un par
  de 2017 tiene unas 80 000.

Los precios, el mínimo y el máximo de los últimos 10 días y las velas los pide la página a Binance desde tu navegador
(`api.binance.com` y `fapi.binance.com`).

## Workflows de GitHub

| Workflow | Cuándo | Qué hace |
|---|---|---|
| **Diario** (`diario.yml`) | Cada día a las 00:30 UTC (19:30 hora Lima), lanzado por un Worker de Cloudflare (ver abajo); el horario de GitHub queda de respaldo. También a mano en **Actions → Diario → Run workflow**. | Copia las tres listas, da la lista de la red, mide las listas anteriores, calcula las etiquetas y las señales y guarda los cambios en `datos/` y `predicciones/`. El resumen de la ejecución trae la tabla de cuántas llegaron a +50 %. |
| **Entrenar** (`entrenar.yml`) | Cada lunes a las 01:07 UTC, a mano y con el botón **Entrenar la red ahora** de la web. | Entrena la red y guarda `modelo/`. El informe sale en el resumen de la ejecución. |
| **Reconstrucción** (`reconstruccion.yml`) | Solo a mano. | Rehace `datos/reconstruccion/filas.csv.gz`. La primera vez tarda unas 2-3 horas; lo descargado queda en la caché de Actions. |
| **Paralelo** (`paralelo.yml`) | Tras cada Diario y Entrenar, y a mano. | Guarda y mide las listas de la [prueba en paralelo](#prueba-en-paralelo) en `paralelo/`; tras Entrenar, vuelve a entrenar sus variantes. |
| **Web** (`web.yml`) | Tras cada Diario, Entrenar y Reconstrucción, cada cambio en `main` y a mano. | Publica la web en GitHub Pages. |
| **Tests** (`tests.yml`) | En cada pull request y cambio en `main`. | Pasa las pruebas. |

GitHub solo ejecuta los workflows programados desde la rama principal, así que **Diario** y **Entrenar**
empiezan a correr solo cuando este código está en `main`. Para que **Web** publique la página, GitHub Pages
tiene que estar activado con **Settings → Pages → Build and deployment → Source: GitHub Actions**.

### El reloj de Cloudflare

GitHub ejecuta los workflows programados con horas de retraso: el Diario de las 19:30 salía entre las 23:30
y la 01:00 hora Lima. Los que se lanzan a mano arrancan en segundos, así que un Worker de Cloudflare
(`reloj-red-neuronal-momentos`, código en [`cloudflare/reloj.js`](cloudflare/reloj.js)) lanza el Diario cada
día a las **00:30 UTC** con la API de GitHub. En la prueba, GitHub lo arrancó 15 segundos después. El horario
de `diario.yml` sigue de respaldo: si un día el Worker falla, la lista sale igual, más tarde. Usa una clave de
GitHub guardada como secreto del Worker; cuando caduque hay que poner otra (ver
[`cloudflare/README.md`](cloudflare/README.md)).

### Binance

Solo datos públicos, sin claves. Desde los servidores de GitHub (EE. UU.) `api.binance.com` y
`fapi.binance.com` dan error 451, así que se usan `data-api.binance.vision` (spot) y `www.binance.com`
(futuros), igual que en el escaneo diario de Scanner-pump. Si tampoco responden, las velas se leen de los
archivos de `data.binance.vision`, que se publican al día siguiente hacia las 08:00 UTC.

## Análisis

- [MA(5) y MA(25) del volumen](analisis/volumen-ma5-ma25.md): si poco volumen varios días seguidos (MA(5) por
  debajo de la MA(25)) anuncia una subida (no: con ese patrón suben menos monedas que de media), qué sí dicen
  esas medias y por qué no se añadieron a la red.
- [Qué tenían en común antes de subir +50 %](analisis/que-tenian-en-comun.md): velas, patrones, tendencia, volumen,
  acumulación, edad y mercado de las monedas antes de subir, frente a los días en que no subieron.
- [Mejoras de la red](analisis/mejoras-de-la-red.md): las 3 mejores del día en lugar del umbral, la comparación de
  modelos en cortes, los pesos por racha, las señales relativas al día y el riesgo de caída.
- [Explosiones de +50 % en Scanner-pump](analisis/explosiones-scanner-pump.md): las monedas del seguimiento de
  Scanner-pump que subieron +50 % de mínimo a máximo en un día, cómo estaban el día del análisis, a qué hora
  explotaron (velas de 15 minutos) y si estaban en las listas y en la red. Incluye el resultado de las listas
  pasadas puntuadas otra vez.
- [Arquitecturas de redes neuronales](analisis/arquitecturas.md): perceptrones de varios tamaños, red residual,
  transformador de señales y redes recurrentes y convolucionales sobre las 30 velas diarias, medidos en los mismos
  cortes que la red. Ninguna supera con claridad a la regresión logística actual.

## Línea de comandos

Requiere Python 3.10 o superior.

```bash
pip install -r requirements.txt
# Copiar las listas desde clones locales de los tres repositorios
python -m red_momentos.listas --momento-a ../Momento-A --momento-b ../Momento-B --scanner-pump ../Scanner-pump
# Calcular las etiquetas y las señales
python -m red_momentos.etiquetas
python -m red_momentos.senales
# Reconstruir las listas desde 2023 (unas 2-3 horas; guarda lo descargado en cache/)
python -m red_momentos.reconstruccion
# Entrenar la red
python -m red_momentos.red
# Lista de la red para el día cuya vela acaba de cerrar, y el resultado de las listas desde su hora
python -m red_momentos.prediccion
python -m red_momentos.aciertos
# Puntuar otra vez las listas calculadas con un modelo antiguo (con umbral)
python -m red_momentos.repuntuar
# Prueba en paralelo: entrenar las variantes, guardar sus listas y medirlas
python -m red_momentos.paralelo entrenar
python -m red_momentos.paralelo puntuar
python -m red_momentos.paralelo medir
# Web (sitio/index.html y sitio/datos.json)
python -m red_momentos.web sitio
```

## Tests

```bash
pip install pytest
python -m pytest
```

> Esto es una herramienta de filtrado, no una recomendación de inversión.
