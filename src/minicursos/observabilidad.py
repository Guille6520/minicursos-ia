"""Qué ha pasado en una generación: en qué se va el tiempo, qué falla y qué cuesta.

Todo sale de llamadas.jsonl, así que sirve también para cursos generados antes de que
existiera este módulo, y no hace falta tener nada encendido mientras se genera.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from html import escape
from pathlib import Path

from minicursos.registro import LlamadaModelo

# A partir de aquí aviso. Son umbrales míos, puestos mirando las cuatro medidas de
# docs/medidas-paralelo y el curso de ejemplo; no son de ninguna norma.
MAX_TASA_ERROR = 0.10
MAX_P95_S = {"texto": 30.0, "imagen": 20.0, "voz": 20.0, "video": 90.0}


@dataclass
class MetricasModelo:
    operacion: str
    modelo: str
    llamadas: int
    errores: int
    reintentos: int
    p50_s: float
    p95_s: float
    maximo_s: float
    coste_eur: float


@dataclass
class Ejecucion:
    """Las llamadas de una misma orden: la generación, o una regeneración de la app."""

    id: str
    inicio: datetime
    reloj_s: float
    suma_s: float
    coste_eur: float
    llamadas: list[LlamadaModelo] = field(repr=False)

    @property
    def paralelismo(self) -> float:
        """Cuántas llamadas había en marcha de media. 1 es ir de una en una."""
        return self.suma_s / self.reloj_s if self.reloj_s else 1.0


def percentil(valores: list[float], p: float) -> float:
    """El valor más pequeño que deja por debajo al p % (rango más cercano). Con pocas
    llamadas es un valor que se ha dado de verdad, no una interpolación."""
    orden = sorted(valores)
    return orden[max(0, math.ceil(p / 100 * len(orden)) - 1)] if orden else 0.0


def por_modelo(llamadas: list[LlamadaModelo]) -> list[MetricasModelo]:
    grupos: dict[tuple[str, str], list[LlamadaModelo]] = defaultdict(list)
    for x in llamadas:
        grupos[(x.operacion, x.modelo)].append(x)
    resultado = []
    for (operacion, modelo), grupo in sorted(grupos.items()):
        latencias = [x.latencia_s for x in grupo]
        resultado.append(MetricasModelo(
            operacion=operacion, modelo=modelo, llamadas=len(grupo),
            errores=sum(1 for x in grupo if x.error),
            reintentos=sum(1 for x in grupo if x.intento > 1),
            p50_s=round(percentil(latencias, 50), 2), p95_s=round(percentil(latencias, 95), 2),
            maximo_s=round(max(latencias), 2), coste_eur=round(sum(x.coste_eur for x in grupo), 6),
        ))
    return resultado


def ejecuciones(llamadas: list[LlamadaModelo], hueco_s: float = 60) -> list[Ejecucion]:
    """Separa el registro en ejecuciones. Los registros antiguos no llevan identificador:
    ahí corto cuando pasa más de un minuto sin ninguna llamada en marcha."""
    grupos: dict[str, list[LlamadaModelo]] = defaultdict(list)
    fin_anterior, n = None, 0
    for x in sorted(llamadas, key=lambda x: x.inicio):
        clave = x.ejecucion
        if not clave:
            if fin_anterior and (x.inicio - fin_anterior).total_seconds() > hueco_s:
                n += 1
            fin_anterior = max(fin_anterior or x.momento, x.momento)
            clave = f"sin-id-{n}"
        grupos[clave].append(x)
    resultado = []
    for clave, grupo in grupos.items():
        inicio = min(x.inicio for x in grupo)
        resultado.append(Ejecucion(
            id=clave, inicio=inicio,
            reloj_s=round((max(x.momento for x in grupo) - inicio).total_seconds(), 1),
            suma_s=round(sum(x.latencia_s for x in grupo), 1),
            coste_eur=round(sum(x.coste_eur for x in grupo), 6), llamadas=grupo,
        ))
    return sorted(resultado, key=lambda e: e.inicio)


def alertas(llamadas: list[LlamadaModelo]) -> list[str]:
    avisos = []
    for m in por_modelo(llamadas):
        if m.errores / m.llamadas > MAX_TASA_ERROR:
            avisos.append(
                f"{m.modelo}: falla {m.errores} de {m.llamadas} llamadas "
                f"({100 * m.errores / m.llamadas:.0f} %)"
            )
        if m.p95_s > MAX_P95_S.get(m.operacion, math.inf):
            avisos.append(
                f"{m.modelo}: el 95 % de las llamadas tarda hasta {m.p95_s:.0f} s "
                f"(aviso a partir de {MAX_P95_S[m.operacion]:.0f} s)"
            )
    return avisos


def cuellos_de_botella(e: Ejecucion, cuantos: int = 3) -> list[tuple[str, float]]:
    """Tiempo de reloj en que una pieza era lo único que estaba en marcha: mientras tanto
    todo lo demás esperaba, así que es lo primero que conviene acelerar."""
    cortes = sorted({t for x in e.llamadas for t in (x.inicio, x.momento)})
    solo: dict[str, float] = defaultdict(float)
    for a, b in zip(cortes, cortes[1:], strict=False):
        activas = [x for x in e.llamadas if x.inicio < b and x.momento > a]
        if len({x.pieza for x in activas}) == 1:
            solo[activas[0].pieza] += (b - a).total_seconds()
    return sorted(((p, round(s, 1)) for p, s in solo.items()), key=lambda x: -x[1])[:cuantos]


# --- Cascada en SVG ---------------------------------------------------------------------

# Tres tonos que se distinguen con daltonismo y un gris para lo que no llama a ningún
# modelo. El nombre de la pieza va siempre escrito: el color nunca es la única pista
COLORES = {"texto": "#257de0", "voz": "#f47230", "imagen": "#00b894", "video": "#8a939c"}
NOMBRES = {"texto": "Texto", "voz": "Voz", "imagen": "Imagen", "video": "Vídeo (en local)"}
ROJO = "#c62828"


def _paso(total: float) -> float:
    for paso in (1, 2, 5, 10, 20, 30, 60, 120, 300, 600):
        if total / paso <= 8:
            return paso
    return total / 8


def cascada_svg(e: Ejecucion, ancho: int = 980) -> str:
    """Una fila por pieza y una barra por llamada, colocada cuando ocurrió."""
    filas: dict[str, list[LlamadaModelo]] = {}
    for x in sorted(e.llamadas, key=lambda x: x.inicio):
        filas.setdefault(x.pieza, []).append(x)
    margen, alto_fila, arriba = 178, 24, 52
    total = max(e.reloj_s, 0.1)
    escala = (ancho - margen - 24) / total
    alto = arriba + alto_fila * len(filas) + 12
    s = [
        f'<svg viewBox="0 0 {ancho} {alto}" width="100%" role="img" '
        'aria-label="Cascada de llamadas: una fila por pieza, con el momento y la duración de '
        'cada llamada" xmlns="http://www.w3.org/2000/svg" '
        'font-family="system-ui, Segoe UI, sans-serif" font-size="12">'
    ]
    x_leyenda = margen
    for op in COLORES:
        if any(x.operacion == op for x in e.llamadas):
            s.append(
                f'<rect x="{x_leyenda}" y="4" width="12" height="12" rx="3" fill="{COLORES[op]}"/>'
                f'<text x="{x_leyenda + 18}" y="14" fill="#4a5661">{NOMBRES[op]}</text>'
            )
            x_leyenda += 30 + 7.2 * len(NOMBRES[op])
    t = 0.0
    while t <= total:
        x = margen + t * escala
        s.append(
            f'<line x1="{x:.1f}" y1="{arriba - 8}" x2="{x:.1f}" y2="{alto - 8}" stroke="#e3e8ec"/>'
            f'<text x="{x:.1f}" y="{arriba - 14}" text-anchor="middle" fill="#6b7782">'
            f"{t:g} s</text>"
        )
        t += _paso(total)
    for i, (pieza, grupo) in enumerate(filas.items()):
        y = arriba + i * alto_fila
        s.append(f'<text x="{margen - 10}" y="{y + 13}" text-anchor="end" fill="#22303a">'
                 f"{escape(pieza)}</text>")
        for x in grupo:
            desde = margen + (x.inicio - e.inicio).total_seconds() * escala
            largo = max(3.0, x.latencia_s * escala - 1)
            detalle = f"{pieza}: {x.latencia_s:.1f} s, {x.coste_eur:.5f} €, {x.modelo}"
            if x.intento > 1:
                detalle += f", intento {x.intento}"
            if x.error:
                detalle += f". Falló: {x.error[:160]}"
            s.append(
                f'<g><title>{escape(detalle)}</title><rect x="{desde:.1f}" y="{y + 2}" '
                f'width="{largo:.1f}" height="14" rx="3" fill="{COLORES[x.operacion]}"'
                + (f' stroke="{ROJO}" stroke-width="2"' if x.error else "") + "/>"
                + (f'<text x="{desde + largo + 4:.1f}" y="{y + 13}" fill="{ROJO}">✕ falló</text>'
                   if x.error else "")
                + "</g>"
            )
    return "".join(s) + "</svg>"


# --- Resumen de varios cursos -----------------------------------------------------------

def texto_resumen(llamadas: list[LlamadaModelo]) -> str:
    lineas = []
    for e in ejecuciones(llamadas):
        lineas.append(
            f"{e.inicio:%Y-%m-%d %H:%M} UTC  {len(e.llamadas):>3} llamadas"
            f"  reloj {e.reloj_s:>6.1f} s"
            f"  suma {e.suma_s:>6.1f} s  x{e.paralelismo:.1f}  {e.coste_eur:.5f} €"
        )
    lineas.append("")
    lineas.append(f"{'modelo':<40} {'n':>4} {'fallos':>6} {'p50':>7} {'p95':>7} {'€':>9}")
    for m in por_modelo(llamadas):
        lineas.append(
            f"{m.modelo:<40} {m.llamadas:>4} {m.errores:>6} {m.p50_s:>6.1f}s {m.p95_s:>6.1f}s "
            f"{m.coste_eur:>9.5f}"
        )
    if ejecuciones(llamadas):
        mayor = max(ejecuciones(llamadas), key=lambda e: len(e.llamadas))
        cuellos = ", ".join(f"{p} ({s:.1f} s)" for p, s in cuellos_de_botella(mayor))
        if cuellos:
            lineas += ["", f"Lo que hace esperar a todo lo demás: {cuellos}"]
    lineas += [f"AVISO  {a}" for a in alertas(llamadas)]
    return "\n".join(lineas)


def pagina_html(titulo: str, llamadas: list[LlamadaModelo]) -> str:
    """Informe suelto para enseñarlo sin abrir la app."""
    partes = []
    for e in ejecuciones(llamadas):
        partes.append(
            f"<h2>{e.inicio:%d/%m/%Y %H:%M} UTC</h2><p>{len(e.llamadas)} llamadas en "
            f"{e.reloj_s:.1f} s de reloj ({e.suma_s:.1f} s sumadas, {e.paralelismo:.1f} a la vez "
            f"de media). {e.coste_eur:.5f} €.</p>{cascada_svg(e)}"
        )
    filas = "".join(
        f"<tr><td>{escape(m.modelo)}</td><td>{m.llamadas}</td><td>{m.errores}</td>"
        f"<td>{m.reintentos}</td><td>{m.p50_s:.1f}</td><td>{m.p95_s:.1f}</td>"
        f"<td>{m.coste_eur:.5f}</td></tr>" for m in por_modelo(llamadas)
    )
    avisos = "".join(f"<li>{escape(a)}</li>" for a in alertas(llamadas))
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(titulo)}</title>
<style>
body {{ font-family: system-ui, "Segoe UI", sans-serif; color: #0b1f2a; background: #fff;
  max-width: 1040px; margin: 0 auto; padding: 32px 20px; line-height: 1.5; }}
svg {{ min-width: 720px; }} .ancho {{ overflow-x: auto; }}
table {{ border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; }}
th, td {{ padding: 8px; border-bottom: 1px solid #dde3e8; text-align: right; }}
th:first-child, td:first-child {{ text-align: left; }}
</style></head><body>
<h1>{escape(titulo)}</h1>
{f"<h2>Avisos</h2><ul>{avisos}</ul>" if avisos else "<p>Sin avisos.</p>"}
<div class="ancho">{"".join(partes)}</div>
<h2>Por modelo</h2>
<div class="ancho"><table><tr><th>Modelo</th><th>Llamadas</th><th>Fallos</th><th>Reintentos</th>
<th>p50 (s)</th><th>p95 (s)</th><th>€</th></tr>{filas}</table></div>
</body></html>
"""


def leer_llamadas(carpeta: Path) -> list[LlamadaModelo]:
    ruta = carpeta / "llamadas.jsonl"
    if not ruta.exists():
        return []
    lineas = ruta.read_text(encoding="utf-8").splitlines()
    return [LlamadaModelo.model_validate_json(x) for x in lineas if x.strip()]
