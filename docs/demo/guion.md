# Vídeo de muestra de Vox — Guion, storyboard y grabación

**Duración:** 2–4 minutos (la versión incluida dura **3:08** / 188 s, 4,6 MB, 1280×720). **Idioma:** español, con voz en off y subtítulos incrustados + pista WebVTT.

**Archivos:**

- Vídeo: [`vox-demo.mp4`](vox-demo.mp4)
- Portada/póster: [`vox-demo-poster.png`](vox-demo-poster.png)
- Subtítulos: [`vox-demo.es.vtt`](vox-demo.es.vtt) y [`vox-demo.es.srt`](vox-demo.es.srt)
- Portada y diapositiva de arquitectura usadas en la grabación: [`portada.html`](portada.html) · [`arquitectura.html`](arquitectura.html)

## Decisión de grabación (2026-12-20)

El vídeo es una **grabación real y reproducible de la aplicación** ejecutándose en local con el **Proveedor falso** incluido en el repositorio para pruebas/E2E (`backend/tests/fake_provider_server.py` y stub local de Open-Meteo), sin credenciales externas. No se ha inventado un vídeo ni se ha simulado una URL pública: la demo pública sigue pendiente de activación por el propietario (Cloud Server de DonWeb con Docker Compose + Caddy; ver [`../deploy.md`](../deploy.md)).

- **Voz:** voz sintetizada en español con el sintetizador SAPI de Windows (`Microsoft Helena Desktop`) leyendo el guion aprobado, para que el vídeo sea reproducible sin depender de una grabación humana. El guion queda listo para sustituir la voz por una locución humana si se desea.
- **Subtítulos:** incrustados en la imagen y exportados como `vox-demo.es.vtt` / `vox-demo.es.srt`.
- **Contenido mostrado:** la app real (onboarding BYOK, **Pulsar para hablar**, **Manos libres** con **Interrupción** usando un WAV de entrada con voz y silencios en el micrófono falso de Chromium, **Herramientas**, **Memoria** y **Panel de memoria**, cambio de idioma y diapositiva de arquitectura). Las respuestas del asistente son las guionizadas por el Proveedor falso; en la interfaz se ve la URL base local del Proveedor y el pie «Tu Clave».
- **Transparencia:** la portada, la diapositiva de arquitectura y este documento indican que la grabación usa el Proveedor falso local. El vídeo no aparenta ser una sesión contra OpenAI real ni una demo pública activa.
- **Bloqueo externo restante:** la demo pública real en DonWeb y su verificación manual con la **Clave** del servidor de OpenCode Console no pueden hacerse sin los servicios pagos y las credenciales del propietario; quedan documentadas como pendientes en [`../deploy.md`](../deploy.md) y en el ticket 15.

## Guion aprobado y storyboard

| # | Escena | Acción en pantalla | Voz en off / subtítulos |
|---|---|---|---|
| 0 | **Portada** | Diapositiva `portada.html`: orbe de Vox, título y nota de grabación reproducible con Proveedor falso. | «Vox: un asistente de inteligencia artificial por voz, hecho como sistema real de portafolio.» |
| 1 | **Configuración de Clave (BYOK)** | Pantalla de onboarding «Conecta tu Proveedor». Se escribe una Clave de demo (`sk-demo-vox`, no real), se muestra la elección de persistencia y se pulsa **Validar y continuar** hasta entrar en la cabina. | «Al entrar, Vox pide tu propia Clave. Es BYOK: la clave viaja por HTTPS, se valida contra el Proveedor y nunca se guarda en el servidor, la base de datos ni los logs. Podemos elegir OpenAI o un Proveedor compatible, ajustar modelos y voces, y decidir si la Clave se recuerda solo en esta pestaña o en el navegador. Escribimos la Clave, pulsamos Validar y continuar, y entramos en la cabina.» |
| 2 | **Turno en Pulsar para hablar** | En la cabina se mantiene pulsado **Hablar**, se ve **Escuchando**, se suelta y aparecen la **Transcripción** («¿Qué hora es?»), la actividad de la Herramienta **Hora y fecha** y la respuesta en streaming de Vox. | «En la cabina, mantenemos pulsado Hablar y preguntamos: ¿Qué hora es? Vox muestra la Transcripción, ejecuta la Herramienta Hora y fecha, piensa y responde en voz alta mientras el texto aparece en streaming. El pipeline completo —voz a texto, modelo de lenguaje y texto a voz— corre en el backend detrás de adaptadores compatibles con OpenAI.» |
| 3 | **Manos libres e Interrupción** | Se pulsa **Manos libres** y se ve el deslizador de **Silencio de cierre**. El micrófono falso reproduce una primera frase; Vox empieza a responder y, cuando llega la segunda frase, se produce la **Interrupción**: se corta la respuesta anterior, queda como **Turno** interrumpido y la nueva frase se procesa como **Turno** nuevo. | «Con Manos libres, el detector de voz sabe cuándo empezamos a hablar y cuándo terminamos, tras el Silencio de cierre, que podemos ajustar. Si hablamos mientras Vox responde, se activa la Interrupción: el audio se corta al instante, lo que Vox alcanzó a decir se guarda como Turno interrumpido y nuestra nueva frase se procesa como un Turno nuevo.» |
| 4 | **Herramientas** | Se vuelve a **Pulsar para hablar**. Un **Turno** pide clima en Madrid y abrir una web: aparecen las actividades **Clima** y **Abrir web** y la tarjeta de **Acción de navegador** con el enlace. Otro **Turno** crea un **Temporizador** de cinco segundos con etiqueta «Pasta»; al vencer aparece el toast **Temporizador** y se anuncia el aviso. | «Vox usa Herramientas reales: consulta el clima con Open-Meteo, abre una web en una pestaña nueva validando la URL, y crea Temporizadores o Recordatorios. En un mismo Turno el modelo puede encadenar varias llamadas; la interfaz muestra cada Herramienta en tiempo real, y cuando vence un Temporizador recibimos un toast y un aviso en voz alta.» |
| 5 | **Memoria y Panel de memoria** | Un **Turno** pide recordar el nombre, apuntar una nota y añadir leche a la lista de la compra: se ven las herramientas **Recuerdo**, **Notas** y **Listas**. Se abre el **Panel de memoria**, se muestran las pestañas **Recuerdos**, **Conversaciones**, **Notas**, **Listas** y **Avisos** con los datos recién creados. | «La Memoria es por Perfil y sobrevive entre sesiones. Después de cada Turno, Vox extrae Recuerdos con embeddings en pgvector y los usa en conversaciones futuras; también guarda Notas y Listas. En el Panel de memoria vemos los Recuerdos, las Conversaciones con sus Turnos, las Notas, las Listas y los Avisos, y podemos editarlos, exportar toda la Memoria en JSON o borrarla con confirmación.» |
| 6 | **Cambio de idioma** | Se cambia el idioma de conversación a inglés y la interfaz a inglés. La cabina pasa a **Idle** / **Talk** y se hace un **Turno** corto en inglés («Hello Vox» → «Hello! I am Vox.»). | «El idioma de conversación es independiente del idioma de la interfaz. Cambiamos la interfaz a inglés y la conversación a inglés: Vox escuchará con el idioma correcto y responderá con la voz configurada para ese idioma.» |
| 7 | **Arquitectura y cierre** | Diapositiva `arquitectura.html` con navegador, backend FastAPI, PostgreSQL + pgvector, Proveedor BYOK, Docker Compose y GitHub Actions; pie con el repositorio y aviso de demo pública pendiente de activación. | «La arquitectura separa el frontend React y el backend FastAPI. El navegador captura el audio, detecta la Interrupción y reproduce la respuesta; el backend orquesta STT, modelo, Herramientas y TTS con la Clave del Usuario, guarda la Memoria en PostgreSQL con pgvector y nunca persiste la Clave. Docker Compose levanta todo en local, y GitHub Actions valida lint, tipos, pruebas, E2E y la build de imágenes en cada cambio. El código, el guion y este vídeo reproducible están en el repositorio.» |

