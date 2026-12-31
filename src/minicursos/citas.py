"""Comprobar que una cita está de verdad en el documento, sin preguntárselo a un modelo.

Solo igualo lo que cambia al sacar el texto de un PDF o de un Word: espacios, guiones de
final de línea, comillas y ligaduras. Después exijo que coincida todo. Una comparación
aproximada daría por buena "a 3 metros" cuando el original dice "a 2 metros".
"""

from __future__ import annotations

import re
import unicodedata

_COMILLAS_DOBLES = "“”„«»″"
_COMILLAS_SIMPLES = "‘’‚´`′"
_GUIONES = "‐‑‒–—−"

_NUMERO = re.compile(r"\d+(?:[.,]\d+)*")
_MILES = re.compile(r"\d{1,3}(?:\.\d{3})+")
_EN_LETRA = {
    "dos": "2", "tres": "3", "cuatro": "4", "cinco": "5", "seis": "6", "siete": "7",
    "ocho": "8", "nueve": "9", "diez": "10", "once": "11", "doce": "12", "trece": "13",
    "catorce": "14", "quince": "15", "veinte": "20", "treinta": "30", "cuarenta": "40",
    "cincuenta": "50", "sesenta": "60", "setenta": "70", "ochenta": "80", "noventa": "90",
    "cien": "100", "mil": "1000", "dieciséis": "16", "diecisiete": "17", "dieciocho": "18",
    "diecinueve": "19", "veintiuno": "21", "veintiún": "21", "veintidós": "22",
    "veintitrés": "23", "veinticuatro": "24", "veinticinco": "25", "veintiséis": "26",
    "veintisiete": "27", "veintiocho": "28", "veintinueve": "29",
}
_DECENAS = "treinta|cuarenta|cincuenta|sesenta|setenta|ochenta|noventa"
_UNIDADES = "uno|un|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve"
_COMPUESTO = re.compile(rf"\b({_DECENAS}) y ({_UNIDADES})\b")
# "Una persona" no es una cifra que haya que comprobar, pero si la norma dice 1 y el
# documento dice "un", están diciendo lo mismo
_UNO = {"un": "1", "uno": "1", "una": "1"}

_MATIZ_ANTES = re.compile(r"\b(no|nunca|ning[uú]n\w*|ni|sin|salvo|excepto|prohibid\w+)\b", re.I)
_MATIZ_DESPUES = re.compile(r"\b(salvo|excepto|a menos que|si no)\b", re.I)


def _equivalente(c: str) -> str:
    if c in _COMILLAS_DOBLES:
        return '"'
    if c in _COMILLAS_SIMPLES:
        return "'"
    if c in _GUIONES:
        return "-"
    categoria = unicodedata.category(c)
    if categoria == "Cf":  # guion opcional, espacios de ancho cero
        return ""
    if categoria == "No":  # que 10² no se convierta en 102
        return c
    return unicodedata.normalize("NFKC", c)


def igualar(texto: str, unir_guion: bool = True) -> tuple[str, list[int]]:
    """El texto igualado y, para cada letra, su posición en el original.

    Un guion a final de línea puede ser de partir la palabra (carre-tilla) o suyo
    (teórico-práctico). No hay forma de saberlo, así que quien compara prueba los dos.
    """
    salida: list[str] = []
    origen: list[int] = []
    i = 0
    while i < len(texto):
        nuevo = _equivalente(texto[i])
        if nuevo == "-" and (salto := re.compile(r"[ \t]*\r?\n\s*").match(texto, i + 1)):
            fin = salto.end()
            entre_letras = (
                salida and salida[-1].isalpha() and fin < len(texto) and texto[fin].isalpha()
            )
            if entre_letras:
                if not unir_guion:
                    salida.append("-")
                    origen.append(i)
                i = fin
                continue
        for c in nuevo:
            if c.isspace():
                if not salida or salida[-1] == " ":
                    continue
                c = " "
            salida.append(c)
            origen.append(i)
        i += 1
    if salida and salida[-1] == " ":
        salida.pop()
        origen.pop()
    return "".join(salida), origen


def _cortada(texto: str, inicio: int, fin: int) -> bool:
    """Si la cita empieza o acaba en medio de una palabra o de un número. "5 metros" está
    dentro de "15 metros" y de "1,5 metros", y no es lo mismo."""
    if inicio and texto[inicio].isalnum():
        if texto[inicio - 1].isalnum():
            return True
        if texto[inicio].isdigit() and re.search(r"\d[.,]$", texto[:inicio]):
            return True
    if fin < len(texto) and texto[fin - 1].isalnum():
        if texto[fin].isalnum():
            return True
        if texto[fin - 1].isdigit() and re.match(r"[.,]\d", texto[fin:]):
            return True
    return False


def localizar(cita: str, texto: str) -> tuple[int, int] | None:
    """Dónde está la cita en el texto original (inicio y fin), o None si no está."""
    cita = unicodedata.normalize("NFC", cita)
    for unir in (True, False):
        buscada = igualar(cita, unir)[0].strip()
        # El modelo a veces devuelve la cita entre comillas
        if len(buscada) > 2 and buscada[0] == buscada[-1] == '"':
            buscada = buscada[1:-1].strip()
        if not buscada:
            return None
        donde, origen = igualar(texto, unir)
        desde = donde.find(buscada)
        while desde != -1:
            hasta = desde + len(buscada)
            if not _cortada(donde, desde, hasta):
                return origen[desde], origen[hasta - 1] + 1
            desde = donde.find(buscada, desde + 1)
    return None


def _canonica(numero: str) -> str:
    """1.500 y 1500 son lo mismo, y también 2,5 y 2.5."""
    if "," in numero:
        entero, _, decimales = numero.rpartition(",")
        entero, decimales = re.sub(r"[.,]", "", entero), decimales.replace(".", "").rstrip("0")
        return f"{entero}.{decimales}" if decimales else entero
    return numero.replace(".", "") if _MILES.fullmatch(numero) else numero


def cifras(texto: str, con_uno: bool = False) -> set[str]:
    letras = _EN_LETRA | _UNO

    def sumar(m: re.Match) -> str:
        return str(int(letras[m.group(1)]) + int(letras[m.group(2)]))

    # Primero "noventa y cinco", para no leer un 90 y un 5
    texto = _COMPUESTO.sub(sumar, texto.lower())
    encontradas = {_canonica(x) for x in _NUMERO.findall(texto)}
    letras = letras if con_uno else _EN_LETRA
    return encontradas | {
        letras[p] for p in re.findall(r"[^\W\d_]+", texto) if p in letras
    }


def cifras_que_faltan(norma: str, cita: str) -> list[str]:
    """Las cifras de la norma que no salen en su cita."""
    return sorted(cifras(norma) - cifras(cita, con_uno=True))


def matiz_fuera(texto: str, inicio: int, fin: int) -> str | None:
    """Una cita puede ser literal y decir lo contrario: "se puede cruzar" está dentro de
    "no se puede cruzar". Busco en el resto de la frase lo que le da la vuelta."""
    antes = re.split(r"[.;:!?]\s", texto[:inicio])[-1]
    despues = re.split(r"[.;:!?](?:\s|$)", texto[fin:])[0] if texto[fin - 1] not in ".;:!?" else ""
    m = _MATIZ_ANTES.search(antes) or _MATIZ_DESPUES.search(despues)
    return m.group(0) if m else None
