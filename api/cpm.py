"""
Método de la Ruta Crítica (CPM) — backend en Python 3 (solo librería estándar).

Se despliega en Vercel como función serverless en /api/cpm.
Recibe la tabla de actividades (actividad, descripción, predecesoras, tiempo)
y regresa:
  * la red de nodos (eventos) con flechas = actividades (y ficticias si hacen falta),
  * TIP (tiempo de inicio más próximo, cuadrado verde) y TTT (tiempo de terminación
    más tardío, triángulo rojo) de cada nodo, con el procedimiento paso a paso,
  * tiempos por actividad (IP, TP, IT, TT) y holguras,
  * todas las rutas posibles con su duración y cuál(es) son críticas,
  * el diagrama de nodos ya dibujado en SVG (la ruta crítica en neón).

Secciones:
  1. Utilidades y validación de la tabla
  2. Construcción de la red (actividades en flechas)
  3. Acomodo de los nodos (layout por capas)
  4. Cálculos CPM (hacia adelante / hacia atrás) y rutas
  5. Dibujo SVG
  6. Función principal solve() y handler HTTP para Vercel
"""
from __future__ import annotations

import heapq
import json
import math
import re
from html import escape
from http.server import BaseHTTPRequestHandler

EPS = 1e-9
MAX_ACTIVIDADES = 150
MAX_RUTAS = 2000
MAX_BODY = 300_000


class CPMError(Exception):
    """Errores de captura que se le muestran al usuario."""

    def __init__(self, errores):
        super().__init__("; ".join(errores))
        self.errores = errores


# ─────────────────────────────────────────────────────────────────────────────
# 1. Utilidades y validación
# ─────────────────────────────────────────────────────────────────────────────

def fmt(x: float) -> str:
    """5.0 -> '5', 2.5 -> '2.5', 1/3 -> '0.33'."""
    if abs(x - round(x)) < 1e-9:
        return str(int(round(x)))
    return f"{x:.2f}".rstrip("0").rstrip(".")


SIN_PRED = {"", "-", "—", "–", "/", "\\", "ninguna", "ninguno", "n/a", "na", "no", "x", "0", "inicio"}
ID_VALIDO = re.compile(r"^[A-Z0-9ÑÁÉÍÓÚ_']+$")


def _parse_preds(valor) -> list[str]:
    if valor is None:
        return []
    if isinstance(valor, list):
        tokens = [str(t) for t in valor]
    else:
        texto = str(valor).strip()
        if texto.lower() in SIN_PRED:
            return []
        tokens = re.split(r"[,;\s]+", texto)
    salida = []
    for t in tokens:
        t = t.strip().upper()
        if t.lower() in SIN_PRED:
            continue
        if t not in salida:
            salida.append(t)
    return salida


def _parse_duracion(valor):
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        return float(valor)
    texto = str(valor if valor is not None else "").strip().replace(",", ".")
    if texto == "":
        return None
    try:
        return float(texto)
    except ValueError:
        return None


def leer_tabla(payload: dict):
    """Valida la tabla y regresa (ids en orden, dict de actividades)."""
    filas = payload.get("activities")
    if not isinstance(filas, list) or not filas:
        raise CPMError(["Agrega al menos una actividad a la tabla."])

    errores: list[str] = []
    ids: list[str] = []
    acts: dict[str, dict] = {}

    for n, fila in enumerate(filas, start=1):
        if not isinstance(fila, dict):
            errores.append(f"Renglón {n}: formato inválido.")
            continue
        aid = str(fila.get("id", "") or "").strip().upper()
        desc = str(fila.get("desc", "") or "").strip()
        preds_raw = fila.get("preds", "")
        dur_raw = fila.get("dur", "")
        # renglones totalmente vacíos se ignoran
        if not aid and not desc and not str(preds_raw or "").strip() and str(dur_raw or "").strip() == "":
            continue
        if not aid:
            errores.append(f"Renglón {n}: falta el nombre de la actividad.")
            continue
        if not ID_VALIDO.match(aid):
            errores.append(f"Renglón {n}: '{aid}' no es un nombre válido (usa letras o números, sin espacios).")
            continue
        if aid in acts:
            errores.append(f"La actividad {aid} está repetida.")
            continue
        dur = _parse_duracion(dur_raw)
        if dur is None or not math.isfinite(dur):
            errores.append(f"Actividad {aid}: el tiempo debe ser un número.")
            dur = 0.0
        elif dur < 0:
            errores.append(f"Actividad {aid}: el tiempo no puede ser negativo.")
        ids.append(aid)
        acts[aid] = {"id": aid, "desc": desc[:200], "preds": _parse_preds(preds_raw), "dur": dur}

    if not ids and not errores:
        errores.append("Agrega al menos una actividad a la tabla.")
    if len(ids) > MAX_ACTIVIDADES:
        errores.append(f"Máximo {MAX_ACTIVIDADES} actividades.")

    for aid in ids:
        for p in acts[aid]["preds"]:
            if p == aid:
                errores.append(f"La actividad {aid} no puede ser predecesora de sí misma.")
            elif p not in acts:
                errores.append(f"La actividad {aid} tiene como predecesora a '{p}', que no existe en la tabla.")
    if errores:
        raise CPMError(errores)
    return ids, acts


