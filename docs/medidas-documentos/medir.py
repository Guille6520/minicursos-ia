"""Mide si los documentos de una empresa sirven para algo: tres cursos con ellos y tres sin
ellos, solo el texto, con el mismo tema y público. Gasta API salvo con --simulado.

Las normas correctas y los objetivos estaban escritos antes de la primera ejecución
(normas-correctas.json y docs/especificacion-documentos.md).
"""

from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from minicursos.citas import localizar
from minicursos.config import cargar_ajustes, cargar_precios
from minicursos.esquemas import Curso
from minicursos.generacion.contraste import contrastar_lo_que_falte
from minicursos.generacion.curso import cargar_curso, generar_texto_curso
from minicursos.generacion.normas import extraer_normas, preparar_lista
from minicursos.generacion.prueba_test import probar_tests_curso
from minicursos.normas import ListaNormas, cargar_normas
from minicursos.precios import TablaPrecios
from minicursos.proveedores.fabrica import crear_revisor, crear_texto
from minicursos.registro import Registro, guardar_informe

AQUI = Path(__file__).parent
EMPRESA = AQUI.parents[1] / "ejemplos" / "empresa-inventada"
VERDAD = json.loads((EMPRESA / "normas-correctas.json").read_text(encoding="utf-8"))
# Por curso. Seis cursos no pueden pasar mucho de 0,18 euros
TOPE_EUR = 0.03


def generar(nombre: str, destino: Path, simulado: bool) -> str:
    carpeta = destino / nombre
    ajustes = cargar_ajustes()
    precios = cargar_precios()
    registro = Registro(carpeta, TablaPrecios(precios), ajustes.secretos(), TOPE_EUR)
    texto, texto_test = crear_texto(ajustes, simulado)
    revisor = crear_revisor(ajustes, simulado)
    tema, publico = VERDAD["tema"], VERDAD["publico"]
    inicio = time.perf_counter()
    try:
        normas = []
        if nombre.startswith("con"):
            archivos = [
                (x.name, x.read_bytes()) for x in sorted((EMPRESA / "documentos").iterdir())
            ]
            lista = preparar_lista(tema, publico, archivos, carpeta)
            # Nadie corrige la lista: mido lo que sale sin ayuda
            normas = extraer_normas(lista, carpeta, registro, texto).utilizables
        curso = generar_texto_curso(
            tema, publico, carpeta, registro, texto, texto_test,
            Curso(tema=tema, publico=publico, normas=normas),
        )
        contrastar_lo_que_falte(curso, carpeta, registro, revisor)
        probar_tests_curso(curso, carpeta, registro, revisor)
        return "ok"
    except Exception as e:  # noqa: BLE001 - un curso que falla no para a los demás
        return f"{type(e).__name__}: {e}"[:300]
    finally:
        guardar_informe(registro, precios, time.perf_counter() - inicio)


def medir_lista(lista: ListaNormas) -> dict:
    encontradas = {
        v["id"]: [n.id for n in lista.normas if localizar(v["clave"], n.cita)]
        for v in VERDAD["normas"]
    }
    sin_cita = [d for d in lista.descartadas if "no está en el documento" in d.motivo]
    propuestas = len(lista.normas) + len(lista.descartadas)
    a, b = (
        {n.id for n in lista.normas if localizar(x, n.cita)} for x in VERDAD["contradiccion"]
    )
    choques = [set(c.normas) for c in lista.contradicciones]
    buenos = [c for c in choques if c & a and c & b]
    return {
        "normas_encontradas": sum(map(bool, encontradas.values())),
        "normas_perdidas": [k for k, v in encontradas.items() if not v],
        "propuestas": propuestas,
        "citas_que_existen": propuestas - len(sin_cita),
        "descartadas": [f"{d.que} | {d.motivo}" for d in lista.descartadas],
        "contradiccion_avisada": bool(buenos),
        "contradicciones_falsas": len(choques) - len(buenos),
        "retenidas": [n.que for n in lista.normas if n.retenida],
    }


def medir_curso(carpeta: Path) -> dict:
    curso = cargar_curso(carpeta)
    informe = json.loads((carpeta / "informe.json").read_text(encoding="utf-8"))
    buenas = [p.correcta for t in curso.tests for p in t.preguntas]
    sin = [r for t in curso.tests for r in curso.prueba_test(t.numero).sin_leccion]
    con = [r for t in curso.tests for r in curso.prueba_test(t.numero).con_leccion]
    datos = {
        "preguntas": len(buenas),
        "aciertos_sin_leccion": sum(a == b for a, b in zip(buenas, sin, strict=True)),
        "aciertos_con_leccion": sum(a == b for a, b in zip(buenas, con, strict=True)),
        "coste_eur": informe["total"]["coste_eur"],
        "llamadas": informe["total"]["llamadas"],
        "llamadas_con_error": informe["total"]["errores"],
        "segundos_reloj": informe["tiempo_reloj_s"],
    }
    if curso.normas:
        usadas = {i for x in curso.lecciones for i in x.normas}
        datos |= medir_lista(cargar_normas(carpeta)) | {
            "normas_en_las_lecciones": f"{len(usadas)} de {len(curso.normas)}",
            "preguntas_con_norma": sum(
                bool(p.norma) for t in curso.tests for p in t.preguntas
            ),
            "sin_cubrir": curso.temario.sin_cubrir,
            "desacuerdos": sum(len(c.desacuerdos) for c in curso.contrastes),
        }
    return datos


def main() -> None:
    simulado = "--simulado" in sys.argv
    destino = Path("salida/medir-documentos-simulado") if simulado else AQUI
    nombres = [f"{x}-{i}" for x in ("con", "sin") for i in (1, 2, 3)]
    if any((destino / n).exists() for n in nombres):
        sys.exit("Ya hay medidas: no las piso. Bórralas o muévelas para repetir.")
    with ThreadPoolExecutor(6) as hilos:
        estados = list(hilos.map(lambda n: generar(n, destino, simulado), nombres))
    resultado = {}
    for nombre, estado in zip(nombres, estados, strict=True):
        bien = estado == "ok"
        resultado[nombre] = medir_curso(destino / nombre) if bien else {"fallo": estado}
    texto = json.dumps(resultado, ensure_ascii=False, indent=2)
    (destino / "resultado.json").write_text(texto + "\n", encoding="utf-8", newline="\n")
    print(texto)


if __name__ == "__main__":
    main()
