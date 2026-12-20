# 02: Proveedor y Clave (BYOK)

**What to build:** Sin **Clave** configurada, la app muestra una pantalla de onboarding que guía a elegir el **Proveedor** (OpenAI por defecto o compatible con OpenAI), la URL base, los modelos, las voces y la **Clave**; la valida contra el **Proveedor** y, si es correcta, entra en la cabina. El visitante decide si su **Clave** se recuerda solo en la pestaña o en el navegador, puede cambiarla en Ajustes y la **Clave** nunca se persiste en el servidor, la base de datos ni los logs. En autoalojamiento, una **Clave** en `.env` evita el onboarding.

**Blocked by:** 01 — Fundación ejecutable: monorepo, Docker Compose, CI y Perfil anónimo

**Status:** ready-for-agent

- [x] `POST /api/provider/validate` comprueba la **Clave** con una llamada mínima al chat del **Proveedor** y devuelve las capacidades (chat, stt, tts, embeddings, búsqueda web nativa) o un error tipificado (`clave_invalida`, `sin_saldo`, `limite_velocidad`, `proveedor_no_disponible`, `tiempo_agotado`).
- [x] Onboarding en español e inglés: preset OpenAI y personalizado; modelos con valores por defecto; elección de persistencia de la **Clave** (pestaña o navegador); errores traducidos; imposible continuar si la validación falla.
- [x] Con la **Clave** guardada, recargar (en la pestaña o el navegador según la elección) entra directamente en la cabina; Ajustes permite cambiar proveedor, URL base, modelos, voces y **Clave**.
- [x] Con `OPENAI_API_KEY` (u homóloga) en el entorno, la app usa la **Clave** de servidor (`clave_origen = servidor`) y no pide **Clave** en la interfaz.
- [x] La **Clave** no aparece en base de datos, ficheros ni logs capturados en pruebas; los errores del **Proveedor** no la exponen.
- [x] Pruebas de la costura 1 contra el **Proveedor falso**: validación correcta, cada error tipificado, capacidades y redacción de la **Clave** en logs.
- [x] Pruebas Vitest del store de configuración: persistencia en pestaña frente a navegador.

## Comments

**2026-12-20 — Completado.** Backend: `POST /api/provider/validate`, `GET /api/provider/defaults`, adaptador OpenAI con mapeo de errores (incluido `insufficient_quota` → `sin_saldo`), `ProveedorConfig` con `clave` como `SecretStr` y `capacidades_declaradas` para proveedores personalizados; tests con `FakeProvider`. Frontend: onboarding BYOK, Ajustes, store con persistencia pestaña/navegador y capacidades, i18n es/en. Arreglos de revisión aplicados encima.

**Nota:** la **Clave** de servidor (`OPENAI_API_KEY`) se detecta aquí (`clave_origen = servidor`) pero su consumo real en las llamadas del pipeline llega en el ticket 03 (`session.init` / resolución de **Proveedor** por petición).
