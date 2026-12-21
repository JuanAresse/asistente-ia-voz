Status: ready-for-agent

# Vox — Especificación del sistema final

## Problem Statement

Un reclutador que evalúa a un desarrollador necesita comprobar en minutos si sabe construir un producto de IA real, no una maqueta. Hoy no existe una pieza de portafolio que le permita **hablar por voz** con un asistente, verlo interrumpirse y responder, usar herramientas, recordar información entre conversaciones y hacer todo eso en dos idiomas, en una URL pública y sin fricción: la demo pública usa una **Clave** del servidor con créditos acotados de OpenCode Console (decidido en el ADR 0006; el visitante no aporta ninguna) y conserva BYOK para autoalojamiento.

Del lado del **Usuario**, las interfaces de voz actuales suelen ser o demos cerradas que no hacen nada real, o asistentes que exigen registro, no muestran lo que ocurre por dentro ni permiten controlar qué recuerdan. Y para quien construye el portafolio, un proyecto así debe además demostrar criterio de ingeniería: arquitectura clara, pruebas, CI/CD, seguridad de secretos, accesibilidad y documentación de decisiones.

## Solution

**Vox** es una aplicación web de voz en la que el **Usuario** mantiene **Conversaciones** habladas con un asistente de IA:

- **Voz completa y real**: el navegador captura el micrófono con detección de voz (Silero VAD) y el backend ejecuta el pipeline voz a texto → modelo de lenguaje → texto a voz detrás de adaptadores compatibles con la API de OpenAI. El **Usuario** puede hablar en **Pulsar para hablar** o en **Manos libres**, interrumpir a Vox en cualquier momento (**Interrupción**) y ver la **Transcripción** y el estado en tiempo real.
- **Herramientas**: hora y fecha, clima (Open-Meteo), abrir una web (**Acción de navegador**), **Temporizadores**, **Recordatorios**, **Notas**, **Listas** y búsqueda web del **Proveedor** cuando la soporta (nativa de OpenAI o API HTTP de OpenCode Console en la demo pública).
- **Memoria**: cada **Perfil** anónimo por navegador guarda sus **Conversaciones**, **Recuerdos** extraídos automáticamente, y los datos de sus **Herramientas**; el **Panel de memoria** permite consultarlos, editarlos, exportarlos y borrarlos.
- **Demo pública con clave del servidor (OpenCode Console, créditos) y BYOK opcional**: la instancia pública configura una **Clave** de servidor de OpenCode Console (chat, STT, TTS, embeddings y búsqueda web con una sola key compatible con OpenAI) para que el visitante solo entre a la URL y pruebe sin aportar ninguna. La **Clave** se usa solo en memoria, nunca se persiste en base de datos, ficheros ni logs y se redacta en errores y trazas. Sin clave de servidor (autoalojamiento), la app muestra el onboarding BYOK y cada visitante introduce la suya (OpenAI por defecto, o cualquier **Proveedor** compatible).
- **Bilingüe**: interfaz y conversación en español e inglés, con arquitectura i18n ampliable.
- **Sistema final**: desplegado en internet en un Cloud Server de DonWeb (Docker Compose + Caddy con HTTPS automático, ADR 0007), con Docker Compose para local, CI/CD en GitHub Actions, pruebas en cuatro costuras, observabilidad básica, accesibilidad y documentación (glosario, ADRs, README y vídeo de muestra).

## User Stories

### Acceso, Proveedor y Clave

1. Como reclutador, quiero abrir la URL pública de Vox sin instalar nada ni conseguir una **Clave**, para probar el sistema desde mi navegador en modo demo con clave del servidor.
2. Como visitante en modo BYOK (autoalojamiento sin clave de servidor), quiero que la app me pida mi **Clave** en una pantalla clara si no hay ninguna configurada, para saber que la necesito para usar Vox.
3. Como visitante, quiero elegir el preset de **Proveedor** OpenAI o introducir una URL base y modelos compatibles con OpenAI, para usar la API que yo prefiera.
4. Como visitante, quiero pegar mi **Clave** sin que se guarde en el servidor ni aparezca en logs, para proteger mis credenciales.
5. Como visitante, quiero decidir si mi **Clave** y configuración se recuerdan solo en esta pestaña o en este navegador, para controlar su persistencia.
6. Como visitante, quiero que la app valide mi **Clave** y configuración antes de dejarme usar Vox, con un mensaje claro si falla (clave inválida, sin saldo, sin conexión).
7. Como visitante, quiero ver qué capacidades tiene mi **Proveedor** (chat, voz, embeddings, búsqueda web nativa) para saber qué puedo esperar.
8. Como visitante, quiero modelos por defecto sensatos para chat, transcripción, síntesis y embeddings, para no tener que configurarlos.
9. Como visitante, quiero cambiar de **Proveedor**, modelos, voces o **Clave** desde Ajustes en cualquier momento.
10. Como propietario autoalojado, quiero poder definir una **Clave** en `.env` para no introducirla en cada navegador.
11. Como desarrollador, quiero que la **Clave** se redacte en logs, errores y trazas para que nunca se filtre.

### Idioma

12. Como usuario, quiero que la interfaz use el idioma de mi navegador (español o inglés) por defecto y pueda cambiarlo en cualquier momento.
13. Como usuario, quiero que todos los textos de la interfaz —estados, errores, ajustes, panel— estén traducidos en español e inglés.
14. Como usuario, quiero elegir el idioma de conversación (español o inglés) y que Vox escuche y responda en ese idioma con una voz adecuada.
15. Como desarrollador, quiero que añadir un idioma nuevo sea solo ampliar los catálogos de traducción y la configuración de voces, sin tocar lógica.