def orden_topologico_actividades(ids, preds):
    """Kahn sobre actividades; detecta ciclos."""
    indeg = {a: len(preds[a]) for a in ids}
    succ = {a: [] for a in ids}
    for a in ids:
        for p in preds[a]:
            succ[p].append(a)
    cola = [a for a in ids if indeg[a] == 0]
    orden = []
    while cola:
        a = cola.pop(0)
        orden.append(a)
        for s in succ[a]:
            indeg[s] -= 1
            if indeg[s] == 0:
                cola.append(s)
    if len(orden) != len(ids):
        ciclo = [a for a in ids if a not in orden]
        raise CPMError([f"Hay un ciclo en las precedencias entre: {', '.join(ciclo)}. Revisa las predecesoras."])
    return orden


def reducir_predecesoras(ids, acts):
    """Quita predecesoras redundantes (ya implícitas por otra cadena)."""
    preds = {a: list(acts[a]["preds"]) for a in ids}
    orden = orden_topologico_actividades(ids, preds)
    ancestros: dict[str, set] = {}
    for a in orden:
        anc = set()
        for p in preds[a]:
            anc |= ancestros[p] | {p}
        ancestros[a] = anc
    reducidas = {}
    avisos = []
    for a in ids:
        keep = []
        for p in preds[a]:
            via = [q for q in preds[a] if q != p and p in ancestros[q]]
            if via:
                avisos.append(
                    f"En {a} se ignoró la predecesora {p} porque ya está implícita a través de {via[0]}."
                )
            else:
                keep.append(p)
        reducidas[a] = keep
    return reducidas, orden, avisos


# ─────────────────────────────────────────────────────────────────────────────
# 2. Construcción de la red (actividades en flechas, nodos = eventos)
# ─────────────────────────────────────────────────────────────────────────────
#
# Idea: las actividades con el MISMO conjunto de predecesoras salen del mismo
# nodo. Ese nodo representa "ya terminaron todas las del conjunto S".
# Una actividad X termina directamente en el nodo de S si S es el conjunto
# "más chico" de los que la contienen; si no, se usan actividades ficticias
# (líneas punteadas, duración 0) para conectar.

SRC = ("S", frozenset())
SINK = ("F",)


def construir_red(ids, red_preds):
    grupos: dict[frozenset, list[str]] = {}
    for a in ids:
        grupos.setdefault(frozenset(red_preds[a]), []).append(a)
    contiene = {a: [S for S in grupos if a in S] for a in ids}

    inicio = {a: ("S", frozenset(red_preds[a])) for a in ids}
    fin_logico = {}
    for a in ids:
        G = contiene[a]
        if not G:
            fin_logico[a] = SINK
        else:
            minimos = [S for S in G if all(S <= T for T in G)]
            fin_logico[a] = ("S", minimos[0]) if minimos else ("E", a)

    arcos = []  # dicts: kind, act, u, v, dur
    pares = set()
    ficticias = []
    for a in ids:
        u, v = inicio[a], fin_logico[a]
        if (u, v) in pares:  # dos actividades en paralelo → ficticia para distinguirlas
            nuevo = ("P", a)
            ficticias.append((nuevo, v))
            v = nuevo
        pares.add((u, v))
        arcos.append({"kind": "act", "act": a, "u": u, "v": v})

    for a in ids:
        for T in contiene[a]:
            destino = ("S", T)
            if fin_logico[a] != destino and (fin_logico[a], destino) not in ficticias:
                ficticias.append((fin_logico[a], destino))

    # reducción transitiva de ficticias (quita las que ya están implícitas)
    def alcanzable(origen, destino, aristas):
        ady = {}
        for (x, y) in aristas:
            ady.setdefault(x, []).append(y)
        pila, vistos = [origen], {origen}
        while pila:
            n = pila.pop()
            if n == destino:
                return True
            for m in ady.get(n, []):
                if m not in vistos:
                    vistos.add(m)
                    pila.append(m)
        return False

    finales = list(ficticias)
    for f in sorted(ficticias, key=lambda e: repr(e)):
        resto = [(x["u"], x["v"]) for x in arcos] + [g for g in finales if g != f]
        if alcanzable(f[0], f[1], resto):
            finales.remove(f)

    for (u, v) in finales:
        arcos.append({"kind": "dummy", "act": None, "u": u, "v": v})

    nodos = []
    for arc in arcos:
        for k in (arc["u"], arc["v"]):
            if k not in nodos:
                nodos.append(k)
    return nodos, arcos


