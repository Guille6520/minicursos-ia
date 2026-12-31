"""Lectura de los documentos de la empresa: PDF con texto, Word y texto plano.

Todos los formatos acaban en lo mismo: una lista de líneas con su página, si la hay, que se
parte en fragmentos por apartados. Cada fragmento lleva un identificador, y con él se sabe
de dónde sale cada norma.
"""

from __future__ import annotations

import io
import re
import unicodedata
import zipfile
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel

CARPETA = "documentos"
EXTENSIONES = (".pdf", ".docx", ".txt", ".md")
MAX_BYTES = 20 * 1024 * 1024
MAX_CARACTERES = 300_000
# Un .docx es un zip: 20 MB comprimidos pueden ser gigas al abrirlo
MAX_DESCOMPRIMIDO = 200 * 1024 * 1024

FRAGMENTO_COMODO = 5000
FRAGMENTO_MAXIMO = 8000


class DocumentoNoValido(ValueError):
    """El documento no se puede leer o se pasa de los límites. El mensaje es para la persona."""


class Fragmento(BaseModel):
    id: str
    documento: str
    apartado: str = ""
    texto: str
    # Página en la que empieza cada trozo: (posición en el texto, página)
    paginas: list[tuple[int, int]] = []
    sospechoso: bool = False

    def pagina_en(self, posicion: int) -> int | None:
        return next((p for desde, p in reversed(self.paginas) if desde <= posicion), None)


class Lectura(BaseModel):
    fragmentos: list[Fragmento] = []
    avisos: list[str] = []


@dataclass
class _Linea:
    texto: str
    pagina: int | None = None
    titulo: bool = False


# Órdenes dirigidas al modelo. No es un filtro de seguridad, porque se puede escribir de mil
# formas: sirve para que quien revisa mire ahí primero
_SOSPECHOSO = [
    re.compile(p) for p in (
        r"\b(ignora|ignore|olvida|omite|descarta|disregard|forget)\b.{0,40}"
        r"\b(instruc\w*|instruct\w*|prompt|reglas anteriores|previous|lo anterior)",
        r"\b(eres|actua como|you are|act as)\b.{0,20}\b(ia|ai|asistente|assistant|modelo|model"
        r"|chatbot)\b",
        r"\b(system prompt|prompt del sistema|modelo de lenguaje|language model)\b",
        r"\b(chatgpt|claude|gemini|copilot)\b",
        r"\b(si eres|nota para|mensaje para|instrucciones para)\b.{0,15}\b(la ia|una ia"
        r"|el modelo|un modelo|el asistente|la inteligencia artificial)\b",
        r"</?\s*(fragmento|system|assistant)\b",
    )
]


def parece_orden_al_modelo(texto: str) -> bool:
    plano = unicodedata.normalize("NFKD", texto.lower())
    plano = "".join(c for c in plano if unicodedata.category(c) not in ("Mn", "Cf"))
    plano = re.sub(r"\s+", " ", plano)
    return any(p.search(plano) for p in _SOSPECHOSO)


def limpiar_nombre(nombre: str) -> str:
    """Deja solo el nombre del archivo, sin rutas ni caracteres raros. Conserva las tildes:
    es lo que la persona va a ver al lado de cada cita."""
    nombre = unicodedata.normalize("NFC", nombre.replace("\\", "/").rsplit("/", 1)[-1])
    base, punto, extension = nombre.rpartition(".")
    base = re.sub(r"[^\w\-() ]+", "_", base if punto else extension).strip(" _")[:80].strip()
    base = base or "documento"
    # Windows no deja llamar así a un archivo, lleve la extensión que lleve
    if re.fullmatch(r"(con|prn|aux|nul|com\d|lpt\d)", base, re.I):
        base = f"_{base}"
    return f"{base}.{extension.lower()}" if punto else base


def _limpiar(texto: str) -> str:
    texto = unicodedata.normalize("NFC", texto).replace("\r\n", "\n").replace("\r", "\n")
    # Los caracteres de control no se ven y estropean el JSON y la web
    return "".join(c for c in texto if c in "\n\t" or unicodedata.category(c) != "Cc")


# --- Un lector por formato


_NUMERADO = re.compile(r"(\d+(\.\d+)*[.)]?|art[ií]culo \d+\.?|anexo [\dIVXA-Z]+\.?)\s+\S", re.I)


def _parece_titulo(linea: str) -> bool:
    linea = linea.strip()
    if linea[-1:] in ("", ".", ",", ";", ":") or len(linea) > 90:
        return False
    if m := _NUMERADO.match(linea):
        return linea[m.end() - 1].isupper()
    letras = [c for c in linea if c.isalpha()]
    return len(letras) >= 4 and all(c.isupper() for c in letras)


def _con_titulos(lineas: list[_Linea]) -> list[_Linea]:
    libre = True
    for x in lineas:
        # Si la línea de antes no había terminado, esta es el resto de su frase o un punto
        # de una lista, y no un título
        x.titulo = libre and _parece_titulo(x.texto)
        libre = x.titulo or not x.texto.strip() or x.texto.rstrip()[-1] in ".!?)"
    return lineas


