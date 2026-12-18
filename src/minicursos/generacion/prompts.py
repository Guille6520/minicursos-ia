"""Prompts de generación. Los dejo juntos para poder revisarlos y ajustarlos de un vistazo."""

from __future__ import annotations

from minicursos.esquemas import (
    NUM_LECCIONES,
    PALABRAS_MAX,
    PALABRAS_MIN,
    PREGUNTAS_POR_LECCION,
    Leccion,
    LeccionPlan,
    Temario,
)

SISTEMA = """Eres diseñador instruccional y preparas formación para empresas en España.
Escribes en castellano de España, claro y directo, para gente que va a aplicar lo que \
aprende en su puesto. Prefieres ejemplos concretos del día a día a las definiciones \
abstractas.

No te inventes normativa: no cites artículos, decretos ni cifras legales concretas salvo \
que estés seguro de que existen y siguen en vigor. Si hace falta, remite a la evaluación \
de riesgos y a los procedimientos de la propia empresa.

Responde solo con el JSON que se te pide."""


def temario(tema: str, publico: str) -> str:
    return f"""Diseña el temario de un minicurso.

Tema: {tema}
Público: {publico}

El curso tiene exactamente {NUM_LECCIONES} lecciones, numeradas del 1 al {NUM_LECCIONES}, \
que se hacen en ese orden. Cada lección dura unos 5 minutos.
Los objetivos deben ser observables (identificar, aplicar, comprobar...), no "conocer" \
ni "entender".
La descripción de la portada va en inglés: una escena realista relacionada con el tema, \
sin texto escrito en la imagen."""


def leccion(t: Temario, plan: LeccionPlan, anteriores: list[Leccion], publico: str) -> str:
    resumen_anteriores = "\n".join(
        f"- Lección {x.numero}: {x.titulo} ({', '.join(s.titulo for s in x.secciones)})"
        for x in anteriores
    ) or "- Ninguna, es la primera."
    objetivos = "\n".join(f"- {o}" for o in plan.objetivos)

    return f"""Escribe la lección {plan.numero} del curso "{t.titulo}".

Público: {publico}
Título de la lección: {plan.titulo}
Objetivos de la lección:
{objetivos}

Lecciones ya escritas (no repitas su contenido):
{resumen_anteriores}

Requisitos:
- Entre {PALABRAS_MIN} y {PALABRAS_MAX} palabras en total, unas 400, repartidas en 3 a 5 \
secciones.
- El texto de cada sección se va a leer en voz alta: frases cortas, sin listas, sin \
paréntesis largos ni siglas sin explicar.
- Cada sección tiene de 2 a 4 puntos clave de menos de 90 caracteres para la diapositiva.
- Usa al menos un ejemplo concreto de la situación de trabajo del público.
- La descripción de la imagen va en inglés: una escena realista que ilustre la lección, \
sin texto escrito en la imagen."""


def test(t: Temario, x: Leccion) -> str:
    return f"""Escribe el test de evaluación de la lección {x.numero} del curso "{t.titulo}".

Texto de la lección:
\"\"\"
{x.texto}
\"\"\"

Requisitos:
- Exactamente {PREGUNTAS_POR_LECCION} preguntas, cada una con 4 opciones y una sola correcta.
- Todo lo que se pregunta tiene que poder responderse con el texto de la lección.
- Pregunta por lo que hay que hacer en una situación, no por definiciones de memoria.
- Las opciones incorrectas deben ser creíbles (errores típicos), no absurdas.
- No uses "todas las anteriores" ni "ninguna de las anteriores".
- Reparte la posición de la respuesta correcta entre las preguntas.
- "correcta" es el índice de la opción correcta, empezando en 0.
- La explicación dice por qué la correcta lo es y en qué falla la trampa más tentadora."""