# ─────────────────────────────────────────────────────────────────────────────
# 3. Layout (capas tipo Sugiyama con nodos virtuales para flechas largas)
# ─────────────────────────────────────────────────────────────────────────────

DX, DY, R = 215, 150, 23


def acomodar(nodos, arcos):
    preds = {n: [] for n in nodos}
    succs = {n: [] for n in nodos}
    for a in arcos:
        preds[a["v"]].append(a["u"])
        succs[a["u"]].append(a["v"])

    # topológico estable
    indeg = {n: len(preds[n]) for n in nodos}
    cola = [n for n in nodos if indeg[n] == 0]
    topo = []
    while cola:
        n = cola.pop(0)
        topo.append(n)
        for m in succs[n]:
            indeg[m] -= 1
            if indeg[m] == 0:
                cola.append(m)

    capa = {}
    for n in topo:
        capa[n] = max((capa[p] + 1 for p in preds[n]), default=0)
    # jala hacia la derecha los nodos que pueden ir más cerca de su sucesor
    for n in reversed(topo):
        # solo si acorta más flechas de las que alarga
        if succs[n] and n != SRC and len(succs[n]) > len(preds[n]):
            capa[n] = max(capa[n], min(capa[s] for s in succs[n]) - 1)
    L = max(capa.values())

    # nodos virtuales para flechas que brincan capas
    filas = [[] for _ in range(L + 1)]
    for n in topo:
        filas[capa[n]].append(n)
    vp = {n: [] for n in nodos}
    vs = {n: [] for n in nodos}
    for n in nodos:
        vp[n] = []
        vs[n] = []
    cadenas = []  # por arco: lista de nodos (reales y virtuales)
    for idx, a in enumerate(arcos):
        cadena = [a["u"]]
        for l in range(capa[a["u"]] + 1, capa[a["v"]]):
            v = ("V", idx, l)
            filas[l].append(v)
            vp[v], vs[v] = [], []
            cadena.append(v)
        cadena.append(a["v"])
        for x, y in zip(cadena, cadena[1:]):
            vs[x].append(y)
            vp[y].append(x)
        cadenas.append(cadena)

    pos = {}

    def reindex(fila):
        k = len(fila)
        for i, n in enumerate(fila):
            pos[n] = i - (k - 1) / 2

    for fila in filas:
        reindex(fila)
    for it in range(16):
        bajando = it % 2 == 0
        rango = range(1, L + 1) if bajando else range(L - 1, -1, -1)
        for l in rango:
            fila = filas[l]
            def bary(n):
                vec = vp[n] if bajando else vs[n]
                return sum(pos[m] for m in vec) / len(vec) if vec else pos[n]
            fila.sort(key=lambda n: (round(bary(n), 6), pos[n]))
            reindex(fila)

    coords = {}
    for n, p in pos.items():
        l = capa[n] if n in capa else n[2]
        coords[n] = (l * DX, p * DY)
    return coords, cadenas, capa, pos


def numerar(nodos, arcos, capa, pos):
    """Numera 1..n en orden topológico (izquierda→derecha, arriba→abajo)."""
    indeg = {n: 0 for n in nodos}
    succs = {n: [] for n in nodos}
    for a in arcos:
        indeg[a["v"]] += 1
        succs[a["u"]].append(a["v"])
    heap = [((capa[n], pos[n], i), n) for i, n in enumerate(nodos) if indeg[n] == 0]
    heapq.heapify(heap)
    num, k = {}, 1
    idx = {n: i for i, n in enumerate(nodos)}
    while heap:
        _, n = heapq.heappop(heap)
        num[n] = k
        k += 1
        for m in succs[n]:
            indeg[m] -= 1
            if indeg[m] == 0:
                heapq.heappush(heap, ((capa[m], pos[m], idx[m]), m))
    return num


# ─────────────────────────────────────────────────────────────────────────────
# 4. Cálculos CPM y rutas
# ─────────────────────────────────────────────────────────────────────────────