### Perfil

16. Como visitante, quiero que al entrar se cree automáticamente un **Perfil** anónimo, sin registro ni inicio de sesión.
17. Como usuario, quiero que mi **Perfil**, **Conversaciones** y **Memoria** sigan ahí al volver desde el mismo navegador.
18. Como usuario, quiero ver y copiar mi identificador de **Perfil** y poder restaurar otro identificador, para recuperar mi **Memoria** en otro navegador.

### Conversación por voz

19. Como usuario, quiero pulsar o mantener pulsado el botón de hablar para grabar mi **Turno** y soltarlo para enviarlo.
20. Como usuario, quiero poder usar la barra espaciadora del teclado como **Pulsar para hablar**.
21. Como usuario, quiero activar **Manos libres** para hablar sin pulsar nada.
22. Como usuario, quiero que en **Manos libres** Vox detecte cuándo empiezo a hablar y cuándo termino (tras el **Silencio de cierre**) y envíe mi **Turno** automáticamente.
23. Como usuario, quiero ver con claridad el estado de Vox: En espera, Escuchando, Pensando y Hablando.
24. Como usuario, quiero ver en pantalla lo que he dicho (mi **Transcripción**) y la respuesta de Vox apareciendo mientras se genera.
25. Como usuario, quiero escuchar la respuesta de Vox en voz alta con audio fluido y sin cortes entre frases.
26. Como usuario, quiero **Interrumpir** a Vox hablando encima en **Manos libres**, o pulsando hablar en **Pulsar para hablar**, para que se calle al instante y me escuche.
27. Como usuario, quiero que al interrumpir se conserve en la **Conversación** lo que Vox alcanzó a decir, marcado como interrumpido.
28. Como usuario, quiero cancelar mi propio **Turno** mientras hablo o antes de que Vox empiece a responder.
29. Como usuario, quiero detener manualmente la reproducción de Vox en cualquier momento.
30. Como usuario, quiero cambiar entre **Pulsar para hablar** y **Manos libres** en cualquier momento, y que la app recuerde mi preferencia.
31. Como usuario, quiero silenciar o reactivar mi micrófono para decidir cuándo Vox puede escucharme.
32. Como usuario, quiero iniciar una **Conversación** nueva sin perder las anteriores.
33. Como usuario, quiero retomar una **Conversación** anterior desde el panel lateral y continuar donde la dejé.
34. Como usuario, quiero que Vox use el contexto reciente de la **Conversación** para responder con coherencia.
35. Como usuario, quiero que las **Conversaciones** largas mantengan la coherencia mediante un resumen rodante.
36. Como usuario, quiero que si no se detecta voz o falla la transcripción se me indique y pueda reintentar sin romper la app.
37. Como usuario, quiero que el micrófono solo se use cuando corresponde y que se me explique cómo conceder permiso si lo deniego o no hay dispositivo.
38. Como usuario, quiero que la app se reconecte sola si se cae el WebSocket, mostrando el estado de conexión.
39. Como usuario, quiero que si se corta la conexión a mitad de un **Turno**, la **Conversación** y los **Recuerdos** previos no se pierdan y el **Turno** quede marcado como fallido.

### Herramientas

40. Como usuario, quiero preguntar «¿qué hora es?» y que Vox consulte la hora y fecha reales en mi zona horaria.
41. Como usuario, quiero preguntar por el clima de una ciudad y que Vox use Open-Meteo para responder con temperatura y estado actuales.
42. Como usuario, quiero decir «abre YouTube» y que se abra en una pestaña nueva, o ver un enlace claro si el navegador bloquea la apertura.
43. Como usuario, quiero pedir «pon un temporizador de 5 minutos» y que Vox me avise al terminar.
44. Como usuario, quiero pedir «recuérdame llamar al dentista mañana a las 9» y que Vox me avise a esa hora.
45. Como usuario, quiero pedir «avísame en 20 minutos de sacar la comida» y que se cree un **Recordatorio** relativo.
46. Como usuario, quiero preguntar por mis **Temporizadores** y **Recordatorios** pendientes y cancelarlos hablando.
47. Como usuario, quiero decir «apunta que la wifi es…» y que se guarde como **Nota**.
48. Como usuario, quiero pedir «léeme mis notas», buscar una **Nota** o borrarla hablando.
49. Como usuario, quiero gestionar **Listas** hablando: crearlas, añadir elementos («añade leche a la lista de la compra»), quitarlos, marcarlos como hechos y que Vox me las lea.
50. Como usuario, quiero preguntar algo que requiera información actual y que Vox use la búsqueda web nativa cuando mi **Proveedor** la soporte.
51. Como usuario, quiero ver en pantalla cuándo Vox usa una **Herramienta** y cuál está usando.
52. Como usuario, quiero que si una **Herramienta** falla (clima caído, URL inválida, hora en el pasado), Vox me lo explique sin romper la conversación.
53. Como usuario, quiero que Vox valide las URLs antes de abrir nada y rechace esquemas distintos de `http` y `https`.
54. Como usuario, quiero decir «recuerda que soy alérgico a…» y que se guarde como **Recuerdo** explícito al momento.
55. Como usuario, quiero decir «olvida que…» y que Vox elimine el **Recuerdo** correspondiente.

