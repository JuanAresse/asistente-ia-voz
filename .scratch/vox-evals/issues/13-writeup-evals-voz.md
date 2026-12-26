# 13: Borrador de write-up ES + resumen EN (sin publicar)

**What to build:** Un borrador de artículo técnico en español («Cómo medí barge-in y latencia en mi asistente de voz») con resumen en inglés, apoyado en 2–3 hallazgos trazables a los resultados crudos, listo para que el propietario decida si lo publica.

**Blocked by:** 10 — README EN/ES con resultados y límites arriba

**Status:** resolved

- [x] `docs/writeup-evals-voz.md` con 800–1.200 palabras en español: qué se midió y por qué, cómo se armó la suite (bancos, **Proveedor falso**, corridas reales), 2–3 hallazgos concretos y trazables a los resultados crudos (por ejemplo comportamiento del corte en la **Interrupción**, aciertos de tool calling y límites del VAD o de la **Memoria**), decisiones de diseño con sus trade-offs y límites honestos.
- [x] Resumen en inglés de 150–250 palabras al final o al inicio del mismo documento.
- [x] Cada cifra cita el resultado crudo del que sale (archivo, fecha, commit, modo, N); ninguna cifra nueva que no esté en los JSON versionados.
- [x] Enlazado desde la sección de documentación de ambos README; no se publica en ninguna red ni se anuncia (publicación = decisión pendiente del owner).

## Comments

**2026-12-23 - Completado.** Commits `2b5ead3`, `45079e5`, `b62f946`, `1d6ba90` (merges `f776b64`, `c07343b`). `docs/writeup-evals-voz.md`: articulo ES de ~1.05-1.17k palabras (dentro de 800-1.200) + resumen EN de ~223-238 palabras (150-250), titulo «Como medi barge-in y latencia en mi asistente de voz», borrador sin publicar; hallazgos trazables a los JSON crudos: tool calling real 64/100 equivalencia vs 22/100 literal (costo USD 0.06038930), Memoria real 8/30 vs 2/30, 0 contaminacion y 3 duplicados residuales (USD 0.05018211), Interrupcion/Manos libres 9/9 con FP 0 y FN 1 documentado, latencia fake p50/p95 2397.1/3038.5 ms y latencia real opencode-go 30/30 con primer audio p50 4985.3 / p95 10137.9 ms y costo real USD 0.01688103 medido (0.0204609 total), costo real acumulado de las tres corridas USD 0.13103231; OTel 14 spans; trade-offs y limites (audio real pendiente de creditos Console). Test `test_writeup_documentacion.py` valida extension, resumen EN y cifras contra los JSON; enlazado desde README ES/EN. Sin publicar.

**2026-12-26 - Publicado y sincronizado.** El owner publicó el write-up en LinkedIn el 26/12/2026 (post corto con enlace al documento); se sincronizaron `docs/writeup-evals-voz.md`, `README.md` y `README.en.md` (estado "publicado") y `test_writeup_documentacion.py`.