def calcular_cpm(nodos_ord, arcos, dur, num, unidad):
    entrantes = {n: [] for n in nodos_ord}
    salientes = {n: [] for n in nodos_ord}
    for a in arcos:
        entrantes[a["v"]].append(a)
        salientes[a["u"]].append(a)

    def D(a):
        return dur[a["act"]] if a["kind"] == "act" else 0.0

    TIP, TTT = {}, {}
    adelante, atras = [], []
    for n in nodos_ord:
        j = num[n]
        ent = sorted(entrantes[n], key=lambda a: num[a["u"]])
        if not ent:
            TIP[n] = 0.0
            adelante.append({"node": j, "text": f"TIP_{j} = 0", "value": 0})
            continue
        vals = [TIP[a["u"]] + D(a) for a in ent]
        TIP[n] = max(vals)
        sim = [f"TIP_{num[a['u']]} + D_{{{num[a['u']]},{j}}}" for a in ent]
        nums = [f"{fmt(TIP[a['u']])} + {fmt(D(a))}" for a in ent]
        etiquetas = [a["act"] if a["kind"] == "act" else "ficticia" for a in ent]
        if len(ent) == 1:
            txt = f"TIP_{j} = {sim[0]} = {nums[0]} = {fmt(TIP[n])}"
        else:
            txt = (f"TIP_{j} = máx{{{', '.join(sim)}}} = máx{{{', '.join('(' + x + ')' for x in nums)}}}"
                   f" = máx{{{', '.join(fmt(v) for v in vals)}}} = {fmt(TIP[n])}")
        adelante.append({"node": j, "text": txt, "value": TIP[n], "acts": etiquetas})

    fin = nodos_ord[-1]
    for n in reversed(nodos_ord):
        i = num[n]
        sal = sorted(salientes[n], key=lambda a: num[a["v"]])
        if not sal:
            TTT[n] = TIP[n]
            atras.append({"node": i, "text": f"TTT_{i} = TIP_{i} = {fmt(TTT[n])}", "value": TTT[n]})
            continue
        vals = [TTT[a["v"]] - D(a) for a in sal]
        TTT[n] = min(vals)
        sim = [f"TTT_{num[a['v']]} − D_{{{i},{num[a['v']]}}}" for a in sal]
        nums = [f"{fmt(TTT[a['v']])} − {fmt(D(a))}" for a in sal]
        if len(sal) == 1:
            txt = f"TTT_{i} = {sim[0]} = {nums[0]} = {fmt(TTT[n])}"
        else:
            txt = (f"TTT_{i} = mín{{{', '.join(sim)}}} = mín{{{', '.join('(' + x + ')' for x in nums)}}}"
                   f" = mín{{{', '.join(fmt(v) for v in vals)}}} = {fmt(TTT[n])}")
        atras.append({"node": i, "text": txt, "value": TTT[n]})

    return TIP, TTT, TIP[fin], {"forward": adelante, "backward": atras}


def enumerar_rutas(ids, red_preds):
    succ = {a: [] for a in ids}
    for a in ids:
        for p in red_preds[a]:
            succ[p].append(a)
    iniciales = [a for a in ids if not red_preds[a]]
    rutas, truncado = [], False

    def dfs(a, camino):
        nonlocal truncado
        if len(rutas) >= MAX_RUTAS:
            truncado = True
            return
        camino.append(a)
        if not succ[a]:
            rutas.append(list(camino))
        else:
            for s in succ[a]:
                dfs(s, camino)
        camino.pop()

    for a in iniciales:
        dfs(a, [])
    return rutas, truncado


def arcos_de_ruta(ruta, arcos, arc_de_act):
    """Traduce una ruta de actividades a los arcos (incluye ficticias) para resaltarla."""
    dummies = {}
    for k, a in enumerate(arcos):
        if a["kind"] == "dummy":
            dummies.setdefault(a["u"], []).append((a["v"], k))
    ids_arcos = []
    for x, y in zip(ruta, ruta[1:] + [None]):
        kx = arc_de_act[x]
        ids_arcos.append(kx)
        if y is None:
            break
        origen, destino = arcos[kx]["v"], arcos[arc_de_act[y]]["u"]
        if origen == destino:
            continue
        # BFS por ficticias
        prev = {origen: None}
        cola = [origen]
        while cola:
            n = cola.pop(0)
            if n == destino:
                break
            for (m, k) in dummies.get(n, []):
                if m not in prev:
                    prev[m] = (n, k)
                    cola.append(m)
        tramo = []
        n = destino
        while prev.get(n):
            n, k = prev[n]
            tramo.append(k)
        ids_arcos.extend(reversed(tramo))
    return ids_arcos


# ─────────────────────────────────────────────────────────────────────────────
# 5. Dibujo SVG
# ─────────────────────────────────────────────────────────────────────────────