## Cómo regenerar el vídeo (reproducible, sin credenciales)

Requisitos: Docker/PostgreSQL para el backend, Python 3.13 con `backend/.venv`, Node 22 con `frontend/node_modules` y Playwright Chromium instalado, PowerShell con voces SAPI de Windows (para la locución sintética) y un `ffmpeg` completo con `libx264`/AAC/`libass` (por ejemplo, el binario de `imageio-ffmpeg` o una instalación del sistema) indicado en la variable `FFMPEG_BIN`.

1. Arranca PostgreSQL con pgvector y aplica las migraciones (`alembic upgrade head`). El stack local del ticket usa `vox-test-db` en el puerto 5433 o el `docker compose up` del proyecto.
2. Levanta los servicios falsos de la demo (Proveedor falso con TTS largo + Open-Meteo falso):

   ```bash
   PYTHONPATH=backend backend/.venv/Scripts/python.exe scripts/demo/fake_services.py
   # Linux/macOS: PYTHONPATH=backend backend/.venv/bin/python scripts/demo/fake_services.py
   ```

3. Compila el frontend (`cd frontend && npm run build`) y levanta el backend **sin `OPENAI_API_KEY`** (para que se muestre el onboarding BYOK) apuntando al Proveedor falso y al stub de Open-Meteo:

   ```bash
   cd backend
   # PowerShell:
   $env:DATABASE_URL="postgresql+asyncpg://vox:vox@localhost:5433/vox"
   $env:OPENAI_BASE_URL="http://127.0.0.1:8787/v1"
   $env:OPENAI_API_KEY=""
   $env:CORS_ORIGINS="http://127.0.0.1:4173"
   $env:OPEN_METEO_GEOCODING_URL="http://127.0.0.1:8788/v1/search"
   $env:OPEN_METEO_FORECAST_URL="http://127.0.0.1:8788/v1/forecast"
   .venv/Scripts/uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```

4. Levanta el frontend compilado: `cd frontend && npx vite preview --host 127.0.0.1 --port 4173 --strictPort`.
5. Ejecuta la grabación y composición (genera voz con SAPI, graba cada escena con Playwright, sintetiza subtítulos VTT/SRT, incrusta subtítulos y escribe el MP4):

   ```bash
   cd frontend
   FFMPEG_BIN=/ruta/a/ffmpeg npm run demo:record
   # Equivale a: FFMPEG_BIN=/ruta/a/ffmpeg node scripts/grabar-demo.mjs
   # PowerShell: $env:FFMPEG_BIN="C:\ruta\a\ffmpeg.exe"; npm run demo:record
   ```

   En Linux/macOS exporta las mismas variables del paso 3 con `export` en lugar de `$env:`.

El script guarda los archivos finales en `docs/demo/` y los intermedios en la carpeta temporal del sistema; no necesita ninguna credencial externa ni red. Las escenas grabadas duran: portada 8,8 s, clave 29,4 s, pulsar para hablar 25,2 s, manos libres 23,6 s, herramientas 23,6 s, memoria 27,4 s, idioma 15,4 s y arquitectura 34,8 s.
