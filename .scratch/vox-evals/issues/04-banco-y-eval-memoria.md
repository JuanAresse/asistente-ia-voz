# 04: Banco y eval de memoria (30 escenarios)

**What to build:** El banco `memoria` de 30 escenarios que cubre el ciclo de vida del **Recuerdo** y su aislamiento por **Perfil**, ejecutado contra PostgreSQL con pgvector y el **Proveedor falso**, con exactitud por categoría, latencia de inyección y contaminación entre **Perfiles**.

**Blocked by:** 02 — Arnés de evals de voz (tracer bullet), esquema de bancos y ADR 0008

**Status:** ready-for-agent

- [ ] Banco `memoria` v1 con 30 escenarios, manifiesto y SHA-256: guardar explícito vía **Herramienta** `recuerdo` (4), guardar automático vía extracción estructurada (5), actualizar preferencia (5), contradecir (4), olvidar (4), aislar **Perfiles** (4) y fallback sin embeddings (4).
- [ ] Los escenarios de contradecir y actualizar verifican que se actualiza el **Recuerdo** existente sin duplicarlo; los de olvidar cubren «olvida que…» y baja por extracción; los de aislamiento usan dos **Perfiles** con **Recuerdos** parecidos y exigen cero fugas en la API y en el prompt; los de fallback cubren capacidad ausente, fallo del **Proveedor** y vector vacío, exigen **Recuerdos** recientes dentro del presupuesto de tokens y **Turno** completado.
- [ ] Cada escenario es verificable de forma determinista en el estado final de la base de datos y en el prompt recibido por el **Proveedor falso**; el grader se prueba con escenarios que deben fallar.
- [ ] Métricas globales y por categoría: exactitud con N e IC 95 % de Wilson, contaminación entre **Perfiles** (esperada 0), duplicados o contradicciones residuales (esperados 0), latencia de inyección (desde el inicio de la recuperación hasta el prompt listo) p50/p95 y tasa de error.
- [ ] Corrida determinista completa con resultado crudo JSON versionado y tabla para `docs/evaluacion-voz.md`; cualquier bug de dominio que revele un escenario se documenta como fallo o se corrige en un cambio explícito, sin retocar la expectativa para "pasar".
- [ ] Validación offline del banco en tests/CI; confirmación de P2 registrada para reutilización por P4 (hasta 20 escenarios, MIT, atribución y hash).