SVG_STYLE = """
.cpm{--bg:#ffffff;--grid:#edf2fa;--arc:#94a1b8;--txt:#1f2b46;--muted:#6b7a96;--node:#ffffff;--nodeS:#a9bcdc;--critNode:#eef4ff;
--crit:#3f7fe0;--critHalo:#d3e3fc;--critHi:#ffffff;--tip:#3d9a6a;--ttt:#d8626c;--dummy:#b0bbcd;--quad:#4c5a76;--quadBg:#ffffff}
.cpm.dark{--bg:#15213a;--grid:#1c2a47;--arc:#7d8eb2;--txt:#e9effb;--muted:#a3b3d2;--node:#192845;--nodeS:#7f98c9;--critNode:#1f3762;
--crit:#8fbaff;--critHalo:#2b4a80;--critHi:#e8f1ff;--tip:#86d4a8;--ttt:#ff9ea6;--dummy:#5f7099;--quad:#c6d3ee;--quadBg:#192845}
.cpm text{font-family:"Avenir Next","Segoe UI",Inter,system-ui,-apple-system,sans-serif;fill:var(--txt)}
.cpm .bg{fill:var(--bg)} .cpm .gridline{stroke:var(--grid);stroke-width:1}
.cpm .arc .line{fill:none;stroke:var(--arc);stroke-width:2}
.cpm .arc.dummy .line{stroke:var(--dummy);stroke-dasharray:7 6;stroke-width:1.8}
.cpm .arc .halo{fill:none;stroke:var(--critHalo);stroke-width:11;stroke-linecap:round;opacity:.9}
.cpm .arc.crit .line{stroke:var(--crit);stroke-width:3.4}
.cpm .arc .flow{fill:none;stroke:var(--critHi);stroke-width:1.4;stroke-dasharray:3 18;opacity:.85;animation:cpmflow 2.2s linear infinite}
.cpm .arc .tick{stroke:var(--crit);stroke-width:1.8;stroke-linecap:round}
.cpm .arc .hit{fill:none;stroke:transparent;stroke-width:16;pointer-events:stroke;cursor:pointer}
.cpm .lbl-id{font-weight:800;font-size:16px}
.cpm .lbl-d{font-weight:600;font-size:13px;fill:var(--muted)}
.cpm .arc.crit .lbl-id,.cpm .arc.crit .lbl-d{fill:var(--crit)}
.cpm .node circle{fill:var(--node);stroke:var(--nodeS);stroke-width:2.2}
.cpm .node.crit circle{stroke:var(--crit);stroke-width:2.8;fill:var(--critNode)}
.cpm .node .num{font-weight:800;font-size:16px}
.cpm .tipbox{fill:none;stroke:var(--tip);stroke-width:1.8} .cpm .tiptxt{fill:var(--tip);font-weight:800;font-size:12.5px}
.cpm .tttbox{fill:none;stroke:var(--ttt);stroke-width:1.8} .cpm .ttttxt{fill:var(--ttt);font-weight:800;font-size:11.5px}
.cpm .quad circle{fill:var(--quadBg);stroke:var(--nodeS);stroke-width:1.2}
.cpm .quad line{stroke:var(--nodeS);stroke-width:1}
.cpm .quad text{font-size:9.5px;font-weight:700;fill:var(--quad)}
.cpm .arc.crit .quad circle,.cpm .arc.crit .quad line{stroke:var(--crit)}
.cpm.noquad .quad{display:none}
.cpm .m-n{fill:var(--arc)} .cpm .m-c{fill:var(--crit)} .cpm .m-d{fill:var(--dummy)}
.cpm.focus .arc:not(.hl),.cpm.focus .node:not(.hl){opacity:.15}
.cpm .arc.hl .line{stroke-width:4}
.cpm .arc.hov .line{stroke-width:4.4}
@keyframes cpmflow{to{stroke-dashoffset:-42}}
"""


def _catmull(puntos, pasos=18):
    """Curva suave que pasa por todos los puntos (para flechas que cruzan capas)."""
    if len(puntos) == 2:
        return list(puntos)
    p = [puntos[0]] + list(puntos) + [puntos[-1]]
    out = []
    for i in range(1, len(p) - 2):
        p0, p1, p2, p3 = p[i - 1], p[i], p[i + 1], p[i + 2]
        for s in range(pasos):
            t = s / pasos
            t2, t3 = t * t, t * t * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2
                       + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2
                       + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            out.append((x, y))
    out.append(puntos[-1])
    return out


def _recortar(pts, c_ini, r_ini, c_fin, r_fin):
    def fuera(p, c, r):
        return math.hypot(p[0] - c[0], p[1] - c[1]) >= r

    # inicio
    i = 0
    while i < len(pts) - 1 and not fuera(pts[i + 1], c_ini, r_ini):
        i += 1
    a, b = pts[i], pts[i + 1]
    start = _interseccion(a, b, c_ini, r_ini)
    j = len(pts) - 1
    while j > 0 and not fuera(pts[j - 1], c_fin, r_fin):
        j -= 1
    a2, b2 = pts[j], pts[j - 1]
    end = _interseccion(a2, b2, c_fin, r_fin)
    medio = pts[i + 1:j]
    return [start] + medio + [end]


def _interseccion(dentro, fuera_p, c, r):
    # punto sobre el segmento a distancia r del centro (bisección)
    lo, hi = 0.0, 1.0
    for _ in range(30):
        m = (lo + hi) / 2
        p = (dentro[0] + (fuera_p[0] - dentro[0]) * m, dentro[1] + (fuera_p[1] - dentro[1]) * m)
        if math.hypot(p[0] - c[0], p[1] - c[1]) < r:
            lo = m
        else:
            hi = m
    m = (lo + hi) / 2
    return (dentro[0] + (fuera_p[0] - dentro[0]) * m, dentro[1] + (fuera_p[1] - dentro[1]) * m)


def _largo(pts):
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))


