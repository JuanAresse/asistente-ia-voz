# 10: README EN/ES con resultados y límites arriba + verificación anti-invención

**What to build:** Un `README.md` en español y un `README.en.md` en inglés, enlazados entre sí, con la tabla de resultados y tres límites honestos en la primera pantalla; la tabla se genera desde los resultados crudos y una prueba falla si el README y los JSON se desincronizan.

**Blocked by:** 07 — Eval de latencia y costo + reporte; 09 — OTel GenAI de Memoria, traza de ejemplo y ADR 0009

**Status:** ready-for-agent

- [x] `README.md` (ES) y `README.en.md` (EN) completos y equivalentes, con enlace cruzado visible; primera pantalla: una frase de qué es, vídeo con subtítulos, tabla de resultados (4–8 filas con N, resultado y condiciones/modo: tool calling, **Memoria**, **Interrupción**/VAD, tiempo a primer audio p50/p95, costo por **Turno** o "no disponible", tasa de error y traza OTel) y tres límites honestos.
- [x] Secciones en ambos idiomas: qué es, demo, cómo se evalúa (y qué NO prueba), arquitectura, quick start verificable, tests/CI/observabilidad, despliegue (pendiente de activación), límites y próximos pasos, documentación; el detalle extenso puede vivir en `docs/` para que la primera pantalla sea legible.
- [x] Tabla de resultados generada desde los resultados crudos JSON entre marcadores (inicio y fin) por un script del repositorio; una prueba falla si cualquiera de los dos README difiere de la tabla generada o si aparece una cifra de resultados no trazable a un JSON.
- [x] `docs/portafolio.md` actualizado con resultados y enlaces (ES/EN), manteniendo el placeholder explícito de demo pública sin inventar URL.
- [x] Prueba de documentación ampliada: enlaces relativos válidos en ambos README y en `docs/*`/`docs/adr/*`/`docs/demo/*`, ADRs 0008 y 0009 enlazados, glosario actualizado, vídeo, póster y subtítulos, cobertura de variables de `.env.example`, `docker-compose.yml` y README, y frases de estado "pendiente de activación".
- [x] Revisión contra el sistema real: sin funciones inexistentes ni promesas de "producción"; `pytest` (incluida la prueba de documentación) y el resto de la suite en verde.

## Comments

**2026-12-23 - Completado.** Commit `5556a28` (merge `c80f17d`). `README.md` (ES) y `README.en.md` (EN) enlazados, con video, tabla de resultados generada desde los JSON crudos entre marcadores (`python -m evals tabla-resultados`; `--verificar` y tests fallan si hay drift), tres limites honestos arriba, secciones que/que no prueba, arquitectura, quick start, tests/CI/observabilidad y documentacion; detalle movido a `docs/configuracion.md` y `docs/funcionalidades.md`; `docs/portafolio.md` actualizado. Tests nuevos `test_tabla_resultados.py` y `test_documentacion_en.py`; suite y verificaciones verdes (la tabla se regenero tras las corridas reales en commits posteriores de 06/07).
