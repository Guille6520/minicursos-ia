"""Arrancar, parar a medias y continuar una generación."""

import pytest

from minicursos import cli
from minicursos.config import cargar_ajustes
from minicursos.generacion.completo import continuar_curso
from minicursos.generacion.curso import cargar_curso, generar_texto_curso
from minicursos.generacion.lanzar import CursoConRevision, preparar_carpeta
from minicursos.generacion.paralelo import generar_curso_paralelo
from minicursos.precios import Uso
from minicursos.proveedores import curso_falso
from minicursos.proveedores.fabrica import Proveedores
from minicursos.proveedores.simulado import (
    ErrorSimulado,
    ImagenSimulada,
    TextoSimulado,
    VozSimulada,
)
from minicursos.revision import Revision, aprobar, cargar_revision, guardar_revision


@pytest.fixture
def proveedores():
    texto = TextoSimulado(curso_falso.responder)
    return Proveedores(
        texto=texto, texto_test=texto, revisor=texto, imagen=ImagenSimulada(), voz=VozSimulada()
    )


@pytest.fixture(autouse=True)
def sin_montar_video(monkeypatch):
    # Aquí se prueba el orden de las cosas, no ffmpeg
    def falso(curso, numero, carpeta, registro):
        ruta = carpeta / f"leccion_{numero}" / f"video_leccion_{numero}.mp4"
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_bytes(b"video")
        return ruta

    monkeypatch.setattr("minicursos.video.generar_video_leccion", falso)


def test_no_se_pisa_un_curso_con_piezas_aprobadas(registro, proveedores):
    carpeta = registro.carpeta
    texto = proveedores.texto
    c = generar_texto_curso("Tema de prueba", "operarios", carpeta, registro, texto, texto)
    revision = Revision()
    aprobar(revision, "temario", c, carpeta)
    guardar_revision(revision, carpeta)
    with pytest.raises(CursoConRevision):
        preparar_carpeta(carpeta)
    preparar_carpeta(carpeta, rehacer=True)
    # Un curso nuevo empieza sin aprobaciones heredadas
    assert cargar_revision(carpeta).piezas == {}


@pytest.mark.parametrize("falla_en", ["leccion_2.", "portada", "leccion_1_seccion_3"])
def test_un_fallo_a_medias_se_puede_continuar(registro, proveedores, monkeypatch, falla_en):
    carpeta = registro.carpeta
    medir = registro.medir

    def medir_con_fallo(pieza, *args, **kwargs):
        if pieza.startswith(falla_en):
            raise ErrorSimulado("corte de red")
        return medir(pieza, *args, **kwargs)

    monkeypatch.setattr(registro, "medir", medir_con_fallo)
    with pytest.raises(ErrorSimulado):
        generar_curso_paralelo(
            "Tema de prueba", "operarios", carpeta, registro, proveedores, lambda _: None
        )
    monkeypatch.setattr(registro, "medir", medir)
    antes = [x.pieza for x in registro.leer()]
    assert "temario" in antes

    continuar_curso(carpeta, registro, proveedores, lambda _: None)
    c = cargar_curso(carpeta)
    listas = (c.lecciones, c.practicas, c.tests, c.pruebas_test, c.audios)
    assert [len(x) for x in listas] == [3] * 5
    assert len(c.imagenes) == 16 and len(c.videos) == 3
    # Nada de lo que ya estaba pagado se vuelve a pedir
    despues = [x.pieza for x in registro.leer()][len(antes):]
    repetidas = {p for p in set(antes) & set(despues) if not p.endswith((".voz", ".prueba_test"))}
    assert repetidas == set()


def test_continuar_respeta_el_tope_y_sigue_al_subirlo(
    registro, proveedores, datos_precios, monkeypatch, capsys
):
    carpeta = registro.carpeta
    texto = proveedores.texto
    generar_texto_curso("Tema de prueba", "operarios", carpeta, registro, texto, texto)
    with registro.medir("temario", "texto", "anthropic", "claude-haiku-5-5") as m:
        m.uso = Uso(tokens_salida=100_000)
    antes = len(registro.leer())
    argumentos = ["continuar", str(carpeta), "--simulado"]

    monkeypatch.setenv("TOPE_GASTO_EUR", str(registro.gastado_eur / 2))
    assert cli.main(argumentos) == 1
    assert "sube TOPE_GASTO_EUR" in capsys.readouterr().err
    assert len(registro.leer()) == antes

    monkeypatch.setenv("TOPE_GASTO_EUR", str(registro.gastado_eur * 2))
    assert cli.main(argumentos) == 0
    assert len(cargar_curso(carpeta).videos) == 3


def test_el_id_de_cuenta_tambien_se_tacha(monkeypatch):
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "cuenta-de-prueba-1234")
    assert "cuenta-de-prueba-1234" in cargar_ajustes().secretos()


def test_tope_de_gasto_mal_escrito(monkeypatch):
    monkeypatch.setenv("TOPE_GASTO_EUR", "mucho")
    with pytest.raises(ValueError, match="TOPE_GASTO_EUR"):
        cargar_ajustes()
