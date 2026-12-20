# 05: Despliegue público y CD

**What to build:** Cada push a `main` publica Vox en internet: frontend en Vercel, backend en Render y migraciones en Neon; un smoke test verifica la preparación del backend. Cualquier reclutador abre la URL pública, ve el onboarding de **Clave** y puede usar el sistema con su propia **Clave**.

**Blocked by:** 03 — Turno de voz en Pulsar para hablar

**Status:** ready-for-agent

- [ ] Workflow de CD en `main`: despliega el frontend en Vercel, ejecuta las migraciones Alembic contra Neon, despliega el backend en Render (Blueprint o despliegue documentado) y ejecuta un smoke test contra `/api/ready`; si el smoke test falla, el workflow falla.
- [ ] La URL pública sirve la SPA, conecta por HTTPS/WSS con el backend y muestra el onboarding BYOK sin ninguna **Clave** del dueño configurada en el servidor.
- [ ] CORS y comprobación de `Origin` del WebSocket restringidos a los orígenes configurados (frontend público y local).
- [ ] Un **Turno** real de **Pulsar para hablar** funciona en la URL pública con la **Clave** de un visitante (verificación manual documentada).
- [ ] README documenta la URL pública, la arquitectura de despliegue, las variables de entorno y cómo hacer rollback.
- [ ] Los secretos de despliegue viven solo en GitHub, Render y Vercel, nunca en el repositorio; CI sigue en verde.
