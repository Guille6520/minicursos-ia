"""Escritura de archivos sin dejarlos a medias.

curso.json y revision.json se reescriben enteros en cada cambio. Con write_text, un corte
a mitad (se cierra la app, se apaga el portátil) deja un JSON roto y se pierde el curso.
Aquí se escribe en un archivo aparte y se cambia por el bueno de una vez.
"""

from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path


class RutaFueraDelCurso(ValueError):
    pass


def escribir_atomico(ruta: Path, texto: str) -> Path:
    descriptor, temporal = tempfile.mkstemp(dir=ruta.parent, prefix=f".{ruta.name}.", suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as f:
            f.write(texto)
        for intento in range(5):
            try:
                os.replace(temporal, ruta)
                break
            except PermissionError:
                # En Windows falla si otro proceso (la app, el antivirus) lo tiene abierto
                if intento == 4:
                    raise
                time.sleep(0.05 * (intento + 1))
    except BaseException:
        Path(temporal).unlink(missing_ok=True)
        raise
    return ruta


def dentro_del_curso(carpeta: Path, relativa: str) -> Path:
    """Resuelve una ruta de curso.json y comprueba que no se sale de la carpeta.

    Un curso.json de otra persona podría apuntar a "../../.env", y la exportación lo
    copiaría a la web como si fuera una imagen.
    """
    base = carpeta.resolve()
    ruta = (base / relativa).resolve()
    if not ruta.is_relative_to(base):
        raise RutaFueraDelCurso(f"La ruta {relativa!r} se sale de la carpeta del curso")
    return ruta
