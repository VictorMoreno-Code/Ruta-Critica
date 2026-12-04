# Ruta Crítica · CPM

Interfaz web para resolver problemas del **Método de la Ruta Crítica (CPM)** igual que en clase:

- Capturas la tabla: **Actividad · Descripción · Predecesora(s) · Tiempo** (o pegas desde Excel / importas CSV).
- **Python 3** arma la red de nodos (actividades en flechas, con ficticias si hacen falta), calcula
  - 1ra fase hacia adelante: **TIP** (cuadrado verde) → `TIPj = máx{TIPi + Dij}`
  - 2da fase hacia atrás: **TTT** (triángulo rojo) → `TTTi = mín{TTTj − Dij}`
  - IP, TP, IT, TT, holgura total y libre de cada actividad
  - **todas las rutas posibles** con su suma y cuál(es) son críticas
- Dibuja el **diagrama de nodos en SVG** con la ruta crítica en **neón** (y sus "rayitas"), círculos de 4 cuadrantes por actividad, zoom, arrastre, tooltips y descarga en SVG/PNG.

## Estructura

```
api/cpm.py           ← todo el cálculo + dibujo del diagrama (Python, solo librería estándar)
index.html           ← la interfaz
static/styles.css
static/app.js
scripts/dev_server.py← servidor local para probar sin Vercel
tests/test_cpm.py    ← pruebas con los ejercicios de clase (14 y 26 semanas)
```

## Correrlo en tu compu

```bash
python3 scripts/dev_server.py
# abre http://localhost:8000
```

Pruebas:

```bash
python3 -m unittest discover tests
```

## Desplegar en Vercel

1. Sube este folder a un repo de GitHub.
2. En vercel.com → **Add New… → Project** → importa el repo.
3. Framework Preset: **Other**. No hace falta build command ni variables de entorno.
4. **Deploy**. Vercel sirve `index.html` y convierte `api/cpm.py` en la función `/api/cpm`.

Cada `git push` a `main` vuelve a desplegar solo.

## API

`POST /api/cpm`

```json
{ "unit": "semanas",
  "activities": [ {"id": "A", "desc": "Inv. de mercado", "preds": "", "dur": 1},
                  {"id": "B", "desc": "Diseño", "preds": "A", "dur": 3} ] }
```

Regresa duración, rutas, pasos, tiempos por actividad y el `svg` del diagrama.
