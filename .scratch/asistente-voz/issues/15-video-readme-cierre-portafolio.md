# 15: Vídeo de muestra, README y cierre de portafolio

**What to build:** Un reclutador entiende Vox en minutos: el README presenta el proyecto con un vídeo de muestra (2–4 min, con voz y subtítulos) que recorre la configuración de **Clave**, un **Turno** en **Pulsar para hablar**, **Manos libres** con **Interrupción**, las **Herramientas**, la **Memoria** y el **Panel de memoria**, el cambio de idioma y una pincelada de arquitectura; además encuentra el diagrama, cómo ejecutarlo, cómo correr las pruebas, `.env.example` y enlaces al glosario, los ADRs y la especificación.

**Blocked by:** 05 — Despliegue público y CD; 13 — Acabado bilingüe y accesible; 14 — Endurecimiento: errores, reconexión, seguridad y observabilidad

**Status:** ready-for-agent

- [ ] Vídeo de muestra grabado con el guion aprobado, con voz y subtítulos, incrustado o enlazado al inicio del README.
- [ ] README completo y verificado contra el sistema real: descripción, URL pública, vídeo, funcionalidades, arquitectura con diagrama, stack, ejecución con Docker Compose, variables de entorno, pruebas, CI/CD, estructura del repositorio, decisiones (ADRs), glosario y licencia.
- [ ] `.env.example` al día y verificado con un arranque limpio; instrucciones reproducibles por alguien ajeno al proyecto.
- [ ] Enlaces a los ADRs, `GLOSSARY.md` y `.scratch/asistente-voz/spec.md` funcionando.
- [ ] Revisión final del despliegue público: onboarding BYOK, **Turno** de voz real y smoke test en verde; CI en verde en `main`.
- [ ] Descripción corta del proyecto para CV/LinkedIn con enlaces al repositorio y a la demo.