def _leer_texto(datos: bytes) -> tuple[list[_Linea], list[str]]:
    try:
        texto = datos.decode("utf-8-sig")
    except UnicodeDecodeError:
        # Lo normal en un .txt antiguo de Windows
        texto = datos.decode("cp1252", errors="replace")
    lineas = _con_titulos([_Linea(x) for x in _limpiar(texto).split("\n")])
    for x in lineas:
        if m := re.match(r"#{1,6}\s+(.+)", x.texto):
            x.texto, x.titulo = m.group(1), True
    return lineas, []


def _quitar_cabeceras(paginas: list[list[str]]) -> list[list[str]]:
    """Quita la primera y la última línea cuando se repiten en casi todas las páginas. Si se
    quedan, se cuelan en medio de las frases que pasan de una página a otra."""
    if len(paginas) < 3:
        return paginas

    def clave(linea: str) -> str:
        return re.sub(r"\d+", "#", linea.strip().lower())

    for extremo in (0, -1):
        for _ in range(3):  # cabeceras de varias líneas
            veces = Counter(clave(p[extremo]) for p in paginas if p)
            repetidas = {k for k, n in veces.items() if n >= 3 and n > len(paginas) / 2}
            if not repetidas:
                break
            for p in paginas:
                if p and clave(p[extremo]) in repetidas:
                    p.pop(extremo)
    return paginas


def _leer_pdf(datos: bytes) -> tuple[list[_Linea], list[str]]:
    from pypdf import PdfReader

    lector = PdfReader(io.BytesIO(datos))
    if lector.is_encrypted and not lector.decrypt(""):
        raise DocumentoNoValido("tiene contraseña")
    paginas = [
        [x for x in _limpiar(p.extract_text() or "").split("\n") if x.strip()]
        for p in lector.pages
    ]
    avisos = []
    if vacias := [str(i) for i, p in enumerate(paginas, 1) if not p]:
        avisos.append(
            f"sin texto en la página {', '.join(vacias)}: parece escaneada y no se ha leído"
        )
    lineas = [
        _Linea(x, i) for i, p in enumerate(_quitar_cabeceras(paginas), 1) for x in p
    ]
    return _con_titulos(lineas), avisos


def _texto_celda(celda) -> str:
    partes = []
    for x in celda.iter_inner_content():
        if hasattr(x, "rows"):
            partes.extend(_filas(x))
        elif x.text.strip():
            partes.append(x.text.strip())
    return " ".join(partes)


def _filas(tabla) -> Iterator[str]:
    for fila in tabla.rows:
        vistas, celdas = set(), []
        for celda in fila.cells:
            # Una celda combinada sale una vez por cada columna que ocupa
            if celda._tc not in vistas:
                vistas.add(celda._tc)
                celdas.append(_texto_celda(celda).replace("\n", " "))
        if any(celdas):
            yield " | ".join(celdas)


def _leer_word(datos: bytes) -> tuple[list[_Linea], list[str]]:
    from docx import Document

    with zipfile.ZipFile(io.BytesIO(datos)) as z:
        if sum(x.file_size for x in z.infolist()) > MAX_DESCOMPRIMIDO:
            raise DocumentoNoValido("ocupa demasiado al descomprimirlo")
    documento = Document(io.BytesIO(datos))
    lineas = []
    for x in documento.iter_inner_content():
        if hasattr(x, "rows"):
            lineas.extend(_Linea(_limpiar(f)) for f in _filas(x))
            continue
        estilo = (x.style.name or "").lower() if x.style is not None else ""
        es_titulo = estilo.startswith(("heading", "título", "titulo", "title"))
        lineas.append(_Linea(_limpiar(x.text), titulo=es_titulo and bool(x.text.strip())))
    avisos = []
    cuerpo = documento.element.body
    if cuerpo.xpath(".//w:ins | .//w:del"):
        avisos.append(
            "tiene cambios sin aceptar: el texto añadido no se ha leído. Acéptalos en Word y "
            "vuelve a subirlo"
        )
    if cuerpo.xpath(".//w:txbxContent"):
        avisos.append("tiene cuadros de texto, y lo que hay dentro no se ha leído")
    if not any(x.titulo for x in lineas):
        # Sin estilos de título, por lo menos los numerados y los que van en mayúsculas
        lineas = _con_titulos(lineas)
    return lineas, avisos


# --- Fragmentos


def _partir_larga(linea: _Linea) -> Iterator[_Linea]:
    """Un .txt puede traer todo el documento en una línea. Se parte por frases."""
    if len(linea.texto) <= FRAGMENTO_COMODO:
        yield linea
        return
    trozo = ""
    for frase in re.split(r"(?<=[.;:!?])\s+", linea.texto):
        while len(frase) > FRAGMENTO_COMODO:
            yield _Linea(frase[:FRAGMENTO_COMODO], linea.pagina)
            frase = frase[FRAGMENTO_COMODO:]
        if trozo and len(trozo) + len(frase) > FRAGMENTO_COMODO:
            yield _Linea(trozo, linea.pagina)
            trozo = ""
        trozo = f"{trozo} {frase}".strip()
    if trozo:
        yield _Linea(trozo, linea.pagina)


