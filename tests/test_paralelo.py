"""La generación en paralelo tiene que dar el mismo curso que la de una en una."""

import json

from minicursos.calidad import avisos_curso, avisos_test
from minicursos.cli import main
from minicursos.generacion.curso import cargar_curso
from minicursos.generacion.prueba_test import prueba_vigente


def test_paralelo_da_el_mismo_curso(tmp_path, monkeypatch, capsys):
    # Montar seis vídeos de verdad son casi tres minutos, y de eso ya se ocupa test_video.py
    monkeypatch.setattr(
        "minicursos.video.montar_video",
        lambda capas, duraciones, audio, salida: salida.write_bytes(b"video"),
    )
    cursos = {}
    for modo, extra in [("serie", ["--en-serie"]), ("paralelo", [])]:
        carpeta = tmp_path / modo
        main(["todo", "--tema", "Prueba", "--publico", "Gente", "--simulado",
              "--carpeta", str(carpeta), *extra])
        cursos[modo] = (cargar_curso(carpeta), carpeta)

    serie, c_serie = cursos["serie"]
    paralelo, c_paralelo = cursos["paralelo"]
    # Lo único que cambia entre las dos es la carpeta; el contenido, nada
    assert paralelo.model_dump() == serie.model_dump()
    informes = {
        modo: json.loads((c / "informe.json").read_text(encoding="utf-8"))["total"]
        for modo, (_, c) in cursos.items()
    }
    # Las mismas llamadas, ni una repetida ni una perdida
    assert informes["paralelo"]["llamadas"] == informes["serie"]["llamadas"]
    assert informes["paralelo"]["coste_eur"] == informes["serie"]["coste_eur"]
    assert informes["paralelo"]["errores"] == 0
    for audio in paralelo.audios:
        nombres = [p.archivo for p in audio.pistas]
        assert nombres == sorted(nombres)
    assert (c_paralelo / paralelo.videos[0]).exists()
    assert c_serie != c_paralelo
    # Al terminar salen los avisos para quien revisa
    esperados = avisos_curso(paralelo.tests) + [a for t in paralelo.tests for a in avisos_test(
        t, prueba_vigente(paralelo, t.numero)
    )]
    impreso = capsys.readouterr().out
    assert esperados and all(a in impreso for a in esperados)
