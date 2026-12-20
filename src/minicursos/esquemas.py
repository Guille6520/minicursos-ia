"""Esquemas de todo lo que genera el modelo.

Las restricciones (número de lecciones, de preguntas, de opciones...) viven aquí y no
en los prompts: si el modelo se sale, Pydantic lo detecta y se reintenta una vez.

Cada lección va dividida en secciones porque cada sección será luego una diapositiva
del vídeo: su texto es lo que se narra y sus puntos clave lo que se ve en pantalla.
"""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator, model_validator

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


class Temario(BaseModel):
    titulo: str = Field(min_length=3, max_length=120)
    descripcion: str = Field(description="Dos o tres frases: de qué va el curso y para quién es")
    objetivos: list[str] = Field(min_length=3, max_length=5, description="Objetivos del curso")
    lecciones: list[LeccionPlan] = Field(
        min_length=NUM_LECCIONES, max_length=NUM_LECCIONES
    )
    descripcion_portada: str = Field(
        description="Descripción en inglés de la imagen de portada, para un modelo de imagen"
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
    puntos_clave: list[str] = Field(
        min_length=2, max_length=4,
        description="Frases cortas para la diapositiva, de 90 caracteres como mucho",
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
    descripcion_imagen: str = Field(
        description="Descripción en inglés de la imagen de la lección, para un modelo de imagen"
    )

    @property
    def texto(self) -> str:
        return "\n\n".join(s.texto for s in self.secciones)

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


class Pregunta(BaseModel):
    enunciado: str = Field(min_length=10)
    opciones: list[str] = Field(min_length=4, max_length=4)
    correcta: int = Field(ge=0, le=3, description="Índice (0 a 3) de la opción correcta")
    explicacion: str = Field(
        min_length=10, description="Por qué la correcta es correcta y por qué fallan las demás"
    )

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


class Diapositiva(BaseModel):
    """Lo que se ve (título y puntos) y lo que se oye (narración) a la vez."""

    indice: int
    titulo: str
    puntos: list[str]
    narracion: str


class Pista(BaseModel):
    diapositiva: int
    archivo: str = Field(description="Ruta relativa a la carpeta del curso")
    duracion_s: float


class AudioLeccion(BaseModel):
    numero: int
    proveedor: str
    voz: str
    pistas: list[Pista]
    pausa_s: float
    archivo: str = Field(description="Narración completa de la lección")
    duracion_s: float


class Imagen(BaseModel):
    pieza: str = Field(description='"portada" o "leccion_N"')
    archivo: str = Field(description="Ruta relativa a la carpeta del curso")
    prompt: str
    ancho: int
    alto: int


class Curso(BaseModel):
    tema: str
    publico: str
    temario: Temario | None = None
    lecciones: list[Leccion] = []
    tests: list[TestLeccion] = []
    audios: list[AudioLeccion] = []
    imagenes: list[Imagen] = []
    pruebas_test: list[PruebaTest] = []
    videos: list[str] = Field(default=[], description="Rutas relativas de los MP4")

    def imagen(self, pieza: str) -> Imagen | None:
        return next((x for x in self.imagenes if x.pieza == pieza), None)

    def prueba_test(self, numero: int) -> PruebaTest | None:
        return next((x for x in self.pruebas_test if x.numero == numero), None)
