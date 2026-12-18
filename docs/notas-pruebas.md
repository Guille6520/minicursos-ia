# Notas de las pruebas reales

Lo que voy viendo al generar con los modelos de verdad. De aquí saldrá la parte del README sobre qué no funcionó.

## Fase 2: texto (18 de diciembre de 2026)

Tema "Prevención de riesgos en almacén", público "operarios nuevos", Haiku 5.5 con esfuerzo bajo.

| Prueba | Llamadas | Tokens entrada / salida | Segundos | Coste |
|---|---|---|---|---|
| Primera generación | 7, sin errores | 12.008 / 12.573 | 69 | 0,0070 € |
| Tras corregir los prompts | 7, sin errores | 13.445 / 15.947 | 80 | 0,0087 € |

Problemas que encontré en la primera generación y cómo los resolví:

- **La lección 1 anunciaba una lección siguiente que no existía.** Cada lección se escribía sin ver el temario completo. Ahora el prompt lleva el temario y le digo el título exacto de la siguiente.
- **La respuesta correcta caía casi siempre en la misma posición** (8 de 15 en la segunda opción). Pedírselo en el prompt no bastó, así que la recoloco en código: en cada test salen las cuatro posiciones.
- **Una regla que depende de cada empresa salía como norma general** ("la carretilla tiene prioridad en los cruces"). Añadí al prompt de sistema que esas reglas se remiten a la empresa, y en la segunda generación ya salió así.

Lo que no resolví:

- **La opción correcta suele ser la más larga** y eso regala la respuesta. Pasó en 12 de 15 preguntas con Haiku. Probé los mismos tres tests con Sonnet 5.5 y fue igual o peor: 13 de 15, con la correcta un 31 % más larga de media (Haiku, un 25 %), y costó 0,054 € frente a unos 0,003 €. Como cambiar de modelo no lo arregla, dejé Haiku y el código marca esas preguntas para que las corrija quien revisa. En el curso de prueba salieron 8 avisos.
