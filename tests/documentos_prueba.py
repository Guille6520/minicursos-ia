"""Fabrica documentos pequeños para los tests, sin guardar binarios en el repo."""

import io

from docx import Document
from PIL import Image


def pdf(*paginas: list[str]) -> bytes:
    """PDF mínimo con texto, una lista de líneas por página. Una lista vacía deja la página
    sin texto, como si fuera escaneada."""
    objetos = ["<< /Type /Catalog /Pages 2 0 R >>", ""]
    objetos.append(
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    )
    hijos = []
    for lineas in paginas:
        escapadas = [x.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)") for x in lineas]
        texto = "\n".join(f"({x}) Tj T*" for x in escapadas)
        contenido = f"BT /F1 11 Tf 14 TL 50 780 Td\n{texto}\nET" if lineas else ""
        n = len(objetos) + 1
        hijos.append(f"{n} 0 R")
        objetos.append(
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {n + 1} 0 R >>"
        )
        largo = len(contenido.encode("cp1252"))
        objetos.append(f"<< /Length {largo} >>\nstream\n{contenido}\nendstream")
    objetos[1] = f"<< /Type /Pages /Kids [{' '.join(hijos)}] /Count {len(hijos)} >>"
    salida = io.BytesIO(b"%PDF-1.4\n")
    salida.seek(0, 2)
    posiciones = []
    for i, x in enumerate(objetos, 1):
        posiciones.append(salida.tell())
        salida.write(f"{i} 0 obj\n{x}\nendobj\n".encode("cp1252"))
    inicio = salida.tell()
    tabla = "".join(f"{p:010d} 00000 n \n" for p in posiciones)
    salida.write(
        f"xref\n0 {len(objetos) + 1}\n0000000000 65535 f \n{tabla}"
        f"trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R >>\nstartxref\n{inicio}\n%%EOF".encode()
    )
    return salida.getvalue()


def pdf_escaneado() -> bytes:
    salida = io.BytesIO()
    Image.new("RGB", (200, 280), "white").save(salida, "PDF")
    return salida.getvalue()


def word(*bloques: str | tuple[str, str] | list[list[str]]) -> bytes:
    """Un texto es un párrafo, ("titulo", "...") un título y una lista de filas una tabla."""
    d = Document()
    for b in bloques:
        if isinstance(b, str):
            d.add_paragraph(b)
        elif isinstance(b, tuple):
            d.add_heading(b[1], level=1)
        else:
            tabla = d.add_table(rows=len(b), cols=len(b[0]))
            for i, fila in enumerate(b):
                for j, celda in enumerate(fila):
                    tabla.cell(i, j).text = celda
    salida = io.BytesIO()
    d.save(salida)
    return salida.getvalue()