### Memoria

56. Como usuario, quiero que Vox recuerde automáticamente hechos y preferencias relevantes de mis **Turnos** (mi nombre, gustos) sin que yo lo pida.
57. Como usuario, quiero que mis **Recuerdos** se usen en **Turnos** futuros, incluso en **Conversaciones** nuevas, para personalizar las respuestas.
58. Como usuario, quiero que los **Recuerdos** duplicados o contradictorios se fusionen o actualicen en lugar de acumularse.
59. Como usuario, quiero abrir el **Panel de memoria** y ver todos mis **Recuerdos**, editarlos o borrarlos.
60. Como usuario, quiero ver el historial de **Conversaciones** y **Turnos** en el panel lateral, buscar y borrar **Conversaciones**.
61. Como usuario, quiero ver y gestionar mis **Notas**, **Listas**, **Recordatorios** y **Temporizadores** desde el panel, también sin voz.
62. Como usuario, quiero exportar toda mi **Memoria** en JSON y borrarla por completo con confirmación.
63. Como usuario, quiero que borrar mi **Memoria** no afecte a otros **Perfiles**.
64. Como usuario, quiero que el **Panel de memoria** refleje de inmediato lo que acabo de decir por voz.

### Avisos

65. Como usuario, quiero que al vencer un **Temporizador** o **Recordatorio** con la app abierta suene un aviso y Vox lo anuncie en voz alta.
66. Como usuario, quiero recibir el aviso al abrir la app si venció mientras estaba cerrada.
67. Como usuario, quiero ver una notificación visual del aviso además del sonido, para no perdérmelo con el audio silenciado.
68. Como usuario, quiero que cada aviso se entregue una sola vez.

### Errores y robustez

69. Como usuario, quiero un mensaje claro y traducido si mi **Clave** es inválida o expiró, con acceso directo a Ajustes.
70. Como usuario, quiero que si mi **Proveedor** va lento, falla o limita la velocidad, se me informe y la app quede lista para otro **Turno**.
71. Como usuario, quiero que los errores del **Proveedor** nunca expongan mi **Clave** ni detalles internos.

### Interfaz y accesibilidad

72. Como usuario, quiero una interfaz oscura tipo cabina de voz con un orbe que reacciona a mi voz y a la de Vox.
73. Como usuario, quiero una experiencia usable solo con teclado y con lector de pantalla (foco visible, regiones `aria-live`, contraste AA, respeto a `prefers-reduced-motion`).
74. Como usuario, quiero una interfaz responsive, pensada para escritorio y usable en móvil.

### Portafolio, operación y calidad

75. Como reclutador, quiero ver Vox desplegado en una URL pública para probarlo directamente sin aportar ninguna **Clave** (modo demo con clave del servidor de OpenCode Console).
76. Como reclutador, quiero ver en el README un vídeo de muestra, la arquitectura, los ADRs, cómo ejecutarlo con Docker y cómo correr las pruebas.
77. Como desarrollador, quiero que `docker compose up` levante frontend, backend y PostgreSQL con las migraciones aplicadas usando un `.env.example` como plantilla.
78. Como desarrollador, quiero CI en GitHub Actions que ejecute lint, comprobación de tipos, pruebas unitarias, de integración y E2E, y build de las imágenes Docker en cada pull request.
79. Como desarrollador, quiero CD en `main` que despliegue por SSH en el Cloud Server de DonWeb (Docker Compose + Caddy), aplique migraciones y reconstruya los contenedores, con un smoke test de `/api/health`, `/api/ready` y la URL pública.
80. Como desarrollador, quiero logs estructurados con identificador de petición y sin secretos, y endpoints de salud y preparación.

## Implementation Decisions

### 1. Visión general y límites

- Monorepo con dos aplicaciones y artefactos de operación: **backend** (Python + FastAPI) y **frontend** (React + TypeScript, SPA con Vite), más `docker compose` para local y workflows de GitHub Actions. Sin código compartido entre ambos: el contrato es la API HTTP/WebSocket.
- El backend se organiza en capas: **dominio** (entidades y reglas puras), **aplicación** (orquestación de **Turnos**, **Memoria**, **Herramientas**, avisos, **Perfiles**) y **adaptadores** (proveedores de IA, clima, repositorios SQLAlchemy, hub de conexiones en tiempo real). La capa HTTP/WebSocket solo traduce.
- El frontend se organiza en: capa de audio (captura, VAD, reproducción), controlador de conversación (máquina de estados pura), cliente de API/WebSocket, estado (Zustand + TanStack Query), i18n y componentes de UI.
- El backend se ejecuta con **un solo proceso/worker** por instancia: el hub de WebSockets y el planificador de avisos viven en memoria y la entrega de avisos usa reclamación atómica en base de datos.

### 2. Proveedor y Clave (demo con clave del servidor o BYOK)

