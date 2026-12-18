import pytest

from minicursos.config import cargar_ajustes


def test_repr_no_ensena_claves(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-no-me-ensenes")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "cf-token-no-me-ensenes")
    ajustes = cargar_ajustes(tmp_path / "no-existe.env")
    assert "no-me-ensenes" not in repr(ajustes)
    assert set(ajustes.secretos()) == {"sk-ant-no-me-ensenes", "cf-token-no-me-ensenes"}


def test_proveedor_voz_invalido(monkeypatch, tmp_path):
    monkeypatch.setenv("PROVEEDOR_VOZ", "otro")
    with pytest.raises(ValueError):
        cargar_ajustes(tmp_path / "no-existe.env")


def test_valores_por_defecto(monkeypatch, tmp_path):
    for v in ("CLAUDE_MODELO_BORRADOR", "PROVEEDOR_VOZ", "MODELO_IMAGEN"):
        monkeypatch.delenv(v, raising=False)
    ajustes = cargar_ajustes(tmp_path / "no-existe.env")
    assert ajustes.claude_modelo_borrador == "claude-haiku-5-5"
    assert ajustes.proveedor_voz == "edge"
    assert ajustes.modelo_imagen == "@cf/black-forest-labs/flux-1-schnell"
