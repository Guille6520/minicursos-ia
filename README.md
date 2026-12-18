# Minicursos con IA y revisión humana

Estoy construyendo un generador de minicursos: le doy un tema y un público, y me devuelve un curso de tres lecciones con temario, texto, test, imágenes, narración y vídeo. Ninguna pieza se publica sin que yo la revise. Cada llamada a un modelo queda medida en tokens, segundos y euros.

Este README está a medias; lo completo en la última fase.

## Puesta en marcha

```powershell
python -m uv sync
copy .env.example .env   # y rellena las claves
python -m uv run pytest
python -m uv run minicursos prueba-registro
```

`prueba-registro` simula las llamadas de una lección sin tocar la red y escribe `salida/prueba-registro/informe.json` con el coste calculado según las tarifas reales de los modelos configurados.

## De dónde salen los precios

Todos están en [config/precios.toml](config/precios.toml), con la fuente y la fecha de consulta (18 de diciembre de 2026):

- Claude: https://platform.claude.com/docs/en/about-claude/pricing
- Cloudflare Workers AI: https://developers.cloudflare.com/workers-ai/platform/pricing/
- Cambio dólar/euro, referencia del BCE: https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml
