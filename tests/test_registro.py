import json

import pytest

from minicursos.precios import PrecioDesconocido
from minicursos.proveedores.base import llamar_registrando
from minicursos.proveedores.simulado import (
    ErrorSimulado,
    ImagenSimulada,
    TextoSimulado,
    VozSimulada,
)
from minicursos.registro import construir_informe, guardar_informe, tachar_secretos


def test_llamada_correcta_queda_registrada(registro):
    texto = TextoSimulado(["uno dos tres"], proveedor="anthropic", modelo="claude-haiku-5-5")
    r = llamar_registrando(
        registro, "temario", "texto", texto, lambda: texto.generar_texto("sis", "hola mundo")
    )
    assert r.texto == "uno dos tres"

    [llamada] = registro.leer()
    assert llamada.pieza == "temario"
    assert llamada.proveedor == "anthropic"
    assert llamada.tokens_entrada == 3
    assert llamada.tokens_salida == 3
    assert llamada.coste_usd > 0
    assert llamada.latencia_s >= 0
    assert llamada.error is None


def test_error_se_registra_y_se_propaga(registro):
    texto = TextoSimulado(fallos_iniciales=1)
    with pytest.raises(ErrorSimulado):
        llamar_registrando(
            registro, "leccion_1.texto", "texto", texto, lambda: texto.generar_texto("s", "m")
        )
    [llamada] = registro.leer()
    assert "ErrorSimulado" in llamada.error
    assert llamada.coste_usd == 0


def test_las_claves_no_llegan_al_registro(registro):
    clave = "sk-ant-clave-secreta-123"

    def falla_con_clave():
        raise RuntimeError(f"401 con cabecera x-api-key: {clave}")

    texto = TextoSimulado()
    with pytest.raises(RuntimeError):
        llamar_registrando(registro, "temario", "texto", texto, falla_con_clave)

    contenido = registro.ruta.read_text(encoding="utf-8")
    assert clave not in contenido
    assert "***" in contenido


def test_tachar_secretos_ignora_cadenas_vacias_o_cortas():
    assert tachar_secretos("hola", ["", "ho"]) == "hola"


def test_modelo_sin_precio_falla_antes_de_llamar(registro):
    llamado = []
    texto = TextoSimulado(proveedor="anthropic", modelo="modelo-inventado")

    def llamada():
        llamado.append(1)
        return texto.generar_texto("s", "m")

    with pytest.raises(PrecioDesconocido):
        llamar_registrando(registro, "temario", "texto", texto, llamada)
    assert llamado == []
    assert registro.leer() == []


def test_informe_agrupa_por_pieza_y_operacion(registro, datos_precios):
    texto = TextoSimulado(["a b c d"], proveedor="anthropic", modelo="claude-haiku-5-5")
    imagen = ImagenSimulada(proveedor="cloudflare", modelo="@cf/black-forest-labs/flux-1-schnell")
    voz = VozSimulada(proveedor="edge", modelo="es-ES-ElviraNeural")

    llamar_registrando(registro, "leccion_1.texto", "texto", texto,
                       lambda: texto.generar_texto("s", "m"))
    llamar_registrando(registro, "leccion_1.imagen", "imagen", imagen,
                       lambda: imagen.generar_imagen("p", ancho=1024, alto=1024))
    llamar_registrando(registro, "leccion_1.voz", "voz", voz,
                       lambda: voz.generar_voz("hola"))

    informe = construir_informe(registro, datos_precios)
    assert informe["total"]["llamadas"] == 3
    assert set(informe["por_operacion"]) == {"texto", "imagen", "voz"}
    assert informe["por_pieza"]["leccion_1.imagen"]["neuronas"] == pytest.approx(57.6)
    assert informe["por_pieza"]["leccion_1.voz"]["caracteres"] == 4
    total = sum(p["coste_usd"] for p in informe["por_pieza"].values())
    assert informe["total"]["coste_usd"] == pytest.approx(total, abs=1e-6)

    ruta = guardar_informe(registro, datos_precios)
    assert json.loads(ruta.read_text(encoding="utf-8"))["total"]["llamadas"] == 3


def test_cli_prueba_registro(tmp_path, monkeypatch, capsys):
    from minicursos import cli

    monkeypatch.setenv("PROVEEDOR_VOZ", "edge")
    assert cli.main(["prueba-registro", "--carpeta", str(tmp_path / "prueba")]) == 0
    salida = capsys.readouterr().out
    assert "llamadas: 4 (errores: 1)" in salida
    assert (tmp_path / "prueba" / "informe.json").exists()