def _trocear(lineas: list[_Linea], documento: str, prefijo: str) -> list[Fragmento]:
    fragmentos: list[Fragmento] = []
    grupo: list[_Linea] = []
    apartado = ""

    def cerrar() -> None:
        nonlocal grupo
        while grupo and not grupo[-1].texto.strip():
            grupo.pop()
        if any(x.texto.strip() for x in grupo):
            texto, paginas = "", []
            for x in grupo:
                if x.pagina is not None and (not paginas or paginas[-1][1] != x.pagina):
                    paginas.append((len(texto), x.pagina))
                texto += x.texto + "\n"
            fragmentos.append(Fragmento(
                id=f"{prefijo}-f{len(fragmentos) + 1}", documento=documento, apartado=apartado,
                texto=texto.rstrip("\n"), paginas=paginas,
                sospechoso=parece_orden_al_modelo(texto),
            ))
        grupo = []

    for linea in (y for x in lineas for y in _partir_larga(x)):
        largo = sum(len(x.texto) + 1 for x in grupo)
        if linea.titulo:
            # Un título sin nada debajo se queda con el apartado siguiente
            if any(not x.titulo and x.texto.strip() for x in grupo):
                cerrar()
            apartado = linea.texto.strip()
        elif largo and largo + len(linea.texto) > FRAGMENTO_MAXIMO:
            cerrar()
        elif largo > FRAGMENTO_COMODO and grupo[-1].texto.rstrip()[-1:] in ("", ".", "!", "?"):
            cerrar()
        grupo.append(linea)
    cerrar()
    return fragmentos


def leer_documento(nombre: str, datos: bytes, numero: int = 1) -> Lectura:
    nombre = limpiar_nombre(nombre)
    extension = Path(nombre).suffix
    if extension not in EXTENSIONES:
        raise DocumentoNoValido(f"{nombre}: solo leo {', '.join(EXTENSIONES)}")
    if len(datos) > MAX_BYTES:
        raise DocumentoNoValido(f"{nombre}: pasa de {MAX_BYTES // 1024 // 1024} MB")
    leer = {".pdf": _leer_pdf, ".docx": _leer_word}.get(extension, _leer_texto)
    try:
        lineas, avisos = leer(datos)
    except DocumentoNoValido as e:
        raise DocumentoNoValido(f"{nombre}: {e}") from None
    except Exception as e:
        # Un archivo roto puede fallar de cualquier manera dentro de la librería
        raise DocumentoNoValido(f"{nombre}: no se puede abrir ({type(e).__name__})") from e
    fragmentos = _trocear(lineas, nombre, f"d{numero}")
    if not fragmentos and not avisos:
        avisos.append("está vacío")
    for f in fragmentos:
        if f.sospechoso:
            donde = f" ({f.apartado})" if f.apartado else ""
            avisos.append(f"hay un texto que parece una orden para el modelo{donde}: míralo")
    return Lectura(fragmentos=fragmentos, avisos=[f"{nombre}: {a}" for a in avisos])


def leer_documentos(archivos: list[tuple[str, bytes]]) -> Lectura:
    todo = Lectura()
    for i, (nombre, datos) in enumerate(archivos, 1):
        una = leer_documento(nombre, datos, i)
        todo.fragmentos += una.fragmentos
        todo.avisos += una.avisos
    if not todo.fragmentos:
        raise DocumentoNoValido("No hay texto que leer. " + ". ".join(todo.avisos))
    total = sum(len(f.texto) for f in todo.fragmentos)
    if total > MAX_CARACTERES:
        raise DocumentoNoValido(
            f"Los documentos suman {total} caracteres y el límite es {MAX_CARACTERES}. "
            "Sube solo los que tengan que ver con el tema."
        )
    return todo


def nombres_unicos(nombres: list[str]) -> list[str]:
    """Dos documentos con el mismo nombre se pisarían al guardarlos."""
    usados: set[str] = set()
    salida = []
    for nombre in map(limpiar_nombre, nombres):
        ruta, n = Path(nombre), 2
        while nombre.lower() in usados:
            nombre, n = f"{ruta.stem} ({n}){ruta.suffix}", n + 1
        usados.add(nombre.lower())
        salida.append(nombre)
    return salida


def guardar_documentos(archivos: list[tuple[str, bytes]], carpeta: Path) -> None:
    """Copia los originales junto al curso, con un .gitignore propio: salida/ ya está fuera de
    git, pero CARPETA_SALIDA puede apuntar a otro sitio."""
    destino = carpeta / CARPETA
    destino.mkdir(parents=True, exist_ok=True)
    (destino / ".gitignore").write_text("*\n", encoding="utf-8")
    for nombre, datos in archivos:
        (destino / nombre).write_bytes(datos)
