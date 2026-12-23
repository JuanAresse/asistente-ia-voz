# 12: Runbook final de activación, wizard DonWeb/OpenCode Console y checklist deploy-ready

**What to build:** El cierre deploy-ready: `docs/deploy.md` con el runbook de activación ordenado y el resultado del smoke local, un wizard bash interactivo para los pasos humanos (DonWeb, OpenCode Console, DNS, firewall, `.env.production`, GitHub Actions) validado estáticamente y sin ejecutar, y el checklist final que separa lo verificado en local de lo pendiente de servicios pagos.

**Blocked by:** 09 — OTel GenAI de Memoria, traza de ejemplo y ADR 0009; 10 — README EN/ES con resultados; 11 — Smoke test local reproducible del stack de producción

**Status:** ready-for-agent

- [x] `docs/deploy.md` con runbook de activación final ordenado (etapas, valores que se capturan, dónde se guardan, verificación, rollback), coherente con los scripts y la configuración real del repositorio; incluye el resultado del smoke local, la referencia al wizard y la configuración OTel opcional.
- [x] Wizard bash interactivo (según la skill wizard) que guía al propietario por: contratación del Cloud Server y dominio en DonWeb, SSH propio, DNS, firewall 80/443 y SSH restringido, preparación del servidor, creación de `.env.production` con permisos 600, cuenta de OpenCode Console con saldo y límite de gasto, clave de servicio `oc_sk_...`, secretos y variables de GitHub, activación de `DEPLOY_ENABLED` y verificación pública; captura secretos sin imprimirlos ni dejarlos en el historial, es idempotente en `.env` y no se ejecuta al validarlo.
- [x] Validación estática del wizard (`bash -n` y `shellcheck` si está disponible), trazabilidad de que cada valor capturado aterriza donde se indica y que cada nombre de secreto coincide con el workflow de despliegue; documentado cómo ejecutarlo.
- [x] Checklist final deploy-ready: marca lo verificado en local (tests, evals, OTel, README EN/ES, smoke de producción local) y deja sin marcar lo pendiente de servicios pagos (DonWeb, dominio, créditos Console, DNS, secretos, deploy, smoke público, URL pública, verificación manual y Turno real), con estado "pendiente de activación" visible en README y docs.
- [x] Verificación final: `.env` y `.env.production` siguen ignorados por Git, no hay secretos en archivos versionados, todos los enlaces de la documentación son válidos y la suite completa (backend, frontend, E2E y evals deterministas) está en verde.

## Comments

**2026-12-23 - Completado.** Commits `f4a13ad`, `d8660d7`, `8500fb4` (merge `0dc790c`). `docs/deploy.md` con runbook de activacion ordenado (9 etapas: DonWeb, SSH, DNS, firewall, preparacion, `.env.production`, OpenCode Console, GitHub, verificacion/rollback), enlace al smoke local, `docs/observabilidad.md` y wizard; checklist final separado en 13.1 verificado en local/CI-config y 13.2 pendiente de servicios pagos/credenciales (DonWeb, dominio, creditos y clave `oc_sk_...` de OpenCode Console, DNS/firewall, deploy, smoke publico, URL y verificacion manual). Wizard `scripts/wizard_activacion_vox.sh` (9 etapas, secretos con entrada oculta, `.env.production` idempotente, `gh secret/variable`, sin ejecutar) validado con `bash -n` (`shellcheck` no instalado: skip documentado en test); `.gitattributes` fuerza `eol=lf` en `*.sh`; test `test_despliegue_documentacion.py`. 33 passed, 1 skipped y ruff/mypy/`smoke --solo-validar` verdes.
