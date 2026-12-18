"""Utilidades de MP3 sin ffmpeg: medir duraciones, generar silencio y unir pistas.

Edge TTS y aura-2-es devuelven el mismo formato: MPEG-2 capa III, 24 kHz, 48 kbps, mono,
sin cabeceras ID3 ni Xing. Con ese formato un MP3 es solo una sucesión de tramas, así
que unir pistas es concatenar bytes, y el silencio se fabrica con tramas vacías.
"""

from __future__ import annotations

import io

from mutagen.mp3 import MP3

# Cabecera de trama: MPEG-2, capa III, sin CRC, 48 kbps, 24 kHz, sin relleno, mono
CABECERA_TRAMA = bytes.fromhex("fff364c4")
# 72 * 48000 / 24000 = 144 bytes por trama; cada trama son 576 muestras = 24 ms
BYTES_TRAMA = 144
SEGUNDOS_TRAMA = 576 / 24000

# Una trama con la información lateral a cero no lleva datos de audio: se oye silencio
TRAMA_SILENCIO = CABECERA_TRAMA + bytes(BYTES_TRAMA - len(CABECERA_TRAMA))


def silencio_mp3(segundos: float) -> bytes:
    tramas = max(1, round(segundos / SEGUNDOS_TRAMA))
    return TRAMA_SILENCIO * tramas


def duracion_mp3(datos: bytes) -> float:
    return float(MP3(io.BytesIO(datos)).info.length)


def es_formato_esperado(datos: bytes) -> bool:
    """Comprueba que el audio empieza por una trama con el formato que sé unir."""
    return datos[:4] == CABECERA_TRAMA


def unir_mp3(pistas: list[bytes], pausa_s: float = 0.0) -> bytes:
    pausa = silencio_mp3(pausa_s) if pausa_s > 0 else b""
    return pausa.join(pistas)
