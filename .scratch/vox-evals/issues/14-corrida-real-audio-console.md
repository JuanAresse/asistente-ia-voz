# 14: Corrida real completa con audio real (OpenCode Console, créditos) — opcional

**What to build:** La corrida real opcional de la suite con audio real (STT y TTS de OpenCode Console, chat y embeddings reales) para publicar latencias, costo y tasa de error con voz real, una vez que el propietario cargue créditos y cree la clave de servicio. No bloquea el estado deploy-ready.

**Blocked by:** 06 — Corrida real con OpenCode Go; 07 — Eval de latencia y costo + reporte consolidado; y externo: créditos y clave de servicio de OpenCode Console definidos por el propietario.

**Status:** ready-for-human

- [ ] Requiere que el propietario cargue créditos en OpenCode Console, fije un límite de gasto y cree una clave de servicio `oc_sk_...` con permisos de modelos; la clave se usa solo desde el entorno o un archivo local ignorado y nunca se imprime ni se versiona.
- [ ] Ejecutar en modo `opencode-console` con presupuesto máximo: una muestra acotada de tool calling con audio real (por ejemplo 12–20 casos del banco que impliquen STT + chat + herramientas + TTS) y el banco de latencia y costo con el **Turno** completo real (tiempo a primer audio, STT/LLM/TTS p50/p95, costo por **Turno** con precios verificados y fecha de la tabla, tasa de error).
- [ ] Guardar resultados crudos JSON y actualizar `docs/evaluacion-voz.md` (y la tabla del README si corresponde) con condiciones: modelos (chat, STT, TTS, embeddings), fecha, commit, N, créditos consumidos y límites.
- [ ] Si los créditos o la clave no existen, el ticket permanece abierto con estado "pendiente de créditos OpenCode Console" y el comando reproducible documentado; no se simulan resultados reales de audio.