def _punto_en(pts, dist):
    """Punto y tangente unitaria a cierta distancia sobre la polilínea."""
    acum = 0.0
    for a, b in zip(pts, pts[1:]):
        seg = math.hypot(b[0] - a[0], b[1] - a[1])
        if seg > 0 and acum + seg >= dist:
            t = (dist - acum) / seg
            return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t), ((b[0] - a[0]) / seg, (b[1] - a[1]) / seg)
        acum += seg
    a, b = pts[-2], pts[-1]
    seg = math.hypot(b[0] - a[0], b[1] - a[1]) or 1
    return b, ((b[0] - a[0]) / seg, (b[1] - a[1]) / seg)


def _d(pts):
    return "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts)


def dibujar_svg(nodos, arcos, cadenas, coords, num, TIP, TTT, info_act, nodos_criticos, arcos_criticos):
    partes_arcos, partes_nodos = [], []
    xs, ys = [], []

    for k, (arc, cadena) in enumerate(zip(arcos, cadenas)):
        puntos = [coords[n] for n in cadena]
        densos = _catmull(puntos)
        es_crit = k in arcos_criticos
        cu, cv = coords[arc["u"]], coords[arc["v"]]
        pts = _recortar(densos, cu, R + 1, cv, R + 4)
        largo = _largo(pts)
        d = _d(pts)
        clases = ["arc", "dummy" if arc["kind"] == "dummy" else "act"]
        if es_crit:
            clases.append("crit")
        marker = "m-crit" if es_crit else ("m-dummy" if arc["kind"] == "dummy" else "m-norm")
        g = [f'<g class="{" ".join(clases)}" data-arc="{k}" data-act="{escape(arc["act"] or "")}" '
             f'data-from="{num[arc["u"]]}" data-to="{num[arc["v"]]}">']
        if es_crit:
            g.append(f'<path class="halo" d="{d}"/>')
        g.append(f'<path class="line" d="{d}" marker-end="url(#{marker})"/>')
        if es_crit:
            g.append(f'<path class="flow" d="{d}"/>')
            # "rayitas" como en el cuaderno
            paso = 15
            s = paso
            while s < largo - 14:
                (px, py), (tx, ty) = _punto_en(pts, s)
                nx, ny = -ty, tx
                g.append(f'<line class="tick" x1="{px - nx * 6:.1f}" y1="{py - ny * 6:.1f}" '
                         f'x2="{px + nx * 6:.1f}" y2="{py + ny * 6:.1f}"/>')
                s += paso
        g.append(f'<path class="hit" d="{d}"/>')
        xs += [p[0] for p in pts]
        ys += [p[1] for p in pts]

        if arc["kind"] == "act":
            info = info_act[arc["act"]]
            (mx, my), (tx, ty) = _punto_en(pts, largo / 2)
            nx, ny = -ty, tx
            if ny > 0 or (abs(ny) < 1e-6 and nx > 0):
                nx, ny = -nx, -ny  # normal "hacia arriba"
            lx, ly = mx + nx * 15, my + ny * 15
            ancla = "middle"
            if abs(ty) > 0.85:  # flecha casi vertical: etiqueta a un lado
                lx, ly, ancla = mx - 12, my + 5, "end"
            g.append(f'<text x="{lx:.1f}" y="{ly + 4:.1f}" text-anchor="{ancla}">'
                     f'<tspan class="lbl-id">{escape(arc["act"])}</tspan>'
                     f'<tspan class="lbl-d" dx="4">{fmt(info["dur"])}</tspan></text>')
            # círculo de 4 cuadrantes (IP | TP / IT | TT) del lado contrario
            qx, qy = mx - nx * 36, my - ny * 36
            if abs(ty) > 0.85:
                qx, qy = mx + 36, my
            qr = 21
            g.append(f'<g class="quad" transform="translate({qx:.1f},{qy:.1f})">'
                     f'<circle r="{qr}"/><line x1="{-qr}" y1="0" x2="{qr}" y2="0"/>'
                     f'<line x1="0" y1="{-qr}" x2="0" y2="{qr}"/>'
                     f'<text x="-10" y="-5" text-anchor="middle">{fmt(info["ip"])}</text>'
                     f'<text x="10" y="-5" text-anchor="middle">{fmt(info["tp"])}</text>'
                     f'<text x="-10" y="13" text-anchor="middle">{fmt(info["it"])}</text>'
                     f'<text x="10" y="13" text-anchor="middle">{fmt(info["tt"])}</text></g>')
            xs += [qx - qr, qx + qr, lx - 20, lx + 20]
            ys += [qy - qr, qy + qr, ly - 16, ly + 8]
        g.append("</g>")
        partes_arcos.append("".join(g))

    for n in nodos:
        x, y = coords[n]
        j = num[n]
        clase = "node crit" if n in nodos_criticos else "node"
        tip, ttt = fmt(TIP[n]), fmt(TTT[n])
        w = max(26, 9 * len(tip) + 10)
        tw = max(30, 8 * len(ttt) + 18)
        partes_nodos.append(
            f'<g class="{clase}" data-node="{j}">'
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{R}"/>'
            f'<text class="num" x="{x:.1f}" y="{y + 6:.1f}" text-anchor="middle">{j}</text>'
            f'<rect class="tipbox" x="{x - 4 - w:.1f}" y="{y - R - 34:.1f}" width="{w}" height="24" rx="2"/>'
            f'<text class="tiptxt" x="{x - 4 - w / 2:.1f}" y="{y - R - 17:.1f}" text-anchor="middle">{tip}</text>'
            f'<polygon class="tttbox" points="{x + 4 + tw / 2:.1f},{y - R - 38:.1f} {x + 4:.1f},{y - R - 9:.1f} '
            f'{x + 4 + tw:.1f},{y - R - 9:.1f}"/>'
            f'<text class="ttttxt" x="{x + 4 + tw / 2:.1f}" y="{y - R - 13:.1f}" text-anchor="middle">{ttt}</text>'
            f'</g>')
        xs += [x - R - w - 8, x + R + tw + 8]
        ys += [y - R - 42, y + R]

    pad = 40
    minx, maxx = min(xs) - pad, max(xs) + pad
    miny, maxy = min(ys) - pad, max(ys) + pad
    W, H = maxx - minx, maxy - miny

    # fondo y cuadrícula (tipo cuaderno) más grandes que el dibujo, para el zoom/pan
    ext = 2400
    bx0, by0, bx1, by1 = minx - ext, miny - ext, maxx + ext, maxy + ext
    grid = []
    gx = math.floor(bx0 / 24) * 24
    while gx <= bx1:
        grid.append(f'<line class="gridline" x1="{gx}" y1="{by0:.0f}" x2="{gx}" y2="{by1:.0f}"/>')
        gx += 24
    gy = math.floor(by0 / 24) * 24
    while gy <= by1:
        grid.append(f'<line class="gridline" x1="{bx0:.0f}" y1="{gy}" x2="{bx1:.0f}" y2="{gy}"/>')
        gy += 24

    defs = (
        '<defs>'
        '<marker id="m-norm" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" '
        'orient="auto-start-reverse" markerUnits="userSpaceOnUse"><path class="m-n" d="M0,0 L10,5 L0,10 z"/></marker>'
        '<marker id="m-dummy" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" '
        'orient="auto-start-reverse" markerUnits="userSpaceOnUse"><path class="m-d" d="M0,0 L10,5 L0,10 z"/></marker>'
        '<marker id="m-crit" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="13" markerHeight="13" '
        'orient="auto-start-reverse" markerUnits="userSpaceOnUse"><path class="m-c" d="M0,0 L10,5 L0,10 z"/></marker>'
        '</defs>'
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" class="cpm" viewBox="{minx:.0f} {miny:.0f} {W:.0f} {H:.0f}" '
        f'width="{W:.0f}" height="{H:.0f}" role="img" aria-label="Red CPM">'
        f'<style>{SVG_STYLE}</style>{defs}'
        f'<rect class="bg" x="{bx0:.0f}" y="{by0:.0f}" width="{bx1 - bx0:.0f}" height="{by1 - by0:.0f}"/>'
        f'<g class="grid">{"".join(grid)}</g>'
        f'<g class="arcs">{"".join(partes_arcos)}</g>'
        f'<g class="nodes">{"".join(partes_nodos)}</g>'
        '</svg>'
    )


