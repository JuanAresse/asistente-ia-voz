# 04: Banco y eval de memoria (30 escenarios)

**What to build:** El banco `memoria` de 30 escenarios que cubre el ciclo de vida del **Recuerdo** y su aislamiento por **Perfil**, ejecutado contra PostgreSQL con pgvector y el **Proveedor falso**, con exactitud por categoría, latencia de inyección y contaminación entre **Perfiles**.

**Blocked by:** 02 — Arnés de evals de voz (tracer bullet), esquema de bancos y ADR 0008

**Status:** ready-for-agent

- [x] Banco `memoria` v1 con 30 escenarios, manifiesto y SHA-256: guardar explícito vía **Herramienta** `recuerdo` (4), guardar automático vía extracción estructurada (5), actualizar preferencia (5), contradecir (4), olvidar (4), aislar **Perfiles** (4) y fallback sin embeddings (4).
- [x] Los escenarios de contradecir y actualizar verifican que se actualiza el **Recuerdo** existente sin duplicarlo; los de olvidar cubren «olvida que…» y baja por extracción; los de aislamiento usan dos **Perfiles** con **Recuerdos** parecidos y exigen cero fugas en la API y en el prompt; los de fallback cubren capacidad ausente, fallo del **Proveedor** y vector vacío, exigen **Recuerdos** recientes dentro del presupuesto de tokens y **Turno** completado.
- [x] Cada escenario es verificable de forma determinista en el estado final de la base de datos y en el prompt recibido por el **Proveedor falso**; el grader se prueba con escenarios que deben fallar.
- [x] Métricas globales y por categoría: exactitud con N e IC 95 % de Wilson, contaminación entre **Perfiles** (esperada 0), duplicados o contradicciones residuales (esperados 0), latencia de inyección (desde el inicio de la recuperación hasta el prompt listo) p50/p95 y tasa de error.
- [x] Corrida determinista completa con resultado crudo JSON versionado y tabla para `docs/evaluacion-voz.md`; cualquier bug de dominio que revele un escenario se documenta como fallo o se corrige en un cambio explícito, sin retocar la expectativa para "pasar".
- [x] Validación offline del banco en tests/CI; confirmación de P2 registrada para reutilización por P4 (hasta 20 escenarios, MIT, atribución y hash).

## Comments

**2026-12-23 - Completado.** Commits `88c4e1d`, `432020b`, `6dde5f1`, `e932d16` (merge `942b892`). Banco `memoria` v1 con 30 escenarios (guardar_explicito 4, guardar_automatico 5, actualizar_preferencia 5, contradecir 4, olvidar 4, aislar_perfiles 4, fallback_sin_embeddings 4) y manifiesto SHA-256 `c6b4da10ca931d96f113c4ae3ac369d7f03e51a3f8893b90c2fd014caa31a8ce`. Corrida fake 30/30 (100 %, IC [88.7, 100.0]) en `20261222-001136-memoria-fake.json`; contaminacion entre Perfiles 0; duplicados residuales 0; latencia de inyeccion p50 701.66 / p95 909.19 ms. Confirmacion P2 para P4 registrada. Suite en su rama: 416 passed; sin cambios de dominio (no aparecieron bugs).
