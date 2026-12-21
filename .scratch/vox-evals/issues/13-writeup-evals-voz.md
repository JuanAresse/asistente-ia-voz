# 13: Borrador de write-up ES + resumen EN (sin publicar)

**What to build:** Un borrador de artículo técnico en español («Cómo medí barge-in y latencia en mi asistente de voz») con resumen en inglés, apoyado en 2–3 hallazgos trazables a los resultados crudos, listo para que el propietario decida si lo publica.

**Blocked by:** 10 — README EN/ES con resultados y límites arriba

**Status:** ready-for-agent

- [ ] `docs/writeup-evals-voz.md` con 800–1.200 palabras en español: qué se midió y por qué, cómo se armó la suite (bancos, **Proveedor falso**, corridas reales), 2–3 hallazgos concretos y trazables a los resultados crudos (por ejemplo comportamiento del corte en la **Interrupción**, aciertos de tool calling y límites del VAD o de la **Memoria**), decisiones de diseño con sus trade-offs y límites honestos.
- [ ] Resumen en inglés de 150–250 palabras al final o al inicio del mismo documento.
- [ ] Cada cifra cita el resultado crudo del que sale (archivo, fecha, commit, modo, N); ninguna cifra nueva que no esté en los JSON versionados.
- [ ] Enlazado desde la sección de documentación de ambos README; no se publica en ninguna red ni se anuncia (publicación = decisión pendiente del owner).
