# 10: README EN/ES con resultados y límites arriba + verificación anti-invención

**What to build:** Un `README.md` en español y un `README.en.md` en inglés, enlazados entre sí, con la tabla de resultados y tres límites honestos en la primera pantalla; la tabla se genera desde los resultados crudos y una prueba falla si el README y los JSON se desincronizan.

**Blocked by:** 07 — Eval de latencia y costo + reporte; 09 — OTel GenAI de Memoria, traza de ejemplo y ADR 0009

**Status:** ready-for-agent

- [ ] `README.md` (ES) y `README.en.md` (EN) completos y equivalentes, con enlace cruzado visible; primera pantalla: una frase de qué es, vídeo con subtítulos, tabla de resultados (4–8 filas con N, resultado y condiciones/modo: tool calling, **Memoria**, **Interrupción**/VAD, tiempo a primer audio p50/p95, costo por **Turno** o "no disponible", tasa de error y traza OTel) y tres límites honestos.
- [ ] Secciones en ambos idiomas: qué es, demo, cómo se evalúa (y qué NO prueba), arquitectura, quick start verificable, tests/CI/observabilidad, despliegue (pendiente de activación), límites y próximos pasos, documentación; el detalle extenso puede vivir en `docs/` para que la primera pantalla sea legible.
- [ ] Tabla de resultados generada desde los resultados crudos JSON entre marcadores (inicio y fin) por un script del repositorio; una prueba falla si cualquiera de los dos README difiere de la tabla generada o si aparece una cifra de resultados no trazable a un JSON.
- [ ] `docs/portafolio.md` actualizado con resultados y enlaces (ES/EN), manteniendo el placeholder explícito de demo pública sin inventar URL.
- [ ] Prueba de documentación ampliada: enlaces relativos válidos en ambos README y en `docs/*`/`docs/adr/*`/`docs/demo/*`, ADRs 0008 y 0009 enlazados, glosario actualizado, vídeo, póster y subtítulos, cobertura de variables de `.env.example`, `docker-compose.yml` y README, y frases de estado "pendiente de activación".
- [ ] Revisión contra el sistema real: sin funciones inexistentes ni promesas de "producción"; `pytest` (incluida la prueba de documentación) y el resto de la suite en verde.
