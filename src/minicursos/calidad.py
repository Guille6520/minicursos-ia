"""Avisos de calidad que el código puede detectar solo y que la revisión humana debe ver.

No bloquean la generación: son pistas para quien revisa. El caso que me encontré al
probar con modelos reales es que la opción correcta suele ser la más larga, y eso
regala la respuesta. Ni Haiku 5.5 ni Sonnet 5.5 lo evitan aunque el prompt lo pida.
"""

from __future__ import annotations

from minicursos.esquemas import Pregunta, TestLeccion

# La correcta se marca si mide un 25 % más que la media de las otras tres
UMBRAL_LONGITUD = 1.25


def correcta_destaca_por_longitud(p: Pregunta) -> bool:
    largos = [len(o) for o in p.opciones]
    correcta = largos[p.correcta]
    otras = [x for i, x in enumerate(largos) if i != p.correcta]
    return correcta == max(largos) and correcta > UMBRAL_LONGITUD * (sum(otras) / len(otras))


def avisos_test(test: TestLeccion) -> list[str]:
    avisos = []
    for i, p in enumerate(test.preguntas, start=1):
        if correcta_destaca_por_longitud(p):
            avisos.append(
                f"Pregunta {i}: la opción correcta es bastante más larga que las demás "
                "y puede dar la respuesta"
            )
    return avisos
