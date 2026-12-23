"""Registro de cada llamada a un modelo y el informe de coste y tiempo de un curso.

Cada llamada se apunta como una línea en llamadas.jsonl dentro de la carpeta del curso.
Así, si el proceso se corta a medias, no se pierde lo ya gastado. El informe.json se
construye a partir de ese archivo.
"""

from __future__ import annotations

import json
import threading
import time
import uuid
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError

from minicursos.archivos import escribir_atomico
from minicursos.precios import TablaPrecios, Uso
from minicursos.trazas import Trazas

Operacion = Literal["texto", "imagen", "voz", "video"]


ARCHIVO = "llamadas.jsonl"
INFORME_GENERACION = "informe_generacion.json"


class PresupuestoAgotado(RuntimeError):
    """Se ha llegado al tope de gasto. Prefiero parar a descubrirlo en la factura."""


class LlamadaModelo(BaseModel):
    momento: datetime  # cuándo terminó
    # Agrupa las llamadas de una misma orden: la generación, una regeneración de la app...
    ejecucion: str = ""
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

    @property
    def inicio(self) -> datetime:
        return self.momento - timedelta(seconds=self.latencia_s)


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
    def __init__(
        self,
        carpeta: Path,
        precios: TablaPrecios,
        secretos: list[str] | None = None,
        tope_eur: float | None = None,
        trazas: Trazas | None = None,
    ):
        self.carpeta = Path(carpeta)
        self.carpeta.mkdir(parents=True, exist_ok=True)
        self.ruta = self.carpeta / ARCHIVO
        self.precios = precios
        self.secretos = secretos or []
        # Al generar en paralelo varios hilos apuntan a la vez en el mismo archivo
        self._cerrojo = threading.Lock()
        self.ejecucion = uuid.uuid4().hex[:8]
        self.tope_eur = tope_eur
        # El tope es del curso, no de esta ejecución: cuenta lo que ya se gastó en él
        self.gastado_eur = sum(x.coste_eur for x in self.leer())
        self.trazas = trazas or Trazas()

    @contextmanager
    def seguir(self, nombre: str) -> Iterator[None]:
        """Junta en una sola traza todas las llamadas que se hagan dentro."""
        self.trazas.empezar(nombre, self.ejecucion)
        try:
            yield
        except BaseException as e:
            self.trazas.terminar(type(e).__name__)
            raise
        self.trazas.terminar()

    def _comprobar_tope(self) -> None:
        if self.tope_eur is not None and self.gastado_eur >= self.tope_eur:
            raise PresupuestoAgotado(
                f"Este curso lleva gastados {self.gastado_eur:.4f} € y su tope es "
                f"{self.tope_eur:.4f} €. Lo generado hasta aquí está guardado. Para seguir, sube "
                "TOPE_GASTO_EUR en el .env y, si tienes la app abierta, ciérrala y vuelve a "
                "arrancarla."
            )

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
        self._comprobar_tope()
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
                ejecucion=self.ejecucion,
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
        with self._cerrojo:
            self.gastado_eur += llamada.coste_eur
            self._cerrar_ultima_linea()
            with self.ruta.open("a", encoding="utf-8") as f:
                f.write(llamada.model_dump_json() + "\n")
        self.trazas.llamada(llamada)

    def _cerrar_ultima_linea(self) -> None:
        """Un corte puede dejar la última línea sin terminar, y la siguiente llamada se
        pegaría a ella. Si estaba entera le pongo el salto; si no, la quito."""
        if not self.ruta.exists():
            return
        with self.ruta.open("rb+") as f:
            if not f.seek(0, 2):
                return
            f.seek(-1, 2)
            if f.read(1) == b"\n":
                return
            f.seek(0)
            contenido = f.read()
            inicio = contenido.rfind(b"\n") + 1
            try:
                LlamadaModelo.model_validate_json(contenido[inicio:])
            except ValidationError:
                f.truncate(inicio)
            else:
                f.write(b"\n")

    def leer(self) -> list[LlamadaModelo]:
        return leer_llamadas(self.carpeta)


def leer_llamadas(carpeta: Path) -> list[LlamadaModelo]:
    ruta = Path(carpeta) / ARCHIVO
    if not ruta.exists():
        return []
    # En bytes: una línea cortada en medio de una tilde ni siquiera es texto válido
    lineas = [x for x in ruta.read_bytes().split(b"\n") if x.strip()]
    llamadas = []
    for i, linea in enumerate(lineas):
        try:
            llamadas.append(LlamadaModelo.model_validate_json(linea))
        except ValidationError:
            # Un corte puede dejar la última línea a medias. En medio del archivo sería
            # otra cosa, y prefiero que se vea
            if i < len(lineas) - 1:
                raise
    return llamadas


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

    Los segundos son la suma de latencias de las llamadas, no el tiempo de reloj. Al
    generar en paralelo se solapan, así que el reloj es bastante menor que esta suma.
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


def guardar_informe(
    registro: Registro, datos_precios: dict, tiempo_reloj_s: float | None = None
) -> Path:
    """Escribe informe.json, que se rehace con cada cambio del curso.

    Con tiempo_reloj_s es el final de una generación completa: además se guarda una foto en
    informe_generacion.json. Las regeneraciones de la revisión van sumando en informe.json,
    y sin esa foto no se sabría lo que costó generar el curso.
    """
    informe = construir_informe(registro, datos_precios)
    if tiempo_reloj_s is not None:
        informe["tiempo_reloj_s"] = round(tiempo_reloj_s, 1)
    texto = json.dumps(informe, ensure_ascii=False, indent=2)
    if tiempo_reloj_s is not None:
        escribir_atomico(registro.carpeta / INFORME_GENERACION, texto)
    return escribir_atomico(registro.carpeta / "informe.json", texto)
