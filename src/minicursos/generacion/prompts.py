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
    TestLeccion,
)

SISTEMA = """Eres diseñador instruccional y preparas formación para empresas en España.
Escribes en castellano de España, claro y directo, para gente que va a aplicar lo que \
aprende en su puesto. Prefieres ejemplos concretos del día a día a las definiciones \
abstractas.

No te inventes normativa: no cites artículos, decretos ni cifras legales concretas salvo \
que estés seguro de que existen y siguen en vigor. Si hace falta, remite a la evaluación \
de riesgos y a los procedimientos de la propia empresa. Lo mismo con las reglas que \
cambian de una empresa a otra (prioridades de paso, velocidades, pesos máximos, quién \
puede hacer qué): no las des como norma general, di que se siga lo que marque la empresa.

Responde solo con el JSON que se te pide."""


# Los modelos de imagen dibujan mal las posturas y los procedimientos: en la primera
# prueba, la imagen de "manipulación segura de cargas" enseñaba a levantar una caja
# girando la espalda. Por eso pido escenas en las que no haya nada que hacer bien o mal.
REGLAS_IMAGEN = (
    "La descripción {que} va en inglés y es para un modelo de imagen que dibuja mal las "
    "posturas. Describe una escena donde no se vea a nadie haciendo una tarea que pueda "
    "hacerse mal (levantar, conducir, cruzar, subir): mejor el entorno ordenado, el "
    "material o el equipo de protección en primer plano, o personas quietas y a distancia "
    "segura. Sin texto escrito en la imagen."
)


def con_indicaciones(mensaje: str, indicaciones: str) -> str:
    """Añade lo que pide quien revisa al regenerar una pieza ("más corto", "sin jerga")."""
    if not indicaciones.strip():
        return mensaje
    return (
        f"{mensaje}\n\nIndicaciones de la persona que revisa el curso (tienen prioridad "
        f"sobre el estilo, pero no sobre los requisitos):\n{indicaciones.strip()}"
    )


def temario(tema: str, publico: str) -> str:
    return f"""Diseña el temario de un minicurso.

Tema: {tema}
Público: {publico}

El curso tiene exactamente {NUM_LECCIONES} lecciones, numeradas del 1 al {NUM_LECCIONES}, \
que se hacen en ese orden. Cada lección dura unos 5 minutos.
Los objetivos deben ser observables (identificar, aplicar, comprobar...), no "conocer" \
ni "entender".
{REGLAS_IMAGEN.format(que="de la portada")}"""


def leccion(t: Temario, plan: LeccionPlan, anteriores: list[Leccion], publico: str) -> str:
    resumen_anteriores = "\n".join(
        f"- Lección {x.numero}: {x.titulo} ({', '.join(s.titulo for s in x.secciones)})"
        for x in anteriores
    ) or "- Ninguna, es la primera."
    objetivos = "\n".join(f"- {o}" for o in plan.objetivos)
    temario_completo = "\n".join(f"{x.numero}. {x.titulo}" for x in t.lecciones)
    if plan.numero < len(t.lecciones):
        siguiente = t.lecciones[plan.numero]
        cierre = f'Si al final anuncias la siguiente lección, es "{siguiente.titulo}".'
    else:
        cierre = "Es la última lección: no anuncies ninguna más."

    return f"""Escribe la lección {plan.numero} del curso "{t.titulo}".

Público: {publico}
Temario completo:
{temario_completo}

Título de esta lección: {plan.titulo}
Objetivos de esta lección:
{objetivos}

Lecciones ya escritas (no repitas su contenido):
{resumen_anteriores}

Requisitos:
- {cierre}
- Entre {PALABRAS_MIN} y {PALABRAS_MAX} palabras en total, unas 400, repartidas en 3 a 5 \
secciones.
- El texto de cada sección se va a leer en voz alta: frases cortas, sin listas, sin \
paréntesis largos ni siglas sin explicar.
- Cada sección tiene de 2 a 4 puntos clave de menos de 90 caracteres para la diapositiva.
- Usa al menos un ejemplo concreto de la situación de trabajo del público.
- {REGLAS_IMAGEN.format(que="de la imagen")}"""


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
- Las cuatro opciones de una pregunta tienen una longitud y un nivel de detalle \
parecidos. La correcta no puede ser la más larga ni la única con matices.
- "correcta" es el índice de la opción correcta, empezando en 0. El orden de las opciones \
se baraja después, así que no te preocupes por repartirlo.
- La explicación dice por qué la correcta lo es y en qué falla la trampa más tentadora. \
No menciones letras ni posiciones de las opciones."""


# --- Prueba del test con otro modelo ----------------------------------------------------
# El modelo hace de alumno: ve las preguntas y las opciones, nunca la solución ni la
# explicación. Sin la lección mide si la pregunta se acierta por sentido común o por
# alguna pista en las opciones; con la lección, si la clave está bien puesta.

SISTEMA_ALUMNO = """Haces un test de evaluación de un curso de formación. Para cada \
pregunta eliges la opción que crees correcta. Si no estás seguro, eliges la que te parezca \
más probable: no se puede dejar ninguna en blanco.

Responde solo con el JSON que se te pide."""


def preguntas_sin_solucion(t: TestLeccion) -> str:
    bloques = []
    for i, p in enumerate(t.preguntas, start=1):
        opciones = "\n".join(f"  {j}. {o}" for j, o in enumerate(p.opciones))
        bloques.append(f"Pregunta {i}. {p.enunciado}\n{opciones}")
    return "\n\n".join(bloques)


def alumno_sin_leccion(t: TestLeccion) -> str:
    return f"""Responde el test de la lección {t.numero}. No tienes el texto de la lección: \
contesta con lo que sepas.

{preguntas_sin_solucion(t)}

"respuestas" lleva, en orden, el número (de 0 a 3) de la opción que eliges en cada pregunta."""


def alumno_con_leccion(t: TestLeccion, x: Leccion) -> str:
    return f"""Responde el test de la lección {t.numero} a partir del texto de la lección.

Texto de la lección:
\"\"\"
{x.texto}
\"\"\"

{preguntas_sin_solucion(t)}

"respuestas" lleva, en orden, el número (de 0 a 3) de la opción que eliges en cada pregunta."""
