"""Rehace solo los tests de los tres cursos con documentos, sobre las mismas lecciones, para
ver si el prompt nuevo los hace menos adivinables. El objetivo es el de antes: 7 de 15 o
menos sin leer la lección y 14 o más con ella. Gasta API salvo con --simulado.
"""

from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from minicursos.config import cargar_ajustes, cargar_precios
from minicursos.generacion.curso import cargar_curso, generar_test, guardar_curso
from minicursos.generacion.prueba_test import probar_tests_curso
from minicursos.precios import TablaPrecios
from minicursos.proveedores.fabrica import crear_revisor, crear_texto
from minicursos.registro import Registro, guardar_informe

AQUI = Path(__file__).parent
TOPE_EUR = 0.02


def rehacer(nombre: str, destino: Path, simulado: bool) -> dict:
    ajustes, precios = cargar_ajustes(), cargar_precios()
    carpeta = destino / nombre
    registro = Registro(carpeta, TablaPrecios(precios), ajustes.secretos(), TOPE_EUR)
    curso = cargar_curso(AQUI / nombre)
    curso.tests, curso.pruebas_test = [], []
    try:
        for x in curso.lecciones:
            curso.tests.append(generar_test(curso, x, registro, crear_texto(ajustes, simulado)[1]))
            guardar_curso(curso, carpeta)
        probar_tests_curso(curso, carpeta, registro, crear_revisor(ajustes, simulado))
    except Exception as e:  # noqa: BLE001 - uno que falla no para a los demás
        return {"fallo": f"{type(e).__name__}: {e}"[:300]}
    finally:
        guardar_informe(registro, precios)
    datos = {"aciertos_sin_leccion": 0, "aciertos_con_leccion": 0}
    for t in curso.tests:
        prueba = curso.prueba_test(t.numero)
        for p, sin, con in zip(t.preguntas, prueba.sin_leccion, prueba.con_leccion, strict=True):
            datos["aciertos_sin_leccion"] += p.correcta == sin
            datos["aciertos_con_leccion"] += p.correcta == con
    return datos | {
        "preguntas_con_norma": sum(bool(p.norma) for t in curso.tests for p in t.preguntas),
        "coste_eur": round(registro.gastado_eur, 6),
    }


def main() -> None:
    simulado = "--simulado" in sys.argv
    destino = Path("salida/rehacer-tests-simulado") if simulado else AQUI / "tests-rehechos"
    if destino.exists():
        sys.exit("Ya hay medidas: no las piso.")
    nombres = ["con-1", "con-2", "con-3"]
    with ThreadPoolExecutor(3) as hilos:
        hechos = hilos.map(lambda n: rehacer(n, destino, simulado), nombres)
        resultado = dict(zip(nombres, hechos, strict=True))
    texto = json.dumps(resultado, ensure_ascii=False, indent=2)
    (destino / "resultado.json").write_text(texto + "\n", encoding="utf-8", newline="\n")
    print(texto)


if __name__ == "__main__":
    main()
