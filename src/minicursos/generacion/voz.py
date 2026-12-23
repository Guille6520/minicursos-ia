"""Narración de las lecciones: un MP3 por diapositiva y otro con la lección entera.

Genero el audio por diapositiva y no de la lección de golpe porque así sé exactamente
cuánto dura cada una, que es lo que necesita el vídeo para cambiar de diapositiva en
el momento justo. No hace falta adivinarlo a partir de subtítulos.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from minicursos.audio import duracion_mp3, es_formato_esperado, unir_mp3
from minicursos.diapositivas import diapositivas
from minicursos.esquemas import AudioLeccion, Curso, Pista
from minicursos.generacion.curso import guardar_curso
from minicursos.proveedores.base import ProveedorVoz, llamar_registrando
from minicursos.registro import Registro

# Pausa entre diapositivas en la narración completa: da respiro al cambiar de tema
PAUSA_S = 0.6


# Edge lee unos 15 caracteres por segundo. Si un audio sale a más de 30, es que el
# servicio lo ha devuelto cortado (la librería avisa de que eso puede pasar)
MAX_CARACTERES_POR_SEGUNDO = 30


class FormatoInesperado(ValueError):
    pass


class AudioCortado(ValueError):
    pass


def generar_voz_leccion(
    curso: Curso,
    numero: int,
    carpeta: Path,
    registro: Registro,
    voz: ProveedorVoz,
    hilos: int = 1,
) -> AudioLeccion:
    leccion = next(x for x in curso.lecciones if x.numero == numero)
    destino = carpeta / f"leccion_{numero}" / "audio"
    destino.mkdir(parents=True, exist_ok=True)

    def una_diapositiva(diapo) -> tuple[Pista, bytes]:
        r = llamar_registrando(
            registro, f"leccion_{numero}.voz", "voz", voz,
            lambda: voz.generar_voz(diapo.narracion),
        )
        if not es_formato_esperado(r.datos):
            # Si el proveedor cambia de formato, unir bytes daría un audio roto
            raise FormatoInesperado(
                f"{voz.proveedor} devolvió un audio con cabecera {r.datos[:4].hex()}"
            )
        duracion = duracion_mp3(r.datos)
        if len(diapo.narracion) / duracion > MAX_CARACTERES_POR_SEGUNDO:
            raise AudioCortado(
                f"Lección {numero}, diapositiva {diapo.indice}: {len(diapo.narracion)} "
                f"caracteres en {duracion:.1f} s; parece que el audio llegó cortado"
            )
        ruta = destino / f"diapo_{diapo.indice:02d}.mp3"
        ruta.write_bytes(r.datos)
        pista = Pista(
            diapositiva=diapo.indice,
            archivo=ruta.relative_to(carpeta).as_posix(),
            duracion_s=round(duracion, 3),
            frases=r.frases,
        )
        return pista, r.datos

    # Cada diapositiva es una petición independiente, así que pueden ir a la vez.
    # map devuelve los resultados en el orden de las diapositivas aunque acaben en otro
    with ThreadPoolExecutor(max_workers=hilos) as grupo:
        resultados = list(grupo.map(una_diapositiva, diapositivas(leccion, curso.temario)))
    pistas = [p for p, _ in resultados]
    datos_pistas = [d for _, d in resultados]

    completo = unir_mp3(datos_pistas, PAUSA_S)
    ruta_completa = carpeta / f"leccion_{numero}" / f"narracion_leccion_{numero}.mp3"
    ruta_completa.write_bytes(completo)

    return AudioLeccion(
        numero=numero,
        proveedor=voz.proveedor,
        voz=voz.modelo,
        pistas=pistas,
        pausa_s=PAUSA_S,
        archivo=ruta_completa.relative_to(carpeta).as_posix(),
        duracion_s=round(duracion_mp3(completo), 3),
    )


def generar_voz_curso(
    curso: Curso, carpeta: Path, registro: Registro, voz: ProveedorVoz
) -> Curso:
    # Sustituyo una a una en vez de vaciar la lista: si falla la segunda, las narraciones que
    # ya había siguen en el curso
    for leccion in curso.lecciones:
        nueva = generar_voz_leccion(curso, leccion.numero, carpeta, registro, voz)
        curso.audios = sorted(
            [a for a in curso.audios if a.numero != leccion.numero] + [nueva],
            key=lambda a: a.numero,
        )
        guardar_curso(curso, carpeta)
    return curso
