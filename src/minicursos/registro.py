"""Registro de cada llamada a un modelo y el informe de coste y tiempo de un curso.

Cada llamada se apunta como una línea en llamadas.jsonl dentro de la carpeta del curso.
Así, si el proceso se corta a medias, no se pierde lo ya gastado. El informe.json se
construye a partir de ese archivo.
"""

from __future__ import annotations

import json
import threading
import time
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from minicursos.precios import TablaPrecios, Uso

Operacion = Literal["texto", "imagen", "voz", "video"]


class LlamadaModelo(BaseModel):
    momento: datetime
    pieza: str
    operacion: Operacion
    proveedor: str
    modelo: str
    intento: int = 1
    tokens_entrada: int = 0
    tokens_salida: int = 0
    caracteres: int = 0
    neuronas: float | None = None
    latencia_s: float
    coste_usd: float
    coste_eur: float
    error: str | None = None


class Medicion:
    """Lo que el código de generación rellena mientras dura la llamada."""

    def __init__(self) -> None:
        self.uso = Uso()


def tachar_secretos(texto: str, secretos: list[str]) -> str:
    for s in secretos:
        # Una clave muy corta no es una clave real y tacharla rompería el mensaje
        if s and len(s) >= 8:
            texto = texto.replace(s, "***")
    return texto


class Registro:
    def __init__(self, carpeta: Path, precios: TablaPrecios, secretos: list[str] | None = None):
        self.carpeta = Path(carpeta)
        self.carpeta.mkdir(parents=True, exist_ok=True)
        self.ruta = self.carpeta / "llamadas.jsonl"
        self.precios = precios
        self.secretos = secretos or []
        # Al generar en paralelo varios hilos apuntan a la vez en el mismo archivo
        self._cerrojo = threading.Lock()

    @contextmanager
    def medir(
        self,
        pieza: str,
        operacion: Operacion,
        proveedor: str,
        modelo: str,
        intento: int = 1,
    ) -> Iterator[Medicion]:
        """Cronometra la llamada y la apunta, tanto si sale bien como si falla.

        Si falla, el error se registra (sin claves) y la excepción sigue su camino.
        """
        # Si el modelo no tiene precio, mejor saberlo antes de gastar en la llamada
        self.precios.calcular(proveedor, modelo, Uso())
        medicion = Medicion()
        inicio = time.perf_counter()
        error = None
        try:
            yield medicion
        except Exception as e:
            error = tachar_secretos(f"{type(e).__name__}: {e}", self.secretos)
            raise
        finally:
            latencia = time.perf_counter() - inicio
            coste = self.precios.calcular(proveedor, modelo, medicion.uso)
            llamada = LlamadaModelo(
                momento=datetime.now(UTC),
                pieza=pieza,
                operacion=operacion,
                proveedor=proveedor,
                modelo=modelo,
                intento=intento,
                tokens_entrada=medicion.uso.tokens_entrada,
                tokens_salida=medicion.uso.tokens_salida,
                caracteres=medicion.uso.caracteres,
                neuronas=coste.neuronas,
                latencia_s=round(latencia, 3),
                coste_usd=coste.usd,
                coste_eur=coste.eur,
                error=error,
            )
            self._apuntar(llamada)

    def _apuntar(self, llamada: LlamadaModelo) -> None:
        with self._cerrojo, self.ruta.open("a", encoding="utf-8") as f:
            f.write(llamada.model_dump_json() + "\n")

    def leer(self) -> list[LlamadaModelo]:
        if not self.ruta.exists():
            return []
        with self.ruta.open(encoding="utf-8") as f:
            return [LlamadaModelo.model_validate_json(linea) for linea in f if linea.strip()]


def _sumar(llamadas: list[LlamadaModelo]) -> dict:
    return {
        "llamadas": len(llamadas),
        "errores": sum(1 for x in llamadas if x.error),
        "tokens_entrada": sum(x.tokens_entrada for x in llamadas),
        "tokens_salida": sum(x.tokens_salida for x in llamadas),
        "caracteres": sum(x.caracteres for x in llamadas),
        "neuronas": round(sum(x.neuronas or 0 for x in llamadas), 2),
        "segundos": round(sum(x.latencia_s for x in llamadas), 3),
        "coste_usd": round(sum(x.coste_usd for x in llamadas), 6),
        "coste_eur": round(sum(x.coste_eur for x in llamadas), 6),
    }


def construir_informe(registro: Registro, datos_precios: dict) -> dict:
    """Agrupa las llamadas por pieza y por operación y añade el total del curso.

    Los segundos son la suma de latencias de las llamadas, no el tiempo de reloj del
    curso entero; si algún día genero en paralelo, el reloj será menor que esta suma.
    """
    llamadas = registro.leer()
    por_pieza: dict[str, list[LlamadaModelo]] = defaultdict(list)
    por_operacion: dict[str, list[LlamadaModelo]] = defaultdict(list)
    for x in llamadas:
        por_pieza[x.pieza].append(x)
        por_operacion[x.operacion].append(x)

    neuronas = sum(x.neuronas or 0 for x in llamadas)
    gratis = datos_precios["cloudflare"]["neuronas_gratis_dia"]
    cambio = datos_precios["cambio"]

    return {
        "generado": datetime.now(UTC).isoformat(timespec="seconds"),
        "cambio_usd_por_eur": cambio["usd_por_eur"],
        "fuente_cambio": f'{cambio["fuente"]} ({cambio["fecha"]})',
        "total": _sumar(llamadas),
        "por_operacion": {k: _sumar(v) for k, v in sorted(por_operacion.items())},
        "por_pieza": {k: _sumar(v) for k, v in sorted(por_pieza.items())},
        "nota_cloudflare": (
            f"Coste a precio de lista. Se gastaron {neuronas:.0f} neuronas; las primeras "
            f"{gratis} de cada día son gratis, así que el coste real puede ser menor."
        ),
    }


def guardar_informe(registro: Registro, datos_precios: dict) -> Path:
    informe = construir_informe(registro, datos_precios)
    ruta = registro.carpeta / "informe.json"
    ruta.write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding="utf-8")
    return ruta