# ─────────────────────────────────────────────────────────────────────────────
# 6. Función principal y handler HTTP
# ─────────────────────────────────────────────────────────────────────────────

def solve(payload: dict) -> dict:
    unidad = str(payload.get("unit") or "semanas").strip()[:20] or "semanas"
    ids, acts = leer_tabla(payload)
    red_preds, _orden, avisos = reducir_predecesoras(ids, acts)
    dur = {a: acts[a]["dur"] for a in ids}

    nodos, arcos = construir_red(ids, red_preds)
    coords, cadenas, capa, pos = acomodar(nodos, arcos)
    num = numerar(nodos, arcos, capa, pos)
    nodos_ord = sorted(nodos, key=lambda n: num[n])
    TIP, TTT, T, pasos = calcular_cpm(nodos_ord, arcos, dur, num, unidad)

    arc_de_act = {a["act"]: k for k, a in enumerate(arcos) if a["kind"] == "act"}
    info_act = {}
    actividades = []
    for a in ids:
        arc = arcos[arc_de_act[a]]
        u, v = arc["u"], arc["v"]
        ip = TIP[u]
        tp = ip + dur[a]
        tt = TTT[v]
        it = tt - dur[a]
        ht = tt - ip - dur[a]
        hl = TIP[v] - ip - dur[a]
        if abs(ht) < EPS:
            ht = 0.0
        if abs(hl) < EPS:
            hl = 0.0
        info = {"id": a, "desc": acts[a]["desc"], "preds": acts[a]["preds"], "preds_used": red_preds[a],
                "dur": dur[a], "i": num[u], "j": num[v], "ip": ip, "tp": tp, "it": it, "tt": tt,
                "ht": ht, "hl": hl, "critical": abs(ht) < EPS, "arc": arc_de_act[a]}
        info_act[a] = info
        actividades.append(info)

    rutas_act, truncado = enumerar_rutas(ids, red_preds)
    rutas = []
    for r in rutas_act:
        total = sum(dur[a] for a in r)
        arcs_r = arcos_de_ruta(r, arcos, arc_de_act)
        nodos_r = []
        for k in arcs_r:
            for n in (arcos[k]["u"], arcos[k]["v"]):
                if num[n] not in nodos_r:
                    nodos_r.append(num[n])
        rutas.append({
            "acts": r,
            "durs": [dur[a] for a in r],
            "total": total,
            "slack": max(0.0, T - total) if abs(T - total) > EPS else 0.0,
            "critical": abs(total - T) < EPS,
            "arcs": arcs_r,
            "nodes": nodos_r,
            "label": "-".join(r),
            "sum": " + ".join(fmt(dur[a]) for a in r),
        })
    rutas.sort(key=lambda x: (-x["total"], x["label"]))
    for i, r in enumerate(rutas, start=1):
        r["n"] = i

    arcos_criticos, nodos_criticos = set(), set()
    for r in rutas:
        if r["critical"]:
            arcos_criticos.update(r["arcs"])
            for k in r["arcs"]:
                nodos_criticos.add(arcos[k]["u"])
                nodos_criticos.add(arcos[k]["v"])
    if not rutas or truncado:
        # respaldo: arcos de actividades con holgura 0
        for a in ids:
            if info_act[a]["critical"]:
                arcos_criticos.add(arc_de_act[a])

    svg = dibujar_svg(nodos, arcos, cadenas, coords, num, TIP, TTT, info_act, nodos_criticos, arcos_criticos)

    ficticias = [{"i": num[a["u"]], "j": num[a["v"]], "arc": k}
                 for k, a in enumerate(arcos) if a["kind"] == "dummy"]
    if ficticias:
        avisos.append(f"Se usaron {len(ficticias)} actividad(es) ficticia(s) (línea punteada, duración 0) "
                      "para respetar las precedencias.")
    if truncado:
        avisos.append(f"Hay demasiadas rutas; solo se muestran las primeras {MAX_RUTAS}.")

    criticas = [r for r in rutas if r["critical"]]
    return {
        "ok": True,
        "unit": unidad,
        "duration": T,
        "duration_str": fmt(T),
        "critical_paths": [{"label": r["label"], "sum": r["sum"], "total": r["total"], "n": r["n"]} for r in criticas],
        "activities": actividades,
        "nodes": [{"num": num[n], "tip": TIP[n], "ttt": TTT[n], "critical": n in nodos_criticos}
                  for n in nodos_ord],
        "dummies": ficticias,
        "paths": rutas,
        "paths_truncated": truncado,
        "steps": pasos,
        "warnings": avisos,
        "svg": svg,
    }