- **Proveedor** siempre compatible con la API de OpenAI (chat/responses, audio, embeddings), con `base_url` configurable. Preset por defecto: OpenAI; preset secundario: personalizado. La demo pública usa el **modo servidor**: si existe `OPENAI_API_KEY` en el entorno del servidor (en DonWeb, una clave de servicio `oc_sk_...` de OpenCode Console con créditos), la app usa esa **Clave** de servidor (`clave_origen = servidor`), `OPENAI_BASE_URL=https://opencode.ai/inference/openai/v1`, modelos/voces por variables de entorno y `WEB_SEARCH_PROVIDER=opencode` (o `openai`/`none`); el visitante no introduce ninguna **Clave** y **Ajustes** es de solo lectura. Las peticiones del modo servidor llevan `x-opencode-session` estable.
- Capacidades configurables por separado: modelo de chat, modelo de transcripción, modelo y voz(es) de síntesis (voz por idioma `es`/`en`), modelo de embeddings. Valores por defecto sensatos definidos en el backend y sobreescribibles. En OpenCode Console se recomiendan `deepseek-v4.1-flash`, `whisper-large-v3-turbo`, `kokoro-82m` (`ef_dora`/`af_heart`) y `text-embedding-3-small`.
- Búsqueda web: en modo servidor `WEB_SEARCH_PROVIDER` elige herramienta nativa de Responses API (`openai`), API HTTP de OpenCode Console (`opencode`, `POST {OPENCODE_WEB_SEARCH_URL}` con la clave del servidor, resultados con título/URL/extracto acotado y fuentes citadas) o desactivada (`none`).
- En modo BYOK (sin `OPENAI_API_KEY` en el servidor), la **Clave** aportada desde la app se guarda en el navegador del **Usuario** (a elección: solo esta pestaña/sesión, o este navegador) y viaja en cada petición HTTPS; en el WebSocket se envía en el mensaje inicial `session.init` sobre TLS. El backend la mantiene solo en memoria durante la petición o la conexión, nunca la escribe en base de datos, ficheros ni logs, y la redacta en errores y trazas.
- Validación (`POST /api/provider/validate`): comprueba conectividad y credencial con una llamada mínima al modelo de chat; devuelve capacidades detectadas/declaradas: chat, stt, tts, embeddings y `busqueda_web_nativa` (activa con el preset OpenAI; desactivable por el **Usuario**; nunca para proveedores personalizados). En un proveedor personalizado, stt, tts y embeddings solo se declaran disponibles si el **Usuario** los marca explícitamente en `capacidades_declaradas` (por defecto, ninguno). El campo de la **Clave** en el contrato es `clave`. En modo servidor este endpoint responde `403` para no validar otros proveedores desde un host público.
- Secretos: cabeceras de autorización eliminadas de logs; los errores del **Proveedor** se mapean a códigos estables (`clave_invalida`, `sin_saldo`, `limite_velocidad`, `proveedor_no_disponible`, `tiempo_agotado`, `peticion_invalida`) y mensajes traducidos en el frontend.

### 3. Protocolo de conversación en tiempo real

