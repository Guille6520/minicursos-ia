"""Subtítulos de cada lección en WebVTT, a partir de la narración.

Si el proveedor de voz dice cuándo empieza cada frase (Edge lo hace), se usan sus tiempos.
Si no, se reparte la duración de la diapositiva según lo largo de cada frase: se desvía
algo, pero vuelve a cuadrar en cada cambio de diapositiva.
"""

from __future__ import annotations

import re

from minicursos.diapositivas import diapositivas
from minicursos.esquemas import AudioLeccion, Frase, Leccion, Temario

# Dos líneas de unos 42 caracteres es lo que se lee sin agobios en un móvil
MAX_CARACTERES = 84


def _repartir(texto: str, inicio: float, fin: float, trozos: list[str]) -> list[Frase]:
    total = sum(len(t) for t in trozos) or 1
    frases, t = [], inicio
    for trozo in trozos:
        siguiente = t + (fin - inicio) * len(trozo) / total
        frases.append(Frase(texto=trozo, inicio_s=t, fin_s=siguiente))
        t = siguiente
    return frases


def _trocear(texto: str) -> list[str]:
    """Parte una frase larga en trozos parecidos, sin dejar una palabra suelta al final."""
    palabras = texto.split()
    if len(texto) <= MAX_CARACTERES:
        return [" ".join(palabras)]
    objetivo = len(texto) / -(-len(texto) // MAX_CARACTERES)
    trozos, actual = [], ""
    for palabra in palabras:
        prueba = f"{actual} {palabra}".strip()
        if actual and (len(prueba) > MAX_CARACTERES or len(actual) >= objetivo):
            trozos.append(actual)
            actual = palabra
        else:
            actual = prueba
    return [*trozos, actual]


def frases_leccion(audio: AudioLeccion, leccion: Leccion, temario: Temario) -> list[Frase]:
    """Todas las frases de la lección, con el tiempo contado desde el inicio del vídeo."""
    narraciones = {d.indice: d.narracion for d in diapositivas(leccion, temario)}
    resultado, base = [], 0.0
    for pista in audio.pistas:
        texto = narraciones.get(pista.diapositiva, "")
        frases = pista.frases or _repartir(
            texto, 0.0, pista.duracion_s, re.findall(r"\S.*?[.!?…](?=\s|$)|\S.*$", texto)
        )
        for f in frases:
            resultado += _repartir(
                f.texto, base + f.inicio_s, base + min(f.fin_s, pista.duracion_s),
                _trocear(f.texto),
            )
        base += pista.duracion_s + audio.pausa_s
    return resultado


def _tiempo(segundos: float) -> str:
    ms = round(segundos * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}.{ms % 1000:03d}"


def webvtt(frases: list[Frase]) -> str:
    bloques = ["WEBVTT"]
    for f in frases:
        texto = f.texto.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        bloques.append(f"{_tiempo(f.inicio_s)} --> {_tiempo(f.fin_s)}\n{texto}")
    return "\n\n".join(bloques) + "\n"


def inicio_de_cada_seccion(audio: AudioLeccion) -> dict[int, float]:
    """Segundo del vídeo en que empieza cada sección (la 0 es la portada)."""
    inicios, t = {}, 0.0
    for pista in audio.pistas:
        inicios[pista.diapositiva] = round(t, 2)
        t += pista.duracion_s + audio.pausa_s
    return inicios
