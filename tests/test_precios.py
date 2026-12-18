import pytest

from minicursos.precios import PrecioDesconocido, Uso


def test_coste_claude_haiku(tabla):
    # 1 millón de tokens de entrada (0,10 $) y 1 millón de salida (0,50 $)
    coste = tabla.calcular(
        "anthropic", "claude-haiku-5-5", Uso(tokens_entrada=1_000_000, tokens_salida=1_000_000)
    )
    assert coste.usd == pytest.approx(0.60)
    assert coste.eur == pytest.approx(0.60 / 1.0704)


def test_coste_flux_schnell_1024(tabla):
    # 1024x1024 son 4 trozos de 512 (4 x 4,80) más 4 pasos (4 x 9,60) = 57,6 neuronas
    coste = tabla.calcular(
        "cloudflare", "@cf/black-forest-labs/flux-1-schnell", Uso(ancho=1024, alto=1024, pasos=4)
    )
    assert coste.neuronas == pytest.approx(57.6)
    assert coste.usd == pytest.approx(57.6 * 0.011 / 1000)


def test_tiles_se_redondean_hacia_arriba(tabla):
    coste = tabla.calcular(
        "cloudflare", "@cf/black-forest-labs/flux-1-schnell", Uso(ancho=600, alto=512, pasos=0)
    )
    assert coste.neuronas == pytest.approx(2 * 4.80)


def test_coste_aura_por_caracteres(tabla):
    coste = tabla.calcular("cloudflare", "@cf/deepgram/aura-2-es", Uso(caracteres=1000))
    assert coste.neuronas == pytest.approx(2727.27)
    assert coste.usd == pytest.approx(0.030, abs=1e-4)


def test_edge_es_gratis(tabla):
    assert tabla.calcular("edge", "es-ES-ElviraNeural", Uso(caracteres=5000)).usd == 0


def test_modelo_sin_precio_falla(tabla):
    with pytest.raises(PrecioDesconocido):
        tabla.calcular("anthropic", "modelo-inventado", Uso(tokens_entrada=10))


def test_todos_los_bloques_citan_fuente():
    # Los precios no se inventan: el archivo tiene que decir de dónde sale cada uno
    from minicursos.config import RUTA_PRECIOS

    texto = RUTA_PRECIOS.read_text(encoding="utf-8")
    for url in (
        "platform.claude.com/docs/en/about-claude/pricing",
        "developers.cloudflare.com/workers-ai/platform/pricing",
        "ecb.europa.eu",
    ):
        assert url in texto