- **Transporte**: WebSocket autenticado por TLS en `/ws/conversation` (más REST para el resto). Latido ping/pong; reconexión automática del cliente con espera exponencial; al reconectar se reanuda el **Perfil** y se entregan avisos pendientes.
- **Mensajes cliente → servidor**:
  - `session.init` — perfil, idioma de conversación, zona horaria IANA, conversación activa (opcional) y configuración de **Proveedor**/**Clave**.
  - `utterance` — metadatos (modo, mime, duración, id local) seguidos de un frame binario con el audio del **Turno**.
  - `cancel` — cancela el **Turno** activo (**Interrupción** o parada manual).
  - `ping`.
- **Mensajes servidor → cliente**:
  - `session.ready` — capacidades y origen de la **Clave**.
  - `turn.accepted` — `turno_id` y `conversacion_id` (la **Conversación** se crea en el primer **Turno**).
  - `transcript.user` — **Transcripción** del audio del **Usuario**.
  - `assistant.delta` — fragmento de texto de la respuesta mientras se genera.
  - `tool.activity` — inicio/fin de una **Herramienta** (nombre, ok).
  - `browser.action` — **Acción de navegador** solicitada (p. ej. abrir URL).
  - `assistant.audio` — fragmento de audio de voz con número de secuencia y mime.
  - `assistant.done` — texto final y estado del **Turno** (`completado` o `interrumpido`).
  - `turn.failed` — código de error y datos para el mensaje traducido.
  - `aviso.due` — aviso vencido (tipo, texto, audio opcional).
  - `error` — errores de sesión no ligados a un **Turno**.
- **Ciclo de un Turno**:
  1. El cliente captura el audio (en **Pulsar para hablar** al soltar; en **Manos libres** cuando el VAD detecta fin de habla tras el **Silencio de cierre**) y lo envía como `utterance`.
  2. El backend transcribe (STT) y emite `transcript.user`; si no hay voz inteligible devuelve `turn.failed` con `sin_voz`.
  3. Construye el contexto: mensaje de sistema (personalidad, idioma, fecha/hora actual, zona horaria, **Recuerdos** relevantes y resumen de la **Conversación** si existe), ventana de **Turnos** recientes y definiciones de **Herramientas** disponibles.
  4. Ejecuta el bucle de herramienta del modelo (streaming): hasta 5 iteraciones de llamadas a herramientas; las llamadas se ejecutan en el backend salvo la **Acción de navegador**, que se emite al cliente.
  5. Mientras llega texto, lo reenvía como `assistant.delta` y lo trocea en frases; cada frase se sintetiza (TTS) y se envía como `assistant.audio` con secuencia creciente. El cliente encola y reproduce sin huecos.
  6. Al terminar emite `assistant.done` y persiste el **Turno**; después lanza en segundo plano la extracción de **Recuerdos** y el resumen rodante si procede.
- **Interrupción**: el cliente detiene la reproducción al instante y envía `cancel`; el backend cancela las tareas de LLM/TTS en curso, persiste el **Turno** como `interrumpido` con el texto generado hasta ese momento y confirma; el nuevo audio del **Usuario** se procesa como un **Turno** nuevo. Un `utterance` nuevo sin `cancel` previo implica cancelar el **Turno** activo.
- **Cancelación durante «Pensando»**: igual que la **Interrupción**, sin audio reproducido.
- **Audio**: el navegador captura PCM mono 16 kHz (AudioWorklet) con cancelación de eco activada y lo entrega al backend en formato contenedor WAV o WebM/Opus; la respuesta TTS se sirve en MP3 y se decodifica con Web Audio. El audio del **Usuario** y de Vox no se almacena.
- **TTS por frases**: se acumula texto hasta un signo de fin de frase o un umbral de longitud y se sintetiza; el último fragmento se sintetiza al cerrar el stream. Los fragmentos se piden en orden y se envían según están listos.
- **Concurrencia**: un solo **Turno** activo por **Perfil**; las conexiones adicionales del mismo **Perfil** reciben los avisos, pero solo la que inició el **Turno** recibe sus eventos.
- **Resumen rodante**: cuando la **Conversación** supera la ventana reciente (por defecto 12 **Turnos**), se genera/actualiza un resumen que se inyecta en el contexto.

### 4. Identidad y Perfil

- El frontend genera un UUID v4 al primer uso y lo guarda en el navegador (identificador de **Perfil**). Lo envía en la cabecera `X-Vox-Profile` (REST) y en `session.init` (WebSocket). El backend crea el **Perfil** de forma perezosa en la primera petición. Sin cookies de sesión ni autenticación.
- Todos los recursos (conversaciones, recuerdos, notas, listas, avisos) se filtran siempre por el **Perfil** de la petición.
- El **Panel de memoria** permite copiar el identificador y cambiarlo por otro (restaurar **Perfil** en otro navegador).

### 5. Herramientas

- Registro de **Herramientas** con esquema JSON de parámetros y validación estricta (Pydantic) antes de ejecutar; errores de validación o de ejecución se devuelven al modelo como resultado estructurado para que responda al **Usuario** sin romper el **Turno**.
- Catálogo:
  - `hora_fecha`: hora y fecha actuales en la zona horaria del cliente.
  - `clima`: geocodificación + previsión actual con Open-Meteo (base URL configurable por entorno para pruebas); devuelve temperatura, estado y ciudad resuelta.
  - `abrir_web`: valida URL `http`/`https` (rechaza `javascript:`, `data:`, esquemas vacíos) y emite `browser.action`; el frontend intenta abrir pestaña nueva y, si el navegador la bloquea, muestra una tarjeta con el enlace.
  - `temporizador`: crear (duración), listar y cancelar **Temporizadores**; etiqueta opcional.
  - `recordatorio`: crear (texto + fecha/hora absoluta o relativa interpretada con la fecha actual inyectada), listar y cancelar **Recordatorios**; rechaza fechas pasadas.
  - `notas`: crear, listar, buscar y borrar **Notas**.
  - `listas`: crear, borrar, listar **Listas**; añadir, quitar, marcar/desmarcar y listar elementos.
  - `recuerdo`: guardar y olvidar **Recuerdos** explícitos («recuerda que…», «olvida que…»).
  - `buscar_web`: solo se ofrece al modelo si la capacidad `busqueda_web_nativa` está activa; usa la herramienta nativa de búsqueda del **Proveedor** (Responses API de OpenAI) y devuelve la respuesta con sus fuentes.
- Las **Acciones de navegador** nunca se ejecutan en el servidor. Las **Herramientas** con efecto persistente escriben en PostgreSQL y sus resultados se reflejan de inmediato en el panel.

### 6. Memoria

- **Persistencia por Perfil**: **Conversaciones**, **Turnos** (texto de usuario, texto del asistente, estado `completado|interrumpido|fallido`, herramientas usadas, fechas), **Recuerdos**, **Notas**, **Listas** con elementos, y **Avisos** (**Recordatorios** y **Temporizadores**).
- **Extracción de Recuerdos**: tras cada **Turno** (completado o interrumpido), una tarea en segundo plano con el mismo **Proveedor** analiza el intercambio con salida estructurada y propone altas, actualizaciones o bajas de **Recuerdos** (solo hechos estables y útiles sobre el **Usuario**). La fusión/deduplicación es una regla de dominio pura: normaliza, evita duplicados semánticos (similitud de embeddings por encima de umbral) y resuelve contradicciones actualizando el **Recuerdo** existente. Un fallo de extracción se registra y no afecta al **Turno**.
- **Recuperación**: antes de cada respuesta se seleccionan los **Recuerdos** más relevantes por similitud de embeddings (top-k, por defecto 8) más los fijados como críticos (p. ej. nombre); si el **Proveedor** no ofrece embeddings o falla, se usan los más recientes hasta un presupuesto de tokens.
- **Recuerdos explícitos** («recuerda que…») se guardan al momento mediante la **Herramienta** `recuerdo`, sin esperar a la extracción.
- **Resumen rodante** por **Conversación** cuando excede la ventana reciente.
- **Panel de memoria**: listar/editar/borrar **Recuerdos** (editar re-embebe), listar/buscar/borrar **Conversaciones** (con sus **Turnos**), gestionar **Notas**, **Listas** y **Avisos**, exportar todo en JSON y borrar toda la **Memoria** del **Perfil** con confirmación.
- **Embeddings**: vector de dimensión configurable (por defecto 1536, `text-embedding-3-small`) almacenado con pgvector.

### 7. Avisos (Temporizadores y Recordatorios)

- Un **Aviso** tiene tipo (`temporizador|recordatorio`), texto/etiqueta, `due_at` con zona horaria, estado (`pendiente|entregado|cancelado`) y `entregado_at`.
- Un planificador en el backend consulta avisos vencidos de **Perfiles** con conexiones activas y los reclama de forma atómica (una sola entrega aunque haya reconexiones). Si el **Perfil** no tiene conexión, el aviso permanece `pendiente` y se entrega al reconectar.
- La entrega emite `aviso.due`; el backend sintetiza el anuncio en voz con la **Clave** de la conexión activa (si falla, el evento va sin audio) y el cliente reproduce el audio o un tono, muestra una notificación visual y marca el aviso como entregado.
- El texto hablado del aviso se localiza según el idioma de conversación («Recordatorio: …» / «Reminder: …»).

### 8. Contratos HTTP (REST)

- Todas las rutas salvo salud y validación de proveedor requieren `X-Vox-Profile`.
- `GET /api/health` (vivo) y `GET /api/ready` (comprueba base de datos).
- `POST /api/provider/validate` — cuerpo con configuración de **Proveedor** y **Clave**; respuesta con capacidades o error tipificado. No persiste nada.
- `GET /api/provider/defaults` — preset, URL base, modelos y voces por defecto del backend, y `clave_origen` (`cliente` o `servidor`) para que la app sepa si debe pedir la **Clave**.
- `GET /api/profile` — datos del **Perfil** (se crea si no existe); `GET /api/profile/export` — exportación JSON completa; `DELETE /api/profile/memory` — borra **Memoria** (conversaciones, recuerdos, notas, listas, avisos) conservando el **Perfil**.
- `GET /api/conversations`, `GET /api/conversations/{id}` (incluye **Turnos**), `DELETE /api/conversations/{id}`.
- `GET /api/memories`, `PATCH /api/memories/{id}`, `DELETE /api/memories/{id}`.
- `GET/POST /api/notes`, `PATCH/DELETE /api/notes/{id}`.
- `GET/POST /api/lists`, `PATCH/DELETE /api/lists/{id}`, `POST /api/lists/{id}/items`, `PATCH/DELETE /api/lists/{id}/items/{itemId}`.
- `GET /api/avisos`, `POST /api/avisos` (crear desde el panel), `DELETE /api/avisos/{id}` (cancelar).
- Formato de error uniforme: `{ "error": { "code": "...", "message": "..." } }` con códigos estables; el frontend traduce por código.
- Límite básico de tasa por IP en conexiones WebSocket y **Turnos** nuevos (configurable) para proteger la instancia pública.

### 9. Modelo de datos (PostgreSQL + pgvector, migraciones Alembic)

| Entidad | Campos clave | Reglas |
|---|---|---|
| Perfil | id UUID, creado_en, idioma_preferido | Sin credenciales ni datos personales obligatorios |
| Conversación | id, perfil_id, título, idioma, resumen, creada_en, actualizada_en | Título autogenerado del primer **Turno** |
| Turno | id, conversacion_id, orden, texto_usuario, texto_asistente, estado, herramientas (JSON), creado_en | Estado `completado/interrumpido/fallido`; orden secuencial por **Conversación** |
| Recuerdo | id, perfil_id, contenido, embedding vector, origen_turno_id, creado_en, actualizado_en | Único por contenido normalizado y similitud; editable por el **Usuario** |
| Nota | id, perfil_id, contenido, creado_en, actualizado_en | — |
| Lista | id, perfil_id, nombre, creada_en | Nombre único por **Perfil** (case-insensitive) |
| Elemento de Lista | id, lista_id, texto, hecho, posición | — |
| Aviso | id, perfil_id, tipo, texto, due_at, estado, entregado_en, creado_en | Índice por (`estado`, `due_at`) |
| Conexión/Clave | — | Nunca en base de datos |

### 10. Frontend: audio, estados y UI

- **Captura**: `getUserMedia` con cancelación de eco y supresión de ruido; AudioWorklet convierte a PCM mono 16 kHz; medidor de nivel para el orbe. Errores de permiso/dispositivo con mensajes accionables.
- **VAD**: Silero VAD (ONNX Runtime Web) en un Web Worker; parámetros por defecto: probabilidad de habla 0,5, habla mínima 250 ms, **Silencio de cierre** 900 ms (configurable en Ajustes entre 500 y 2000 ms), pre-roll de 300 ms para no cortar la primera sílaba. En **Manos libres** corre siempre que el micrófono no esté silenciado, incluido mientras Vox habla (para la **Interrupción**).
- **Máquina de estados de conversación** (módulo puro, sin dependencias del DOM):
  - Estados: `en_espera`, `escuchando`, `pensando`, `hablando` (más `sin_conexion` y `error` transitorios).
  - Modos: `pulsar_para_hablar` y `manos_libres`.
  - Entradas: eventos de UI (pulsar/soltar, cambio de modo, silenciar, detener), eventos del VAD (inicio/fin de habla), eventos del socket (`transcript.user`, `assistant.delta`, `assistant.audio`, `assistant.done`, `turn.failed`, `cancel`), eventos de reproducción (inicio/fin de cola).
  - Reglas clave: cualquier inicio de habla en `hablando` o `pensando` dispara **Interrupción** (parar reproducción, vaciar cola, enviar `cancel`); en `pulsar_para_hablar` pulsar el botón durante `hablando`/`pensando` hace lo mismo; al recibir `assistant.done` sin audio pendiente se vuelve a `en_espera`/`escuchando`.
- **Reproducción**: cola Web Audio que reproduce fragmentos MP3 en orden; `stop()` corta de inmediato y descarta lo pendiente.
- **Pantallas y componentes**: pantalla de configuración inicial de **Clave**; cabina de voz (orbe reactivo, píldora de estado, **Transcripción** en vivo, barra de control con modo, botón de hablar, silenciar, detener y nueva **Conversación**); panel lateral con **Conversaciones**, **Panel de memoria**, **Herramientas** (notas, listas, avisos) y Ajustes; toasts de aviso y errores; tarjeta de **Acción de navegador**.
- **Estética**: tema oscuro tipo cabina de voz con tokens de diseño, tipografía legible, animaciones del orbe ligadas al nivel de audio y al estado; `prefers-reduced-motion` desactiva animaciones no esenciales.
- **Accesibilidad**: navegación completa por teclado (incluida la barra espaciadora como pulsar para hablar cuando el foco no está en un campo), foco visible, regiones `aria-live` para **Transcripción** y estado, etiquetas ARIA en botones, contraste AA.
- **i18n**: catálogos de mensajes por idioma (español e inglés) para UI y errores; formato de fechas y números con `Intl`; la conversación usa el idioma seleccionado.
- **Estado del cliente**: Zustand para sesión y conversación en curso; TanStack Query para datos del panel; persistencia local de **Perfil**, idioma, modo, preferencias de **Clave** y proveedor.

### 11. Configuración, seguridad y observabilidad

- Configuración del backend por variables de entorno validadas al arrancar (`DATABASE_URL`, orígenes CORS permitidos, modelos por defecto, URL base de Open-Meteo, `OPENAI_API_KEY` del servidor para la demo pública, `WEB_SEARCH_PROVIDER`/`OPENCODE_WEB_SEARCH_URL`, nivel de log, límites de tasa).
- CORS restringido a los orígenes configurados; comprobación de `Origin` en el WebSocket; cabeceras de seguridad habituales; sin `eval` ni contenido remoto no confiable.
- Logs estructurados JSON con identificador de petición/conexión, **Turno**, duración, herramienta usada y códigos de error; nunca **Clave**, audio ni texto completo de conversaciones (solo metadatos).
- `/api/health` y `/api/ready`; el backend expone versión y comprobación de base de datos.

### 12. Contenedores, CI/CD y despliegue

- **Docker local**: `docker compose up` levanta PostgreSQL con pgvector (con volumen y healthcheck), backend (imagen multi-stage, migraciones aplicadas al arrancar) y frontend servido por Nginx con proxy de `/api` y `/ws` al backend. `.env.example` documenta todas las variables.
- **CI (pull requests y push)**: jobs de backend (Ruff, mypy, pytest unitarias + integración con PostgreSQL de servicio y Proveedor falso), frontend (ESLint, `tsc`, Vitest, build), E2E (Playwright sobre el stack real + Proveedor falso), y build de las imágenes Docker del backend y del frontend.
- **CD (`main`)**: deploy por SSH a un Cloud Server de DonWeb (`/opt/vox`) que hace `git pull --ff-only`, `docker compose -f docker-compose.prod.yml up -d --build` con Caddy, frontend, backend (migraciones `alembic upgrade head` al arrancar) y PostgreSQL con pgvector; smoke test público de `/`, `/api/health` y `/api/ready`; fallo del smoke test marca el despliegue.
- **Repositorio**: GitHub público `JuanAresse/asistente-ia-voz`, README con vídeo demo incrustado, diagrama de arquitectura, enlaces a ADRs y guía de ejecución/pruebas.

### 13. Entregables de portafolio

- Aplicación desplegada y accesible en URL pública con clave del servidor en OpenCode Console (créditos) para que el visitante pruebe sin aportar clave; BYOK queda como modo alternativo de autoalojamiento.
- `README.md` con vídeo de muestra (2–4 min, con voz y subtítulos): configuración de **Clave**, **Turno** en **Pulsar para hablar**, **Manos libres** con **Interrupción**, **Herramientas** (clima, abrir web, temporizador), **Memoria** y **Panel de memoria**, cambio de idioma y pincelada de arquitectura.
- `GLOSSARY.md`, ADRs, esta especificación, `.env.example`, `docker-compose.yml`, workflows de CI/CD y documentación de arquitectura.

## Testing Decisions

**Qué hace buena a una prueba**: verifica comportamiento observable desde fuera (respuestas HTTP, eventos WebSocket, audio/acciones enviados al mundo exterior, efectos visibles a través de la API) y no detalles de implementación ni funciones privadas. Las pruebas no dependen de la red real: el **Proveedor** se sustituye por un servidor falso compatible con OpenAI y Open-Meteo por un stub configurable. Cada prueba es determinista (semillas fijas para embeddings, audio de proveedor simulado reproducible) y puede ejecutarse en CI sin credenciales.

**Costura 1 — API pública del backend (principal)**: pruebas de integración de caja negra contra la app FastAPI real, PostgreSQL real con migraciones aplicadas y un **Proveedor falso** (servidor HTTP local que implementa chat completions/responses con streaming, tool calls programables, `/audio/transcriptions`, `/audio/speech`, `/embeddings` y errores inyectables, y registra las peticiones recibidas).
- Cubre: validación de **Clave** y capacidades; creación de **Perfil** y aislamiento entre **Perfiles**; ciclo completo del **Turno** por WebSocket (eventos en orden, texto, audio, persistencia); **Interrupción** (`cancel` en mitad de streaming y de habla); **Herramientas** (cada una, incluida búsqueda web nativa y **Acción de navegador**); bucle de herramienta con límite de iteraciones; extracción, fusión, recuperación y CRUD de **Recuerdos**; resumen rodante; **Panel de memoria** (listar, editar, borrar, exportar, borrar todo); **Avisos** (creación, vencimiento, entrega única, entrega pendiente al reconectar); errores del **Proveedor** mapeados a códigos; límites de tasa; que la **Clave** no aparece en base de datos ni en logs capturados; que las peticiones al **Proveedor falso** llevan la **Clave** del **Usuario** y los **Recuerdos** relevantes en el contexto.
- Es la costura con más cobertura: casi toda la lógica de aplicación se prueba aquí.

**Costura 2 — E2E de navegador (Playwright)**: frontend construido + backend + PostgreSQL + **Proveedor falso** y **Open-Meteo falso**, en Chromium con micrófono falso alimentado por un WAV de voz real con silencios (y audio de respuesta del **Proveedor falso** reproducible).
- Cubre: pantalla de **Clave** (error y éxito), **Pulsar para hablar** de principio a fin, **Manos libres** con **Silencio de cierre**, **Interrupción** durante el habla (se detiene el audio y empieza un **Turno** nuevo), estados y **Transcripción** en pantalla, **Acción de navegador** (abrir web), **Panel de memoria** (ver/editar/borrar/exportar), aviso de **Temporizador** con toast, cambio de idioma es/en.

**Costura 3 — Frontend unitario (Vitest + Testing Library)**: el controlador de conversación (máquina de estados pura) con secuencias de eventos; el envoltorio del VAD con frames de probabilidad sintéticos (umbral de **Silencio de cierre**, habla mínima, pre-roll); la cola de reproducción con un audio ctx falso; catálogos i18n completos y sin claves faltantes; componentes críticos (barra de control, orbe, panel) por comportamiento accesible (roles, teclado, `aria-live`).

**Costura 4 — Unidades de dominio del backend (pytest)**: reglas puras sin E/S: fusión/deduplicación/contradicción de **Recuerdos** (con vectores fijos), normalización de texto, validación de argumentos de **Herramientas**, validación de URLs de la **Acción de navegador**, cálculo de `due_at` con zonas horarias y fechas relativas, construcción de la ventana de contexto y presupuesto de tokens.

**Prior art**: el repositorio es nuevo; estas pruebas fijan las convenciones: `pytest` con `httpx`/WebSocket de Starlette para la costura 1, Playwright con fixtures de audio para la 2, Vitest + Testing Library para la 3 y pytest plano para la 4. Las imágenes Docker y los workflows de CI se validan ejecutándose en cada PR.

## Out of Scope

- Cuentas, registro, login, OAuth o recuperación de contraseña (el **Perfil** es anónimo por navegador).
- Apps nativas móviles o de escritorio; el objetivo es la app web responsive.
- Modo offline, modelos locales (Ollama/Whisper local) o modo demo con respuestas simuladas.
- Detección de palabra de activación («Hey Vox»), telefonía, SMS, correo o notificaciones push fuera de la pestaña abierta.
- Integraciones con Spotify, calendario, correo electrónico o domótica.
- Transcripción parcial en streaming de la voz del **Usuario** (su **Transcripción** aparece al cerrarse el **Turno**); la respuesta de Vox sí se muestra en streaming.
- Almacenamiento o descarga del audio de las **Conversaciones**; panel de administración; analítica de producto; pagos o facturación.
- Idiomas distintos de español e inglés (la arquitectura queda preparada).
- Garantizar disponibilidad sin arranques en frío en planes gratuitos.

## Further Notes

- **Compatibilidad de navegador**: Chrome, Edge, Firefox y Safari de escritorio actuales (AudioWorklet, Web Audio, WebSocket, WASM/ONNX). En móvil es funcional pero sin garantía de experiencia óptima.
- **Eco**: con altavoces y volumen alto el VAD puede confundir la voz de Vox con la del **Usuario**; la cancelación de eco y los umbrales lo mitigan y la UI recomendará auriculares si detecta falsas **Interrupciones**.
- **Primer Turno tras inactividad**: en servicios gratuitos con arranque en frío puede tardar; la UI muestra «Despertando a Vox…» durante la conexión inicial. En el Cloud Server de DonWeb no hay arranque en frío.
- **Modelos por defecto**: se fijan en configuración del backend (familia GPT-4o mini para chat, `gpt-4o-mini-transcribe`, `gpt-4o-mini-tts`, `text-embedding-3-small`, voces multilingües) y se pueden actualizar sin tocar código; el **Usuario** puede sobreescribirlos en Ajustes.
- **Orden de construcción sugerido** (lo detallará `/to-tickets`): esqueleto y contratos → pipeline de voz y UI de cabina → **Herramientas** → **Memoria** y panel → **Avisos** → i18n y accesibilidad → Docker/CI/CD y despliegue → vídeo y README.
