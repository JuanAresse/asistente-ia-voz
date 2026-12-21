# 05: Eval de Interrupción y Manos libres (VAD, corte de TTS y contexto)

**What to build:** Una evaluación reproducible en Chromium headless con WAV etiquetados que mide el comportamiento real de **Manos libres** y la **Interrupción**: falsos positivos y negativos del VAD, tiempos de detección y de corte del TTS, y si el **Turno** siguiente conserva el contexto del interrumpido.

**Blocked by:** 02 — Arnés de evals de voz (tracer bullet), esquema de bancos y ADR 0008

**Status:** ready-for-agent

- [ ] WAV etiquetados en el repositorio (sin PII; voz sintetizada y ruido generados por script reproducible) con JSON de etiquetas por intervalos de voz y silencio: se reutilizan los dos WAV existentes (manos libres e interrupción) y se agregan silencio puro, ruido sin voz, voz corta o susurro y voz en inglés.
- [ ] Banco `interrupcion` v1 con manifiesto y SHA-256: manos libres básico con **Silencio de cierre** de 500, 900 y 2000 ms, escenarios sin voz (posibles falsos positivos), **Interrupción** durante `hablando` y durante `pensando`, y conservación de contexto en el **Turno** siguiente.
- [ ] Arnés de navegador (comando reproducible en el frontend) que corre contra app compilada, backend real y **Proveedor falso** guionizado, reproduce cada WAV por el micrófono falso y guarda un resultado crudo JSON con fecha, commit, condiciones (Chromium headless, máquina, N) y resultado por escenario.
- [ ] Métricas: falsos positivos y negativos del VAD, error de tiempo de detección de inicio y de envío tras el fin de voz (con N y p50/p95), tiempo desde el inicio de voz etiquetado hasta que la reproducción se detiene en el cliente y hasta que el backend recibe o persiste la cancelación, porcentaje de interrupciones con audio detenido, **Turno** persistido como `interrumpido` con el texto alcanzado y porcentaje de **Turnos** siguientes cuyo prompt incluye el **Turno** interrumpido y cuya respuesta usa ese contexto.
- [ ] Los criterios funcionales (se detuvo sí/no, se conservó contexto sí/no, estado `interrumpido` sí/no) son binarios y estables; los tiempos se publican como p50/p95 con las condiciones del entorno headless.
- [ ] Pruebas unitarias del VAD puro con secuencias etiquetadas de probabilidad (silencio, habla corta, habla válida, reanudación antes del cierre y cierres de 500/900/2000 ms) que verifican eventos y tiempos.
- [ ] El comando de eval se ejecuta en CI (job E2E o job propio) y el resultado determinista se versiona para el reporte de `docs/evaluacion-voz.md`.