def resolver_seguro(payload) -> tuple[int, dict]:
    if not isinstance(payload, dict):
        return 400, {"ok": False, "errors": ["Solicitud inválida."]}
    try:
        return 200, solve(payload)
    except CPMError as e:
        return 422, {"ok": False, "errors": e.errores}
    except Exception as e:  # noqa: BLE001 — nunca regresar un 500 sin mensaje
        return 500, {"ok": False, "errors": [f"Error interno al resolver: {type(e).__name__}: {e}"]}


def enviar_json(req: BaseHTTPRequestHandler, code: int, obj: dict):
    body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    req.send_response(code)
    req.send_header("Content-Type", "application/json; charset=utf-8")
    req.send_header("Cache-Control", "no-store")
    req.send_header("Content-Length", str(len(body)))
    req.end_headers()
    req.wfile.write(body)


def atender_post(req: BaseHTTPRequestHandler):
    try:
        n = int(req.headers.get("Content-Length") or 0)
    except ValueError:
        n = 0
    if n > MAX_BODY:
        return enviar_json(req, 413, {"ok": False, "errors": ["La tabla es demasiado grande."]})
    try:
        payload = json.loads(req.rfile.read(n).decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return enviar_json(req, 400, {"ok": False, "errors": ["JSON inválido."]})
    code, obj = resolver_seguro(payload)
    enviar_json(req, code, obj)


class handler(BaseHTTPRequestHandler):  # nombre requerido por Vercel
    def do_POST(self):
        atender_post(self)

    def do_GET(self):
        enviar_json(self, 200, {"ok": True, "service": "Ruta crítica (CPM)", "usage": "POST {activities:[...]}"})
