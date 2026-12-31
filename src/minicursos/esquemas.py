"""Esquemas de todo lo que genera el modelo.

Las restricciones (número de lecciones, de preguntas, de opciones...) viven aquí y no
en los prompts: si el modelo se sale, Pydantic lo detecta y se reintenta una vez.

Cada lección va dividida en secciones porque cada sección será luego una diapositiva
del vídeo: su texto es lo que se narra y sus puntos clave lo que se ve en pantalla.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, Field, field_validator, model_validator

from minicursos.normas import Norma

NUM_LECCIONES = 3
PREGUNTAS_POR_LECCION = 5
PALABRAS_MIN = 320
PALABRAS_MAX = 520


class LeccionPlan(BaseModel):
    numero: int = Field(ge=1, le=NUM_LECCIONES)
    titulo: str = Field(min_length=3, max_length=120)
    objetivos: list[str] = Field(
        min_length=2, max_length=4,
        description="Objetivos de aprendizaje de la lección, empezando por un verbo observable",
    )
    normas: list[str] = Field(
        default=[], description="Identificadores de las normas que enseña esta lección"
    )


class Temario(BaseModel):
    titulo: str = Field(min_length=3, max_length=120)
    descripcion: str = Field(description="Dos o tres frases: de qué va el curso y para quién es")
    objetivos: list[str] = Field(min_length=3, max_length=5, description="Objetivos del curso")
    lecciones: list[LeccionPlan] = Field(
        min_length=NUM_LECCIONES, max_length=NUM_LECCIONES
    )
    descripcion_portada: str = Field(
        min_length=20,
        description="Descripción en inglés de la imagen de portada, para un modelo de imagen"
    )
    sin_cubrir: list[str] = Field(
        default=[],
        description="Partes del tema de las que los documentos no dicen nada; vacía si no hay",
    )

    @model_validator(mode="after")
    def numeros_en_orden(self) -> Temario:
        numeros = [x.numero for x in self.lecciones]
        if numeros != list(range(1, NUM_LECCIONES + 1)):
            raise ValueError(f"las lecciones deben ir numeradas 1..{NUM_LECCIONES}, no {numeros}")
        return self


class Seccion(BaseModel):
    titulo: str = Field(min_length=3, max_length=80)
    texto: str = Field(description="Texto de la sección, pensado para leerse en voz alta")
    # Opcional para que los cursos generados antes de tener una imagen por sección se
    # sigan abriendo
    descripcion_imagen: str = Field(
        default="",
        description="Descripción en inglés de la imagen de esta sección, para un modelo de imagen",
    )
    puntos_clave: list[str] = Field(
        min_length=2, max_length=4,
        description="Frases cortas para la diapositiva, de 90 caracteres como mucho",
    )
    normas: list[str] = Field(
        default=[], description="Identificadores de las normas que cuenta esta sección"
    )

    @field_validator("puntos_clave")
    @classmethod
    def puntos_cortos(cls, puntos: list[str]) -> list[str]:
        largos = [p for p in puntos if len(p) > 90]
        if largos:
            raise ValueError(f"puntos clave de más de 90 caracteres: {largos}")
        return puntos


class Leccion(BaseModel):
    numero: int = Field(ge=1, le=NUM_LECCIONES)
    titulo: str = Field(min_length=3, max_length=120)
    secciones: list[Seccion] = Field(min_length=3, max_length=5)
    # Con la descripción vacía, el modelo de imagen se inventa cualquier cosa: en una prueba
    # salieron dos personas en un tren
    descripcion_imagen: str = Field(
        min_length=20,
        description="Descripción en inglés de la imagen de la lección, para un modelo de imagen"
    )

    @property
    def texto(self) -> str:
        return "\n\n".join(s.texto for s in self.secciones)

    @property
    def normas(self) -> list[str]:
        return list(dict.fromkeys(n for s in self.secciones for n in s.normas))

    @property
    def palabras(self) -> int:
        return len(self.texto.split())

    @model_validator(mode="after")
    def longitud(self) -> Leccion:
        if not PALABRAS_MIN <= self.palabras <= PALABRAS_MAX:
            raise ValueError(
                f"la lección tiene {self.palabras} palabras; debe tener entre "
                f"{PALABRAS_MIN} y {PALABRAS_MAX} (unas 400)"
            )
        return self


class Decision(BaseModel):
    texto: str = Field(min_length=5, max_length=160, description="Lo que haría el alumno")
    consecuencia: str = Field(
        min_length=10, max_length=280,
        description="Qué pasa después si lo hace, contado como una escena y no como un sermón",
    )
    adecuada: bool


class Caso(BaseModel):
    """Una situación del puesto en la que hay que decidir. No puntúa: es para equivocarse
    sin consecuencias antes del test."""

    situacion: str = Field(min_length=40, max_length=500)
    pregunta: str = Field(min_length=5, max_length=140)
    decisiones: list[Decision] = Field(min_length=3, max_length=3)

    @model_validator(mode="after")
    def una_adecuada(self) -> Caso:
        if sum(d.adecuada for d in self.decisiones) != 1:
            raise ValueError("tiene que haber exactamente una decisión adecuada")
        return self


class Termino(BaseModel):
    termino: str = Field(min_length=2, max_length=40)
    definicion: str = Field(min_length=10, max_length=220)


FraseCorta = Annotated[str, Field(min_length=3, max_length=130)]


class Practica(BaseModel):
    """Lo que convierte la lección en algo que se usa en el puesto."""

    numero: int = Field(ge=1, le=NUM_LECCIONES)
    caso: Caso
    haz: list[FraseCorta] = Field(min_length=2, max_length=3)
    no_hagas: list[FraseCorta] = Field(min_length=2, max_length=3)
    lista: list[FraseCorta] = Field(
        min_length=3, max_length=5, description="Comprobaciones para el puesto, con verbo"
    )
    pregunta_en_tu_centro: list[FraseCorta] = Field(
        min_length=2, max_length=3,
        description="Preguntas que hacer al encargado porque dependen de cada empresa",
    )
    terminos: list[Termino] = Field(min_length=2, max_length=4)


class Pregunta(BaseModel):
    enunciado: str = Field(min_length=10)
    opciones: list[str] = Field(min_length=4, max_length=4)
    correcta: int = Field(ge=0, le=3, description="Índice (0 a 3) de la opción correcta")
    explicacion: str = Field(
        min_length=10, description="Por qué la correcta es correcta, en una o dos frases"
    )
    seccion: int | None = Field(
        default=None, ge=1, le=5,
        description="Número de la sección de la lección donde está la respuesta, desde 1",
    )
    norma: str = Field(default="", description="Identificador de la norma que comprueba")

    @field_validator("opciones")
    @classmethod
    def opciones_distintas(cls, opciones: list[str]) -> list[str]:
        normalizadas = {o.strip().lower() for o in opciones}
        if len(normalizadas) != len(opciones):
            raise ValueError("hay opciones repetidas")
        return opciones


class TestLeccion(BaseModel):
    # pytest intenta recoger como test cualquier clase que empiece por "Test"
    __test__ = False

    numero: int = Field(ge=1, le=NUM_LECCIONES)
    preguntas: list[Pregunta] = Field(
        min_length=PREGUNTAS_POR_LECCION, max_length=PREGUNTAS_POR_LECCION
    )


class RespuestasTest(BaseModel):
    """Lo que contesta el modelo que hace de alumno: una opción por pregunta."""

    respuestas: list[int] = Field(
        min_length=PREGUNTAS_POR_LECCION,
        max_length=PREGUNTAS_POR_LECCION,
        description="Índice (0 a 3) de la opción elegida en cada pregunta, en orden",
    )

    @field_validator("respuestas")
    @classmethod
    def indices_validos(cls, respuestas: list[int]) -> list[int]:
        if any(not 0 <= r <= 3 for r in respuestas):
            raise ValueError("cada respuesta debe ser un índice de 0 a 3")
        return respuestas


class PruebaTest(BaseModel):
    """Resultado de dar el test a otro modelo, sin la lección y con ella.

    La huella es la del test que se probó: si después se edita o se regenera, la prueba
    deja de valer y la app lo dice en vez de enseñar avisos de otro test.
    """

    numero: int
    modelo: str
    huella: str
    sin_leccion: list[int]
    con_leccion: list[int]


class Desacuerdo(BaseModel):
    seccion: int = Field(ge=1, le=5, description="Número de la sección, desde 1")
    motivo: str = Field(
        min_length=5, max_length=300, description="Qué dice la sección y qué dice la norma"
    )


class Desacuerdos(BaseModel):
    desacuerdos: list[Desacuerdo] = Field(description="Vacía si todo cuadra")


class Contraste(BaseModel):
    """Resultado de comparar cada sección con sus normas. Vale mientras no cambien."""

    numero: int
    modelo: str
    huella: str
    desacuerdos: list[Desacuerdo] = []


class Diapositiva(BaseModel):
    """Lo que se ve (título y puntos) y lo que se oye (narración) a la vez."""

    indice: int
    titulo: str
    puntos: list[str]
    narracion: str


class Frase(BaseModel):
    """Una frase de la narración y cuándo se oye, contando desde el inicio de su pista."""

    texto: str
    inicio_s: float
    fin_s: float


class Pista(BaseModel):
    diapositiva: int
    archivo: str = Field(description="Ruta relativa a la carpeta del curso")
    duracion_s: float
    frases: list[Frase] = []


class AudioLeccion(BaseModel):
    numero: int
    proveedor: str
    voz: str
    pistas: list[Pista]
    pausa_s: float
    archivo: str = Field(description="Narración completa de la lección")
    duracion_s: float


class Imagen(BaseModel):
    pieza: str = Field(description='"portada", "leccion_N" o "leccion_N_seccion_M"')
    archivo: str = Field(description="Ruta relativa a la carpeta del curso")
    prompt: str
    ancho: int
    alto: int


class Curso(BaseModel):
    tema: str
    publico: str
    temario: Temario | None = None
    lecciones: list[Leccion] = []
    practicas: list[Practica] = []
    tests: list[TestLeccion] = []
    audios: list[AudioLeccion] = []
    imagenes: list[Imagen] = []
    pruebas_test: list[PruebaTest] = []
    # Solo en los cursos que salen de documentos: las normas con las que se escribió
    normas: list[Norma] = []
    contrastes: list[Contraste] = []
    videos: list[str] = Field(default=[], description="Rutas relativas de los MP4")

    def imagen(self, pieza: str) -> Imagen | None:
        return next((x for x in self.imagenes if x.pieza == pieza), None)

    def imagenes_leccion(self, numero: int) -> list[Imagen]:
        """La de la lección primero y después las de sus secciones."""
        base = f"leccion_{numero}"
        return sorted(
            (x for x in self.imagenes
             if x.pieza == base or x.pieza.startswith(f"{base}_seccion_")),
            key=lambda x: x.pieza,
        )

    def normas_de(self, ids: list[str]) -> list[Norma]:
        return [n for n in self.normas if n.id in ids]

    def practica(self, numero: int) -> Practica | None:
        return next((x for x in self.practicas if x.numero == numero), None)

    def prueba_test(self, numero: int) -> PruebaTest | None:
        return next((x for x in self.pruebas_test if x.numero == numero), None)
