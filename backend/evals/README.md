# Evals de voz de Vox

Arnés de evaluación que recorre el backend real de **Vox** (FastAPI, WebSocket `/ws/conversation`, API REST y PostgreSQL con pgvector) con el **Proveedor falso** en proceso y sin red externa. Los bancos son JSON versionados con manifiesto SHA-256; el validador es offline; el grader es determinista; los resultados crudos se guardan como JSON y las tablas Markdown se generan desde ellos.

El banco `tool_calling` v1 tiene **50 casos** (16 `una_herramienta`, 8 `multi_herramienta`, 5 `sin_herramienta`, 7 `argumentos_invalidos`, 10 `error_estructurado`, 2 `buscar_web_desactivada` y 2 `limite_iteraciones`), 38 en español y 12 en inglés (24 %). Cubre las nueve **Herramientas** del registro (`hora_fecha`, `clima`, `abrir_web`, `recuerdo`, `notas`, `listas`, `temporizador`, `recordatorio` y `buscar_web`) y sus acciones principales, con `clima` contra el stub local `FakeOpenMeteo` para no usar red externa. El banco `latencia` v1 tiene **6 escenarios fijos** (`sin_herramienta`, `una_herramienta`, `varias_frases_tts`, `interrumpido`, `fallido` y `memoria_con_inyeccion`) con N repeticiones por escenario (20 en la corrida fake publicada y 5 en la corrida real `opencode-go` publicada) para medir tiempo a primer audio, p50/p95 por etapa, estados, tokens, tasa de error y costo.

Metodología y límites en el [ADR 0008](../../docs/adr/0008-evaluacion-de-voz-con-proveedor-falso-y-corridas-reales.md). En modo `fake` el **Proveedor falso** emite las llamadas guionizadas: la corrida verifica el arnés, el contrato y el grader, **no** la calidad de un modelo. Los bancos y resultados se publican bajo la licencia MIT del repositorio y P4 (Eval-lab ES) puede reutilizar hasta 20 escenarios con atribución y hash (ver [Reutilización](#reutilización-por-p4-eval-lab-es)).

## Entorno

Desde `backend/` (PowerShell):

```powershell
$env:PYTHONPATH = (Get-Location).Path
$env:DATABASE_URL = "postgresql+asyncpg://vox:vox@localhost:5433/vox"
python -m evals validar
```

En bash:

```bash
cd backend
export PYTHONPATH="$PWD"
export DATABASE_URL="postgresql+asyncpg://vox:vox@localhost:5433/vox"
python -m evals validar
```

- `DATABASE_URL` debe apuntar a una base PostgreSQL con pgvector y migraciones al día (`alembic upgrade head`). Si no se define, se usa `postgresql+asyncpg://vox:vox@localhost:5433/vox`.
- El paquete `evals` se incluye en `backend/pyproject.toml` (`evals*`), así que `python -m evals` funciona desde `backend/` sin reinstalar.
- No hace falta ninguna **Clave** real: el arnés usa una clave ficticia de sesión que nunca se escribe en logs ni resultados.
- La app se crea con `create_app(Settings(...))` y `TestClient`, contra PostgreSQL real, con límites de tasa desactivados para la corrida.
- Los tests OTel y `python -m evals.traza_ejemplo` requieren el extra `[otel]` además de `dev`: `pip install -e ".[dev,otel]"` (el CI lo instala). Sin el extra, los tests OTel se omiten con `pytest.importorskip` y `python -m evals.traza_ejemplo --help` funciona igual; ejecutar la traza sin SDK devuelve un error claro pidiendo el extra.

## Comandos

```bash
# Validación offline: esquema, expectativas, consistencia con el guion y manifiesto/hash
# (sin --banco valida todos los bancos de evals/bancos: tool_calling, memoria, interrupcion y latencia)
python -m evals validar [--banco tool_calling | --banco memoria | --banco interrupcion | --banco latencia | --banco ruta/al/banco.json]

# Recalcular y escribir el manifiesto embebido (SHA-256, n_casos, categorias)
python -m evals manifest [--banco tool_calling | --banco memoria | --banco interrupcion | --banco latencia | --banco ruta/al/banco.json]

# Correr un banco contra el backend real (por defecto modo fake, semilla 0, 1 repetición)
python -m evals run --banco tool_calling --modo fake \
  [--salida evals/resultados/ | --salida ruta/resultado.json] \
  [--no-guardar] [--semilla 0] [--repeticiones 1] [--max-casos N]

# Corrida determinista del banco de Memoria (30 escenarios)
python -m evals run --banco memoria --modo fake

# Corrida determinista de latencia y costo (6 escenarios x N repeticiones; publicada con N=20)
python -m evals run --banco latencia --modo fake --repeticiones 20

# Corrida real de latencia y costo (chat/embeddings reales via puente, audio falso; publicada con N=5)
python -m evals run --banco latencia --modo opencode-go --repeticiones 5 \
  --presupuesto-max-usd 0.5

# Corrida del banco interrupcion en Chromium headless (requiere stack levantado; ver abajo)
(cd ../frontend && npm run eval:interrupcion)

# Generar tablas Markdown desde resultados crudos (por defecto todos los de evals/resultados/)
python -m evals tablas [ruta/resultado.json ...]

# Generar o verificar docs/evaluacion-voz.md desde los resultados crudos (todas las cifras salen de los JSON)
python -m evals reporte [--resultados DIR] [--bancos DIR] [--salida RUTA]
python -m evals reporte --verificar

# Generar o verificar la tabla de resultados de README.md y README.en.md entre marcadores
python -m evals tabla-resultados [--resultados DIR] [--traza RUTA] [--readme RUTA] [--readme-en RUTA]
python -m evals tabla-resultados --verificar
```

- `run` valida el banco antes de ejecutar; si el banco no valida, no corre y devuelve código ≠ 0.
- `run` devuelve `0` solo si todos los casos ejecutados pasan (`aciertos == n`) y no hubo errores de ejecución; si algún caso falla o queda en `error`, devuelve `1` y muestra los fallos con su enunciado.
- `python -m evals run --banco interrupcion` no ejecuta el arnés de backend: devuelve `1` con un mensaje que remite a `npm run eval:interrupcion` (el banco `interrupcion` corre en el navegador).
- `--modo fake` es el modo determinista por defecto; `--modo opencode-go` ejecuta chat y embeddings reales contra OpenCode Go a través del Proveedor puente (requiere `OPENCODE_API_KEY` y presupuesto; disponible para `tool_calling`, `memoria` y `latencia`). El modo `opencode-console` (audio real con OpenCode Console) está **previsto, pendiente de créditos y no implementado en Fase B (ticket 14)**: el CLI lo acepta y devuelve código `1` con el mensaje «modo opencode-console (audio real con OpenCode Console) pendiente de créditos; no implementado en Fase B (ticket 14)» sin tocar la base ni la red. `--modo` inválido lo rechaza `argparse`.
- `--salida` acepta una ruta de archivo o un directorio existente (en ese caso usa el nombre estable dentro). Sin `--salida`, escribe en `evals/resultados/<YYYYMMDD-HHMMSS>-<banco>-<modo>.json` (UTC; si el nombre ya existe agrega `-2`, `-3`…). `--no-guardar` ejecuta sin escribir archivo (CI y dry-run).
- `--max-casos N` limita a los primeros N casos del banco (dry-run); se registra en `configuracion.max_casos`.
- `--repeticiones N` repite cada caso N veces (cada repetición estrena Perfil y Conversación y se registra con `repeticion` 0..N-1); por defecto 1.
- `--semilla` se registra en `configuracion.semilla`; el modo fake es determinista.
- `reporte` sin `--verificar` escribe `docs/evaluacion-voz.md` (o `--salida`) generado desde los JSON crudos; con `--verificar` no escribe y devuelve código ≠ 0 si el documento difiere de lo generado. `--resultados` y `--bancos` permiten apuntar a otros directorios (pruebas). El test `test_evals_reporte.py` regenera el reporte y falla si `docs/evaluacion-voz.md` queda desincronizado.
- `tabla-resultados` sin `--verificar` reemplaza el bloque entre `<!-- resultados:inicio -->` y `<!-- resultados:fin -->` en `README.md` (ES) y `README.en.md` (EN) con la tabla generada desde la corrida más reciente por banco y modo de `evals/resultados/` (más la traza OTel de ejemplo); incluye automáticamente las corridas reales `…-opencode-go.json` cuando existen y marca como pendientes las que faltan, sin cifras inventadas. Con `--verificar` no escribe y devuelve código ≠ 0 si cualquiera de los dos README difiere del bloque generado o si faltan los marcadores. `--resultados`, `--traza`, `--readme` y `--readme-en` permiten apuntar a otras rutas en pruebas; los tests `test_tabla_resultados.py` y `test_documentacion.py` fallan si la tabla publicada no coincide con los JSON crudos.

## Esquema de banco v1

Archivo por banco en `evals/bancos/<banco>.json`:

```json
{
  "schema_version": 1,
  "banco": "tool_calling",
  "version": 1,
  "descripcion": "Banco v1 de tool calling de Vox: 50 casos… Licencia MIT del repositorio…",
  "casos": [
    {
      "id": "tc-001-una-herramienta-hora-fecha",
      "categoria": "una_herramienta",
      "idioma": "es",
      "zona_horaria": "Europe/Madrid",
      "enunciado": "¿Qué hora es?",
      "esperado": {
        "herramientas": [
          {"nombre": "hora_fecha", "argumentos": {}, "resultado": {"ok": true}}
        ],
        "sin_herramientas": false,
        "estado_turno": "completado",
        "pasos_max": 2,
        "texto_no_vacio": true,
        "efectos": []
      },
      "guion_fake": {
        "chat_replies": [
          {"texto": "", "tool_calls": [{"id": "call_hora_1", "name": "hora_fecha", "arguments": {}}]},
          {"texto": "Son las diez y media de la mañana."}
        ]
      },
      "notas": "…"
    }
  ],
  "manifiesto": {
    "algoritmo": "sha256",
    "sha256": "7a786c2ad87983d3e2a03c88bfb3d46d09f8b57dbd8852c48419c5b5d617a0f5",
    "n_casos": 50,
    "categorias": [
      "argumentos_invalidos",
      "buscar_web_desactivada",
      "error_estructurado",
      "limite_iteraciones",
      "multi_herramienta",
      "sin_herramienta",
      "una_herramienta"
    ]
  }
}
```

*(ejemplo con un solo caso recortado; el banco versionado tiene los 50 casos y el manifiesto real mostrado arriba)*

- **Manifiesto**: se calcula sobre el JSON canónico del banco sin el campo `manifiesto` (`json.dumps(..., sort_keys=True, ensure_ascii=False, separators=(",", ":"))` en UTF-8) con SHA-256. Incluye `n_casos` y las `categorias` ordenadas. Cualquier cambio en el banco invalida el hash hasta correr `python -m evals manifest`.
- **Caso**: `id` estable único (letras, números, `.`, `_`, `-`), `categoria` no vacía, `enunciado` no vacío, `idioma` opcional (`es`/`en`, por defecto `es`), `zona_horaria` opcional (por defecto `Europe/Madrid`), `notas` opcional, `esperado` no vacío y `guion_fake` no vacío (obligatorio en modo fake).
- **`esperado`** (banco `tool_calling`):
  - `herramientas`: lista ordenada de `{"nombre", "argumentos" (pistas opcionales), "resultado"}`; `resultado` omitido equivale a `{"ok": true}`; para errores estructurados usar `{"ok": false, "error": "<codigo>"}`. Los nombres deben existir en el registro de Herramientas (`hora_fecha`, `clima`, `abrir_web`, `recuerdo`, `notas`, `listas`, `temporizador`, `recordatorio`, `buscar_web`).
  - `sin_herramientas`: booleano, `true` si y solo si `herramientas` está vacía.
  - `estado_turno`: `completado`, `interrumpido` o `fallido`.
  - `pasos_max` (entero ≥ 1) y `pasos_min` opcional (≥ 0). En `limite_iteraciones` ambos valen 5: `turn_metrics.pasos_herramientas` cuenta las 5 vueltas del bucle con Herramientas y no la llamada final sin `tools` que pide el texto de respaldo.
  - `texto_no_vacio` (booleano) y `texto_contiene` (texto o lista de textos) opcionales.
  - `efectos`: lista opcional de efectos observables:
    - `{"tipo": "evento", "evento": "browser.action", "iguales": {"url": "https://example.com"}}` (cualquier campo del evento WS) y `contiene` opcional (texto o lista) sobre el JSON del evento, p. ej. las URLs de `web.sources`.
    - `{"tipo": "api", "metodo": "GET", "ruta": "/api/notes", "contiene": "comprar pan", "no_contiene": "…"}` (consulta la API REST con `X-Vox-Profile` del Perfil del caso; `contiene` y `no_contiene` aceptan texto o lista; `status` opcional, por defecto 200). Cubre `/api/notes`, `/api/lists`, `/api/memories` y `/api/avisos`.
    - `{"tipo": "herramientas_ofrecidas_incluye", "herramientas": ["buscar_web"]}` y `{"tipo": "herramientas_ofrecidas_no_incluye", "herramientas": ["buscar_web"]}`: comprueban los nombres de `tools` de la primera petición de chat con herramientas recibida por el **Proveedor falso**.
    - `{"tipo": "log", "evento": "tool_limit_reached", "iguales": {"max_iterations": 5}}`: comprueba una línea de log JSON del **Turno** (p. ej. el tope de iteraciones).
- **`guion_fake`**: opciones del **Proveedor falso** para el caso: `chat_replies` (lista no vacía en `tool_calling`; cada una con `texto`, `tool_calls` `[{id, name, arguments}]`, `retraso`, `piezas`), `transcriptions` (por defecto `[enunciado]`), `responses_replies`, `responses_mode`, `web_search_replies`, `completion_replies`, `extraction_replies`, `extraction_mode`, `embedding_replies`, `embedding_map`, `fail_embeddings`, `usage` (objeto `{entrada_tokens, salida_tokens, total_tokens}` o `null`), `transcription_usage`, `mode` y `mode_por_ruta` (p. ej. `"401"`), `delay_seconds`, `speech_delay_seconds`, `speech_seconds` y `proveedor` (overrides de `usar_busqueda_web_nativa`, `modelos`, `voces`).
- Consistencia: el validador exige que la secuencia de nombres de `esperado.herramientas` coincida con la de `tool_calls` de `guion_fake.chat_replies` y que las pistas de `argumentos` coincidan con los argumentos guionizados.
- `guion_fake.proveedor` admite además `capacidades_declaradas` (`stt`, `tts`, `embeddings`: booleanos) para simular un **Proveedor** personalizado sin alguna capacidad (el arnés lo configura con `preset: "custom"` y `base_url` del **Proveedor falso**).
- **Grader**: verifica estado y `assistant.done`, Herramientas en orden, pistas de argumentos, esquema Pydantic de argumentos (también en errores estructurados; se omite solo cuando el código esperado es `argumentos_invalidos`), resultado `ok` o código de error exacto, `pasos_min`/`pasos_max`, texto no vacío y `texto_contiene`, y todos los efectos observables. `clima` usa el stub `FakeOpenMeteo` local; `buscar_web` con `usar_busqueda_web_nativa: false` no se ofrece y devuelve `herramienta_desconocida` si el guion insiste en llamarla.

## Composición del banco `tool_calling` v1

| Categoría | Casos | ES | EN | Qué cubre |
|---|---:|---:|---:|---|
| `una_herramienta` | 16 | 12 | 4 | Las 9 Herramientas y sus acciones; `clima` con stub, `hora_fecha`, `notas` crear/listar/buscar, `listas` crear/listar, `recuerdo` guardar, `buscar_web` con fuentes |
| `multi_herramienta` | 8 | 6 | 2 | Varias Herramientas en el mismo Turno: mismo paso (`tool_calls` en paralelo) y pasos encadenados; notas+abrir web, clima+temporizador, listas crear/añadir/marcar/quitar, recordatorio+notas, recuerdo guardar/olvidar, notas crear/borrar |
| `sin_herramienta` | 5 | 3 | 2 | Charla que no debe llamar Herramientas y no emite eventos de Herramienta |
| `argumentos_invalidos` | 7 | 6 | 1 | `abrir_web` con `javascript:` y sin esquema, `temporizador` con duración 0 o tipo inválido, `notas` con acción desconocida, `listas` sin nombre y `recordatorio` con fecha inválida |
| `error_estructurado` | 10 | 9 | 1 | `fecha_pasada`, `url_invalida` (credenciales), `lista_duplicada`, `nota_no_encontrada`, `lista_no_encontrada`, `elemento_no_encontrado`, `ciudad_no_encontrada` (stub), `aviso_no_encontrado` al cancelar temporizador y recordatorio, y búsqueda web con error 500 del Proveedor (`proveedor_no_disponible`) |
| `buscar_web_desactivada` | 2 | 1 | 1 | Proveedor con `usar_busqueda_web_nativa: false`: `buscar_web` no aparece en `tools` ofrecidas y la llamada devuelve `herramienta_desconocida` |
| `limite_iteraciones` | 2 | 1 | 1 | 5 iteraciones con Herramientas: log `tool_limit_reached`, llamada final sin `tools` con texto o texto de respaldo, Turno `completado`, `pasos_herramientas: 5` |
| **Total** | **50** | **38** | **12** | 24 % en inglés, repartido en las 7 categorías |

- Acciones cubiertas: `hora_fecha`; `clima`; `abrir_web`; `recuerdo` `guardar`/`olvidar`; `notas` `crear`/`listar`/`buscar`/`borrar`; `listas` `crear`/`listar`/`anadir`/`marcar`/`quitar`; `temporizador` `crear`/`listar`/`cancelar`; `recordatorio` `crear` (absoluto y relativo, `fecha_hora`/`en_minutos`/`en_horas`)/`listar`/`cancelar`; `buscar_web`.
- Las acciones `cancelar` se cubren por su camino de error estructurado (`aviso_no_encontrado`) porque los Avisos nuevos reciben UUID aleatorio y el guion del **Proveedor falso** no puede conocerlo de antemano.
## Banco `memoria` v1

- **Archivo**: `evals/bancos/memoria.json` (`banco: "memoria"`, `version: 1`, `n_casos: 30`).
- **Manifiesto SHA-256**: `c6b4da10ca931d96f113c4ae3ac369d7f03e51a3f8893b90c2fd014caa31a8ce` (calculado por `python -m evals manifest --banco memoria` sobre el JSON canónico sin `manifiesto`; cualquier cambio en el banco invalida el hash).
- **Composición (30 escenarios, 7 categorías)**:
  - `guardar_explicito` (4): la **Herramienta** `recuerdo` guarda hechos/preferencias («recuerda que…»); incluye nombre y alergia críticos y recuperación en un **Turno** siguiente.
  - `guardar_automatico` (5): extracción estructurada en segundo plano (`extraction_replies` con operaciones `guardar`, incluida una extracción con dos altas y una alergia marcada crítico por el dominio); incluye fallo de extracción (`extraction_mode: "500"`) y salida inválida sin romper el **Turno** ni la **Memoria**.
  - `actualizar_preferencia` (5): extracción con `actualizar` sobre un **Recuerdo** existente (ciudad, comida, voz/idioma, mascota, trabajo) que cambia el contenido sin duplicar.
  - `contradecir` (4): un hecho contradictorio se propone con `guardar` y se fusiona por similitud de embeddings (`embedding_map` con vectores cercanos ≥ umbral 0.85); queda un solo **Recuerdo** con el contenido nuevo, que se inyecta en el prompt siguiente en lugar del viejo (ciudad, nombre, alergia, mascota).
  - `olvidar` (4): «olvida que…» con `recuerdo`, baja por extracción (`olvidar` con `contenido_anterior`), olvido con fraseo distinto resuelto por coincidencia léxica y olvido inexistente con error estructurado `recuerdo_no_encontrado`; el **Recuerdo** olvidado deja de inyectarse.
  - `aislar_perfiles` (4): dos **Perfiles** A y B con **Recuerdos** distintos, críticos, contenido idéntico guardado por ambos (con ids distintos) y un **Perfil** vacío; se exige 0 contaminación en API y prompt.
  - `fallback_sin_embeddings` (4): `fail_embeddings: true` en el **Turno** de recuperación, capacidad de embeddings ausente (`proveedor.capacidades_declaradas.embeddings=false`), **Recuerdos** guardados sin vector (`embedding` NULL) y presupuesto de tokens por defecto (600) donde el **Recuerdo** más viejo no cabe y no se inyecta; el **Turno** queda `completado` con `modo_recuperacion: "fallback"` y `recuerdos_inyectados > 0`.
- **Caso**: `id`, `categoria`, `enunciado` (resumen del escenario), `pasos` (1–3) y `esperado`, con `notas` opcional. Cada paso es un **Turno** guionizado:
  ```json
  {
    "id": "mem-001-guardar-explicito-nombre",
    "categoria": "guardar_explicito",
    "enunciado": "…",
    "pasos": [
      {
        "perfil": "A",
        "enunciado": "recuerda que me llamo Ana",
        "guion_fake": {
          "chat_replies": [
            {"texto": "", "tool_calls": [{"id": "call_recuerdo_nombre", "name": "recuerdo", "arguments": {"accion": "guardar", "contenido": "El Usuario se llama Ana"}}]},
            {"texto": "Lo recordaré: te llamas Ana."}
          ]
        }
      },
      {"perfil": "A", "enunciado": "¿Cómo me llamo?", "guion_fake": {"chat_replies": [{"texto": "Te llamas Ana."}]}}
    ],
    "esperado": {
      "turnos": [{"estado": "completado", "herramientas": []}, {"estado": "completado", "herramientas": []}],
      "recuerdos": {
        "A": {"exactos": ["El Usuario se llama Ana"], "cantidad": 1, "criticos": [{"contiene": "Ana", "critico": true}]}
      },
      "prompt": [{"turno": 1, "perfil": "A", "contiene": ["El Usuario se llama Ana"]}],
      "metricas": [
        {"turno": 0, "perfil": "A", "modo_recuperacion": "fallback", "recuerdos_inyectados": 0},
        {"turno": 1, "perfil": "A", "modo_recuperacion": "vectorial", "recuerdos_inyectados": 1}
      ]
    },
    "notas": "…"
  }
  ```
- **Guion por paso**: `guion_fake` admite las mismas claves que en `tool_calling` (`chat_replies` no vacío obligatorio, `transcriptions`, `extraction_replies`, `extraction_mode`, `embedding_map`, `embedding_replies`, `fail_embeddings`, `usage`, `proveedor`…). `extraction_replies` contiene objetos `{"operaciones": [...]}` con operaciones válidas `guardar`/`actualizar`/`olvidar` (o una cadena cruda para probar una salida inválida). En el banco, `id` de una operación es siempre `null` porque los ids de **Recuerdo** se generan en tiempo de ejecución: las actualizaciones y bajas referencian el **Recuerdo** existente por `contenido_anterior` o por similitud de embeddings.
- **Expectativas**:
  - `esperado.turnos[i]`: `estado` (`completado` por defecto) y `herramientas` (lista ordenada con el mismo formato que `tool_calling`); el validador exige que coincida con los `tool_calls` de `chat_replies` del paso.
  - `esperado.recuerdos[perfil]`: `exactos` compara el conjunto de contenidos finales de `/api/memories` con `normalizar_contenido` (minúsculas, sin acentos ni signos, espacios colapsados; sin orden); `cantidad` exige el número exacto; `contiene`/`no_contiene` buscan subcadenas sobre el contenido normalizado; `criticos` es una lista de `{"contiene", "critico"}` que exige algún **Recuerdo** con ese fragmento normalizado y el booleano `critico`.
  - `esperado.prompt[]`: `{"turno", "perfil", "contiene"?, "no_contiene"?}` comprueba el bloque de **Recuerdos** inyectado en el system prompt de la primera petición de chat del **Turno** (`Recuerdos relevantes del Usuario:` / `Relevant user memories:`), con subcadenas normalizadas sobre las líneas inyectadas.
  - `esperado.metricas[]`: `{"turno", "perfil", "modo_recuperacion"?, "recuerdos_inyectados"?}` compara contra la línea `turn_metrics` del **Turno** (`modo_recuperacion`: `vectorial`, `fallback` o `ninguna`).
  - El validador offline exige exactamente 30 casos con los conteos por categoría, ids únicos, 1–3 pasos no vacíos, `chat_replies` no vacío, operaciones de extracción válidas, expectativas no vacías, herramientas esperadas consistentes con el guion, fragmentos esperados anclados al guion (lo que se espera guardado o inyectado aparece en el guion y lo que se espera ausente aparece en los pasos) y cobertura mínima de cada categoría.
- **Arnés y grader** (`evals/memoria.py`): ejecuta cada escenario contra el backend real (WebSocket + REST + PostgreSQL con pgvector) con el **Proveedor falso**, estrena **Perfiles** UUID por escenario (A y B en `aislar_perfiles`) y **Conversación** nueva por paso. Tras cada **Turno** completado espera la petición de extracción y la quiescencia de `/api/memories` y del registro de peticiones del **Proveedor falso** con timeouts acotados (3 s, sondeo cada 20 ms), sin `sleep` largos. Verifica estado vía API, eventos WebSocket, prompt recibido por el **Proveedor falso** y `turn_metrics`. El grader devuelve errores legibles por expectativa incumplida y dos contadores explícitos (esperados 0):
  - `contaminacion_perfiles`: un mismo `id` de **Recuerdo** visible en la API de dos **Perfiles**, o una línea inyectada en el prompt de un **Perfil** cuyo contenido solo existe en el otro **Perfil**.
  - `duplicados_residuales`: **Recuerdos** duplicados (mismo contenido normalizado o coincidencia textual) o contradicciones residuales (el contenido viejo que debía actualizarse o fusionarse sigue presente junto al nuevo).

## Banco `interrupcion` v1 y arnés de navegador

- **Archivo**: `evals/bancos/interrupcion.json` (`schema_version: 1`, `banco: "interrupcion"`, `version: 1`, `n: 9`).
- **Manifiesto SHA-256**: `21d0051ba31229e67f31922480d0d4e9e20fc9a26af83e96b5b4f233b7b6cb38` (mismo mecanismo canónico que `tool_calling` y `memoria`: JSON sin `manifiesto`, claves ordenadas, sin espacios y UTF-8; cualquier cambio en el banco o en los hashes de fixtures invalida el hash hasta correr `python -m evals manifest --banco interrupcion`).
- **Validador offline** (`evals/interrupcion.py`, despachado desde `evals/esquema.py`): valida esquema, composición, coherencia entre `guion_fake` y `esperado`, que los WAV y sus etiquetas existan, que los SHA-256 declarados de banco, WAV y etiquetas coincidan con los archivos, que los intervalos de las etiquetas sean contiguos y cubran `[0, duracion_ms]`, y que los fixtures de `sin_voz` no tengan voz etiquetada y el de `voz_corta` mida menos de 250 ms. `python -m evals validar` lo incluye sin cambiar la validación de `tool_calling` ni `memoria`.
- **Checkouts Windows existentes (`core.autocrlf=true`)**: los `.etiquetas.json` de `frontend/e2e/fixtures/` y los bancos de `evals/bancos/` se versionan y comparan por SHA-256 de sus bytes en LF. Si el checkout se creó antes de las reglas `text eol=lf` de `.gitattributes`, los fixtures pueden seguir en CRLF aunque los blobs no cambien. Un `git checkout --` común puede no reescribir archivos que Git considera limpios (índice/stat sin cambios), así que **forzá la reescritura solo de los JSON versionados que necesitan LF**: obtené la lista con `git ls-files`, borralos y restaurálos desde Git. **Advertencia:** esto descarta cambios locales sin commitear en esos JSON trackeados; si tenés ediciones locales en ellos, guardalas o commitealas antes (no se tocan WAVs ni JSON no trackeados).
  En bash (Git Bash/WSL/Linux), desde la raíz del repo:
  ```bash
  git ls-files -z -- \
    'frontend/e2e/fixtures/*.etiquetas.json' \
    'frontend/e2e/fixtures/eval/*.etiquetas.json' \
    'backend/evals/bancos/*.json' \
    | xargs -0 rm -f --
  git ls-files -z -- \
    'frontend/e2e/fixtures/*.etiquetas.json' \
    'frontend/e2e/fixtures/eval/*.etiquetas.json' \
    'backend/evals/bancos/*.json' \
    | xargs -0 git checkout --
  ```
  En PowerShell (Windows), desde la raíz del repo:
  ```powershell
  $archivos = git ls-files -- 'frontend/e2e/fixtures/*.etiquetas.json' 'frontend/e2e/fixtures/eval/*.etiquetas.json' 'backend/evals/bancos/*.json'
  $archivos | ForEach-Object { Remove-Item -Force -LiteralPath $_ }
  git checkout -- $archivos
  ```
  Luego, desde `backend/`, corré `python -m evals validar`. El working tree debe quedar en LF (`git ls-files --eol frontend/e2e/fixtures backend/evals/bancos` muestra `w/lf`). `scripts/eval/etiquetar_wavs.py` escribe las etiquetas con `newline="\n"` para que regenerarlas en Windows no reintroduzca CRLF.
- **Arnés**: `frontend/e2e/eval-interrupcion.spec.ts` (script `npm run eval:interrupcion`). Corre en Chromium headless con `--use-file-for-fake-audio-capture=<wav>%noloop` contra la app compilada (`vite preview`), el backend real con PostgreSQL y el **Proveedor falso** guionizado por `POST /__script`. Cada escenario parte de un **Perfil** y una **Conversación** nuevos, sin red externa y con la clave ficticia `sk-e2e`.
- **Stack para la corrida** (igual que el job `e2e` de CI; PowerShell o bash, desde la raíz del repo):

```bash
# 1) Proveedor falso (8787) y backend real (8000) desde backend/
python -m tests.fake_provider_server &
OPENAI_BASE_URL=http://127.0.0.1:8787/v1 OPENAI_API_KEY=sk-e2e \
  CORS_ORIGINS=http://127.0.0.1:4173 \
  DATABASE_URL=postgresql+asyncpg://vox:vox@localhost:5433/vox \
  uvicorn app.main:app --host 127.0.0.1 --port 8000 &
# 2) Frontend compilado (4173) desde frontend/
npm ci --no-audit --no-fund
npm run build
npx vite preview --host 127.0.0.1 --port 4173 --strictPort &
# 3) Corrida de la eval (desde frontend/; el stack debe estar listo)
npm run eval:interrupcion
```

- **Salida del resultado crudo**: si `VOX_EVAL_SALIDA` está definida, el spec escribe el JSON en esa ruta (absoluta, o relativa a la raíz del repo); si no, en un archivo temporal del sistema (`os.tmpdir()/vox-eval-interrupcion/interrupcion-<ISO>.json`) para no ensuciar el árbol. En CI el job `e2e` define `VOX_EVAL_SALIDA=${{ runner.temp }}/eval-interrupcion.json`. `VOX_EVAL_CASOS=id1,id2` permite filtrar escenarios para depuración (no se usa en la corrida versionada). El spec escribe el resultado aunque haya fallos y luego falla el test con el detalle de los escenarios fallidos.
- **Commit de la corrida**: el arnés de backend (`evals/arnes.py:commit_actual`) y el spec de Playwright resuelven el commit con `git rev-parse HEAD`; si git no está disponible, falla el comando o el HEAD es inválido, **no** se registra `"desconocido"`: el CLI devuelve código `1` con un mensaje claro y el spec lanza un error claro antes de escribir el resultado. El spec de Interrupción acepta `VOX_EVAL_COMMIT=<sha>` para fijar el commit sin checkout git (por ejemplo en CI); en el arnés de backend se puede pasar `commit=` a `ejecutar_banco` o usar un checkout git válido.
- **Precalentamiento del arnés**: antes de pulsar **Manos libres** por la UI, el spec hace `fetch` del worklet de captura, el modelo Silero VAD y los WASM de ONNX Runtime y abre/cierra un `AudioContext` con el worklet cargado. En esta máquina eso redujo la pérdida inicial de audio del micrófono falso (entre `getUserMedia` y la conexión del `MediaStreamAudioSourceNode`) de ~160–266 ms a ~15–74 ms; el anclaje de tiempos igualmente la absorbe (ver abajo). No cambia el código de la app.

### Escenarios del banco `interrupcion` v1

| id | Categoría | Fixture | Silencio de cierre | Qué verifica |
|---|---|---|---:|---|
| `int-001-manos-libres-cierre-900` | `manos_libres` | `manos-libres` | 900 ms | 1 activación, 1 envío tras el cierre, Turno completado y persistido con los textos guionizados |
| `int-002-manos-libres-cierre-500` | `manos_libres` | `manos-libres` | 500 ms | La pausa etiquetada de ~599 ms entre ráfagas supera el cierre: 2 activaciones, 2 envíos (el primero puede quedar `interrumpido` durante `pensando`), último Turno completado |
| `int-003-manos-libres-cierre-2000` | `manos_libres` | `manos-libres` | 2000 ms | 1 activación, 1 envío ~2000 ms después del fin de voz, Turno completado |
| `int-004-sin-voz-silencio-puro` | `sin_voz` | `silencio` | 900 ms | 0 activaciones, 0 envíos, 0 Conversaciones (falso positivo) |
| `int-005-sin-voz-ruido` | `sin_voz` | `ruido` | 900 ms | 0 activaciones, 0 envíos, 0 Conversaciones con ruido blanco sin voz (falso positivo) |
| `int-006-voz-corta-fn-documentado` | `voz_corta` | `voz-corta` | 900 ms | Voz etiquetada de ~170 ms (< habla mínima 250 ms): 0 activaciones, 0 envíos; se reporta como FN documentado |
| `int-007-voz-en-ingles` | `voz_en_ingles` | `voz-ingles` | 900 ms | Voz en inglés: 1 activación, 1 envío, Turno completado en una Conversación con `idioma=en` |
| `int-008-interrupcion-hablando` | `interrupcion_hablando` | `interrupcion` | 900 ms | Fase previa `Hablando`, segundo tramo activa VAD, audio detenido en cliente y sin reanudarse, `cancel` WS, Turno 1 persistido `interrumpido` con el texto alcanzado, Turno 2 completado, prompt del Turno 2 con el Turno interrumpido |
| `int-009-interrupcion-pensando` | `interrupcion_pensando` | `interrupcion` | 900 ms | Fase previa `Pensando`, segundo tramo activa VAD antes de texto/audio, `cancel` WS, Turno 1 persistido `interrumpido` con `texto_usuario="hola vox"` y `texto_asistente=""`, Turno 2 completado, prompt del Turno 2 con el Turno interrumpido |

### WAV etiquetados y método de etiquetado

Los WAV viven en `frontend/e2e/fixtures/` (los dos existentes se reutilizan sin modificarse) y `frontend/e2e/fixtures/eval/` (nuevos), cada uno con su `<nombre>.etiquetas.json` hermano. Todos son mono, 16 bit, 22 050 Hz, sin PII (voz sintética con textos fijos y ruido pseudoaleatorio).

| Fixture | WAV / etiquetas | Duración | Tramos de voz etiquetados | Origen |
|---|---|---:|---|---|
| `manos-libres` | [WAV](../../frontend/e2e/fixtures/manos-libres.wav) / [etiquetas](../../frontend/e2e/fixtures/manos-libres.etiquetas.json) | 8929 ms | `[708, 1207]`, `[1806, 3163]` (pausa 599 ms) | Fixture existente; voz es-ES sintetizada ("hola, manos libres") |
| `interrupcion` | [WAV](../../frontend/e2e/fixtures/interrupcion.wav) / [etiquetas](../../frontend/e2e/fixtures/interrupcion.etiquetas.json) | 14218 ms | `[509, 1048]`, `[7503, 8431]` | Fixture existente; voz es-ES sintetizada ("hola vox" / "espera un momento") |
| `silencio` | [WAV](../../frontend/e2e/fixtures/eval/silencio.wav) / [etiquetas](../../frontend/e2e/fixtures/eval/silencio.etiquetas.json) | 3000 ms | — | 3,0 s de ceros |
| `ruido` | [WAV](../../frontend/e2e/fixtures/eval/ruido.wav) / [etiquetas](../../frontend/e2e/fixtures/eval/ruido.etiquetas.json) | 3500 ms | — | Ruido blanco con `random.Random(20261221)`, amplitud uniforme int16 en `[-3932, 3932]` |
| `voz-corta` | [WAV](../../frontend/e2e/fixtures/eval/voz-corta.wav) / [etiquetas](../../frontend/e2e/fixtures/eval/voz-corta.etiquetas.json) | 3000 ms | `[698, 868]` (170 ms) | "sí" con Microsoft Helena Desktop (Rate=3), padding a 3,0 s |
| `voz-ingles` | [WAV](../../frontend/e2e/fixtures/eval/voz-ingles.wav) / [etiquetas](../../frontend/e2e/fixtures/eval/voz-ingles.etiquetas.json) | 6000 ms | `[429, 1197]`, `[1606, 2385]` | "Hello Vox, what time is it?" con Microsoft Zira Desktop (Rate=0), padding a 6,0 s |

- **Generación reproducible** (`scripts/eval/generar_fixtures_voz.py`): los WAV nuevos se generan una sola vez con System.Speech (SAPI) de Windows y `wave`/`random` de la biblioteca estándar, y se commitean; las pruebas y CI **no** generan audio en runtime. Las voces SAPI usadas son `Microsoft Helena Desktop` (es-ES) y `Microsoft Zira Desktop` (en-US), verificadas instaladas en la máquina de generación; si no están, el script falla con la lista de voces disponibles. `manos-libres.wav` e `interrupcion.wav` no se tocan.
- **Etiquetado reproducible** (`scripts/eval/etiquetar_wavs.py`): deriva las etiquetas del audio real, no de comentarios: envolvente RMS con ventana de 20 ms, hop de 10 ms, umbral de -40 dBFS (RMS 0,01), unión de huecos ≤ 120 ms y descarte de tramos activos < 40 ms. Los tramos activos se etiquetan `voz` (o `ruido` en el fixture de ruido) y el complemento `silencio`; los intervalos cubren exactamente `[0, duracion_ms]` sin huecos ni solapes. Cada JSON guarda formato, `wav_sha256`, parámetros del método, `intervalos` y `tramos_voz`. El banco repite los SHA-256 de WAV y etiquetas y el validador offline los verifica.
- **No reutilizables directamente por P4**: los WAV etiquetados y el banco `interrupcion` no forman parte del paquete de escenarios textuales que P4 puede reutilizar; la reutilización de P4 alcanza a los bancos `tool_calling` y `memoria` (ver [Reutilización](#reutilización-por-p4-eval-lab-es)). Los WAV se publican bajo la licencia MIT del repositorio solo como evidencia reproducible.

### Instrumentación, anclaje de tiempos y métricas

El spec instrumenta la página con `addInitScript` (sin tocar código de producto) y combina cuatro fuentes:

1. **Fases visibles**: `MutationObserver` sobre `main [role="status"]` registra los cambios de texto (`En espera`, `Escuchando`, `Pensando`, `Hablando`) con `performance.now()`. Una **activación del VAD** es cada transición registrada a `Escuchando`.
2. **WebSocket**: subclase de `window.WebSocket` que registra cada frame saliente (`utterance`, `cancel`) y entrante (`turn.accepted`, `transcript.user`, `assistant.delta`, `assistant.done`, etc.) con `performance.now()`. Un **envío** es un frame saliente `utterance`.
3. **Audio del cliente**: parche de `AudioBufferSourceNode.prototype.start/stop` para registrar inicio y parada de cada reproducción TTS.
4. **Captura PCM**: proxy de `AudioWorkletNode` que registra cada trama de 512 muestras a 16 kHz (32 ms) con su timestamp y RMS.

**Anclaje de la línea de tiempo del WAV**: las tramas capturadas no empiezan necesariamente en el sample 0 del WAV (el micrófono falso empieza a sonar con `getUserMedia` y el pipeline del worklet se conecta unos ms después). Para cada escenario con voz, se busca el desfase `offset` entero (0–2000 ms) que maximiza el F1 entre la máscara activa observada (`RMS ≥ 0,01`) y los `tramos_voz` etiquetados (ventana de 32 ms); si hay meseta de óptimos se toma el punto medio. Un evento en tiempo de página `T` se mapea a `offset + tramas_entregadas(T) × 32 ms`, interpolando linealmente entre timestamps de tramas. La resolución es de una trama (32 ms) y el F1 de anclaje quedó entre 0,94 y 1,00 en los escenarios con voz de la corrida versionada; el spec falla si el F1 baja de 0,5.

Definiciones de métricas (todas en ms sobre la línea de tiempo del WAV; percentiles nearest-rank como en `evals/estadistica.py`, con N explícito en cada resumen):

- **Falsos positivos (FP)**: escenarios `sin_voz` (silencio puro o ruido) con al menos una activación del VAD o un envío. Se informan además las activaciones y envíos totales en `sin_voz`.
- **Falsos negativos (FN)**: activaciones de voz válida esperadas que no ocurrieron (9 esperadas en total: 1+2+1 de `manos_libres`, 1 de `voz_en_ingles` y 2+2 de las dos interrupciones), más los FN documentados de `voz_corta` (su único tramo de voz mide 170 ms, por debajo del habla mínima de 250 ms de `ConfigVad`; se espera 0 activaciones). El resumen separa `falsos_negativos_voz_valida`, `falsos_negativos_documentados` y `falsos_negativos` total.
- **`deteccion_inicio_ms`**: desde el inicio del tramo de voz etiquetado (primer `tramos_voz[0].inicio_ms`) hasta que la fase `Escuchando` se hace visible en el DOM. Incluye los 250 ms de habla mínima, el render de React, el observador y el retraso/cola del worker ONNX de Silero VAD (la primera activación de una página nueva incluye el arranque del worker; las posteriores son más rápidas). N = cantidad de activaciones emparejadas (9 en la corrida versionada; en `manos_libres` 500 ms las dos activaciones se emparejan con los dos tramos, y en el resto la primera activación con el primer tramo).
- **`envio_fin_voz_ms`**: desde el fin del último tramo de voz etiquetado anterior hasta el frame WS `utterance`; se calcula para cada envío y se agrupa por `silencio_cierre_ms` configurado. Incluye el **Silencio de cierre** configurado, la cuantización de tramas y el retraso del worker VAD. El criterio binario `envio_respeta_cierre` exige `error >= silencio_cierre_ms - 200 ms` (holgura por la resolución de anclaje de 32 ms y el umbral RMS).
- **Interrupción**:
  - `interrupcion_inicio_voz_a_parada_cliente_ms`: inicio del segundo tramo etiquetado → `AudioBufferSourceNode.stop()` en el cliente (solo aplica si había audio sonando; en `pensando` no hay parada).
  - `interrupcion_inicio_voz_a_cancel_enviado_ms`: inicio del segundo tramo → frame WS saliente `cancel`.
  - `interrupcion_inicio_voz_a_persistido_ms`: inicio del segundo tramo → frame WS entrante `assistant.done` con estado `interrumpido` del Turno 1 (el backend lo emite después de `_persistir_turno`, así que marca recibo de `cancel` + persistencia).
  - `interrupcion_escuchando_a_*`: las mismas marcas ancladas a la fase visible `Escuchando` de la interrupción. `interrupcion_escuchando_a_parada_cliente_ms` (≈ −1,8 ms) e `interrupcion_escuchando_a_cancel_enviado_ms` (≈ −2,2 ms) son un artefacto del anclaje RMS a tramas de 32 ms del WAV: `detener()` y `socket.send({type:"cancel"})` ocurren sincrónicamente en el callback del VAD antes del commit del observador de fase (`MutationObserver` en el microtask), no un tiempo físico negativo; las métricas desde el inicio de voz etiquetado (`interrupcion_inicio_voz_a_*`) son positivas. Se publican los valores crudos sin recortar.
  - `interrupcion_cancel_enviado_a_persistido_ms`: frame WS `cancel` → `assistant.done` interrumpido.
  - `% audio detenido`: interrupciones con audio sonando en las que `stop()` se registró y no hubo un nuevo `start` antes de persistir el Turno interrumpido. En `pensando` no había audio sonando; se informa `interrupciones_con_audio_sonando` como denominador y `audio_detenido = null` en ese escenario.
  - `% persistido interrumpido`: Turno 1 leído de `GET /api/conversations/{id}` con `estado="interrumpido"`, `texto_usuario` esperado y `texto_asistente` igual al texto alcanzado por los deltas (`assistant.delta`) y al `assistant.done` interrumpido; en `hablando` debe ser no vacío y contener el fragmento guionizado, en `pensando` es vacío.
  - `% contexto conservado`: el Turno 2 completado se persiste a continuación en la misma Conversación con los textos guionizados, y la petición de chat en streaming del Turno 2 recibida por el Proveedor falso (`POST /__peticiones`, ruta `/v1/chat/completions`) contiene en sus mensajes previos de `user`/`assistant` el Turno interrumpido (texto de Usuario y texto alcanzado si no está vacío) y todos los fragmentos declarados en `contexto_siguiente.mensajes_previos_contienen`. En modo `fake` la respuesta del Turno 2 es guionizada: se verifica que el prompt lleva el contexto y que la continuación se persiste en la misma Conversación; **no** se evalúa la calidad de un modelo.
- **Criterios binarios y condiciones**: los checks funcionales son binarios (conteos exactos de activaciones/envíos, estados `completado`/`interrumpido`, textos persistidos, audio detenido, contexto en el prompt) y no usan umbrales de tiempo salvo la cota inferior del cierre (`cierre - 200 ms`). Todos los tiempos son cotas del entorno headless (Chromium headless, worker ONNX en WASM, backend y Proveedor falso locales, sin dispositivo móvil ni red real) y se publican con N, fecha, commit y condiciones del equipo en el JSON crudo.

### Resultado crudo versionado de `interrupcion`

- **Archivo**: [evals/resultados/20261222-011407-interrupcion-fake.json](resultados/20261222-011407-interrupcion-fake.json) (SHA-256 del archivo `d9e4e4649a50b480017e7658ac309a0f8ffd67fc61f85ed04f64466190b1379f`).
- **Corrida**: fecha `2026-12-22T01:16:22.131Z` (UTC), commit `efa39946fe2bb511755cd42895b87c96ef881f55`, modo `fake`, proveedor `fake`, banco `interrupcion` v1, SHA-256 histórico del manifiesto al momento de la corrida `896483b4708852d390ceaa479e02404cd1ead21a62df220236adf872f7bff18c` (el JSON crudo conserva ese hash; el banco actual normalizado a LF tiene manifiesto `21d0051ba31229e67f31922480d0d4e9e20fc9a26af83e96b5b4f233b7b6cb38`), N=9.
- **Condiciones**: Chromium headless `161.0.8219.4` (Playwright), Windows 10.0.26300 x64, AMD Ryzen 7 5700U (16 hilos), 37,8 GB RAM, Node `v22.12.0`, app en `http://127.0.0.1:4173`, Proveedor falso en `http://127.0.0.1:8787`, micrófono falso con `--use-file-for-fake-audio-capture=<wav>%noloop`.
- **Resumen**: 9/9 escenarios OK; FP VAD 0/2 escenarios sin voz (0 activaciones, 0 envíos); FN VAD total 1 (1 documentado en `voz_corta`, 0 en voz válida: 9/9 activaciones esperadas detectadas); 2 interrupciones, audio detenido 1/1 con audio sonando (100 %), persistidas como `interrumpido` 2/2 (100 %), contexto conservado 2/2 (100 %).
- **Tiempos (ms, nearest-rank)**:
  - `deteccion_inicio_ms`: N=9, p50 630,60, p95 961,86.
  - `envio_fin_voz_ms`: N=9, p50 966,50, p95 2037,84. Por Silencio de cierre: 500 ms N=2 p50 532,47 / p95 571,93; 900 ms N=6 p50 966,50 / p95 1046,06; 2000 ms N=1 p50 = p95 2037,84.
  - Interrupción: `inicio_voz_a_parada_cliente_ms` N=1 289,90; `inicio_voz_a_cancel_enviado_ms` N=2 p50 290,00 / p95 455,46; `inicio_voz_a_persistido_ms` N=2 p50 323,69 / p95 508,74; `escuchando_a_parada_cliente_ms` N=1 -1,80; `escuchando_a_cancel_enviado_ms` N=2 p50 -2,20 / p95 -1,70; `escuchando_a_persistido_ms` N=2 p50 31,99 / p95 51,08; `cancel_enviado_a_persistido_ms` N=2 p50 33,69 / p95 53,28.
- **Límites de la corrida**: N chico (9 escenarios; 1–9 muestras por métrica, p95 con N<5 es solo el máximo observado); los tiempos de detección incluyen el arranque del worker ONNX de Silero en una página nueva y los de envío pueden superar el Silencio de cierre si el worker tiene cola; el anclaje tiene resolución de 32 ms; el texto alcanzado en `hablando` depende del instante de corte (en esta corrida "Hola, soy Vox. Estoy aqui para ayudarte "); la voz es sintetizada por SAPI y no representa micrófonos, acentos ni ruido reales; no hay prueba con Proveedor real de audio.

Tabla generada con `python -m evals tablas evals/resultados/20261222-011407-interrupcion-fake.json`:

| Modo | Banco | N | OK | FP VAD | FN VAD | Audio detenido | Persistido interrumpido | Contexto conservado | Detección p50/p95 (ms) | Envío p50/p95 (ms) |
|---|---|---|---|---|---|---|---|---|---|---|
| fake (determinista) | interrupcion v1 | 9 | 9/9 | 0 | 1 (1 doc.) | 1/1 (100.0 %) | 2/2 (100.0 %) | 2/2 (100.0 %) | 630.6 / 961.9 | 966.5 / 2037.8 |

| Categoría | N | OK |
|---|---|---|
| interrupcion_hablando | 1 | 1/1 |
| interrupcion_pensando | 1 | 1/1 |
| manos_libres | 3 | 3/3 |
| sin_voz | 2 | 2/2 |
| voz_corta | 1 | 1/1 |
| voz_en_ingles | 1 | 1/1 |

El JSON crudo guarda además `condiciones`, `resumen` completo (VAD, interrupción, tiempos con N), `por_categoria` y `escenarios[]` con `observado` por escenario (anclaje, fases en tiempo WAV, envíos con error, Turnos persistidos, tiempos de interrupción, prompt del Turno 2, texto alcanzado). El resumen también está en `docs/evaluacion-voz.md` (sección de Interrupción y Manos libres).

## Banco `latencia` v1 y arnés de latencia y costo

- **Archivo**: `evals/bancos/latencia.json` (`schema_version: 1`, `banco: "latencia"`, `version: 1`, `n_casos: 6`).
- **Manifiesto SHA-256**: `7f7cde9971dad78f49df5ffcda7d3407e0ad41a416cea63f1f1e4aea12fad14d` (mismo mecanismo canónico que el resto de bancos; cualquier cambio en el banco invalida el hash hasta correr `python -m evals manifest --banco latencia`).
- **Composición (6 escenarios fijos, uno por categoría)**:

| id | Categoría | Guion del Proveedor falso | Expectativa |
|---|---|---|---|
| `lat-001-sin-herramienta` | `sin_herramienta` | saludo, una frase de respuesta ("Hola, soy Vox.") | Turno `completado`, 0 Herramientas, 1 frase TTS |
| `lat-002-una-herramienta` | `una_herramienta` | tool_call a `hora_fecha` y segundo paso con respuesta | Turno `completado`, `hora_fecha`, 1 frase TTS |
| `lat-003-varias-frases-tts` | `varias_frases_tts` | respuesta de 3 frases ("Soy Vox. Hablo poco. Y escucho mucho.") | Turno `completado`, 3 frases TTS (3 síntesis) |
| `lat-004-interrumpido` | `interrumpido` | respuesta de 4 frases en `piezas` con `retraso` 0,3 s | el arnés envía `cancel` al recibir el primer `assistant.audio`; Turno `interrumpido` |
| `lat-005-fallido` | `fallido` | `mode_por_ruta` `{"/v1/chat/completions": "500"}` | Turno `fallido`, código `proveedor_no_disponible`, sin audio |
| `lat-006-memoria-con-inyeccion` | `memoria_con_inyeccion` | `precarga` no medida con la Herramienta `recuerdo` `guardar` y Turno medido «¿Dónde vivo?» | Turno `completado` con `recuerdos_inyectados >= 1` y `modo_recuperacion=vectorial` |

- **Validador offline** (`evals/latencia.py`, despachado desde `evals/esquema.py`): exige exactamente 6 escenarios (uno por categoría), coherencia entre `esperado.herramientas` y los `tool_calls` del guion, expectativas por categoría (`frases_tts >= 3` en `varias_frases_tts`; `cancelar_tras` y `retraso > 0` con al menos 2 fragmentos/frases en `interrumpido`; `codigo_error_turno` y error inyectado en `fallido`; `precarga` con `recuerdo` `guardar` y `recuerdos_inyectados_min >= 1` en `memoria_con_inyeccion`) y rechaza inyectar errores en escenarios que no esperan `fallido`.
- **Arnés** (`evals/latencia.py`, integrado a `python -m evals run --banco latencia --modo fake`): ejecuta cada escenario `--repeticiones` veces contra el backend real, PostgreSQL y el Proveedor falso, con un **calentamiento declarado de 1 Turno no medido** antes de la primera repetición. Cada repetición estrena Perfil y Conversación; en `memoria_con_inyeccion` corre primero la precarga no medida en el mismo Perfil y verifica `GET /api/memories`. En `interrumpido`, el hilo principal envía `{"type":"cancel"}` por el WebSocket al recibir el primer `assistant.audio`; el `retraso` de 0,3 s por pieza deja streaming pendiente de forma determinista. En `fallido`, un `turn.failed` con el código esperado es el resultado válido del escenario: cuenta en la tasa de error y no es un error del arnés.
- **Métricas y esquema del resultado crudo**: mismo esquema de nivel superior que el resto (`schema_version`, `fecha`, `commit`, `modo`, `proveedor`, `modelos`, `banco`, `configuracion`, `resumen`, `casos`) con `configuracion = {semilla, repeticiones, max_casos, presupuesto_max_usd, calentamiento}` y `por_escenario` en lugar de `por_categoria`. Se añaden `condiciones` (sistema operativo, CPU, núcleos, Python y base de datos sin credenciales) y `tabla_precios` (`null` en fake). Por caso: `id`, `categoria`, `repeticion`, `passed` (expectativas), `estado` (`completado`/`interrumpido`/`fallido`/`error`), `error` (solo `fallido` del Proveedor o error del arnés), `errores`, `error_code`, `herramientas_llamadas`, `frases_tts` (eventos `assistant.audio`), `interrumpido`, `cancel_enviado`, `recuerdos_inyectados`, `modo_recuperacion`, `latencia_ms`, `stt_ms`, `contexto_ms`, `primer_delta_ms`, `tts_ms`, `primer_audio_ms`, `total_ms`, `tokens` (`entrada`/`salida`/`total`/`disponible`), `costo_usd` y `turn_metrics` resumido. El JSON no guarda PII real, audio, vectores ni Clave; sí puede incluir textos sintéticos de los escenarios en `errores`/efectos (y los resultados de `tool_calling` y `memoria` incluyen además respuestas/argumentos del modelo y Recuerdos de prueba necesarios para auditar fallos).
- **Agregados** (`resumen` global y cada entrada de `por_escenario`, con p50/p95 nearest-rank y media): `n`, `intentos`, `aciertos` (expectativas cumplidas), `estados` (`completado`, `interrumpido`, `fallido`, `error`), `fallidos`, `interrupciones`, `errores` (del arnés), `tasa_error = fallidos / intentos`, `tasa_error_ic95_wilson`, `primer_audio_ms` (`n`, p50, p95, media), `etapas_ms` (`stt_ms`, `contexto_ms`, `primer_delta_ms`, `tts_ms`, `total_ms`), `tokens` y `costo_usd`/`costo_medio_usd`. Las etapas son las de `turn_metrics`: `stt_ms` recepción → fin de STT; `contexto_ms` fin de STT → prompt listo (incluye recuperación e inyección de Memoria); `primer_delta_ms` fin de contexto → primer delta; `tts_ms` inicio → primera síntesis lista; `primer_audio_ms` recepción → primer `assistant.audio`; `total_ms` recepción → fin del Turno. Las interrupciones son estado propio y no cuentan como error.
- **Costo**: en modo fake los modelos falsos no tienen tarifa verificada, así que `costo_usd` es `null` ("no disponible" en tablas y reporte) aunque el Proveedor falso reporte uso determinista. Si se pasa una tabla de precios versionada (fecha, fuente, `entrada_usd_por_millon`/`salida_usd_por_millon`), el costo por Turno se calcula solo si hay uso reportado y ambos precios; si falta algo queda `null`. No se estiman tarifas aproximadas.

### Corrida determinista publicada de `latencia` v1 (N=20)

- **Archivo**: [`evals/resultados/20261222-020346-latencia-fake.json`](resultados/20261222-020346-latencia-fake.json) (SHA-256 del archivo `da2dee90544c4d7280929685de75ddc06afc7fad18afd6f4b5a3d331ac4ed15c`).
- **Corrida**: fecha `2026-12-22T02:03:46+00:00`, commit `fb4562f293f101e922722e51576bb8335dd93113`, modo `fake`, proveedor `fake`, banco `latencia` v1 (`7f7cde9971dad78f49df5ffcda7d3407e0ad41a416cea63f1f1e4aea12fad14d`), `repeticiones=20`, `max_casos=null`, `presupuesto_max_usd=null`, `calentamiento=1` (1 Turno no medido). Condiciones: Windows 11 10.0.26300 x64 (`Windows-11-10.0.26300-SP0`), AMD64 Family 23 Model 104 (16 hilos), Python 3.13.0, PostgreSQL con pgvector en `localhost:5433/vox_t07` (base de pruebas), sin red externa.
- **Resultado**: 120 intentos (6 escenarios × 20): `completado` 80, `interrumpido` 20, `fallido` 20; 120/120 expectativas cumplidas (el escenario `fallido` inyecta el 500 del Proveedor por diseño); interrupciones 20; tasa de error 16.7 % (20/120, IC 95 % Wilson [11.1 %, 24.4 %]); tokens 1220/700 (entrada/salida, uso determinista del Proveedor falso); costo "no disponible" (`costo_usd: null`, modelos falsos sin tarifa).
- **Tiempos (ms, nearest-rank, N=120 salvo las etapas sin dato en Turnos fallidos)**:
  - Tiempo a primer audio: N=100, p50 2397.13, p95 3038.46.
  - `stt_ms`: N=120, p50 516.10, p95 682.25; `contexto_ms`: N=120, p50 621.92, p95 755.16; `primer_delta_ms`: N=100, p50 626.02, p95 1153.99; `tts_ms`: N=100, p50 523.99, p95 678.50; `total_ms`: N=120, p50 2680.64, p95 3570.56.
- **Por escenario** (primer audio p50/p95 y total p50/p95, ms): `sin_herramienta` 2259.1/2835.3 y 2340.4/2870.4; `una_herramienta` 2734.5/3310.5 y 2762.9/3338.6; `varias_frases_tts` 2271.8/2890.0 y 3433.6/4015.3; `interrumpido` 2434.3/2894.0 y 2956.1/3421.1; `memoria_con_inyeccion` 2214.8/2523.7 y 2279.1/2569.4; `fallido` sin primer audio y total 1727.9/2049.5. La tabla completa por etapa está en [`docs/evaluacion-voz.md`](../../docs/evaluacion-voz.md) y se obtiene con `python -m evals tablas evals/resultados/20261222-020346-latencia-fake.json`.
- **Lectura y límites**: todas las cifras son overhead propio del pipeline en el entorno de pruebas (`TestClient`, PostgreSQL y Proveedor falso locales, sin red ni modelo real): no representan la latencia de un LLM real. N=20 por escenario (100–120 muestras globales); el escenario `fallido` no tiene primer audio ni TTS por diseño; el calentamiento de 1 Turno no se cuenta. La corrida real publicada se describe en la sección siguiente.

### Corrida real publicada de `latencia` v1 (opencode-go, N=5 por escenario)

- **Archivo**: [`evals/resultados/20261223-162527-latencia-opencode-go.json`](resultados/20261223-162527-latencia-opencode-go.json) (SHA-256 del archivo `68449d2a5c3d74e947b9ea1bbd16e1be7680d069d4d1e4e8e9a0128aecbf1736`).
- **Corrida**: fecha `2026-12-23T16:25:33+00:00`, commit `d9a83046233c017fc88aa4a233d8d79a4335d468`, modo `opencode-go`, proveedor `opencode-go`, modelos `chat=deepseek-v4.1-flash`, `stt=fake-determinista`, `tts=fake-determinista`, `embeddings=text-embedding-3-small`, banco `latencia` v1 (`7f7cde9971dad78f49df5ffcda7d3407e0ad41a416cea63f1f1e4aea12fad14d`), `repeticiones=5`, `max_casos=null`, `presupuesto_max_usd=0.5`, `calentamiento=1`, `tope_salida_tokens=4096`, upstream `https://opencode.ai/inference/go/openai/v1`.
- **Condiciones**: Windows 11 10.0.26300 x64 (`Windows-11-10.0.26300-SP0`), AMD64 Family 23 Model 104 (16 hilos), Python 3.13.0, PostgreSQL con pgvector en `localhost:5433/vox_t07`; red del proveedor OpenCode Go para chat y embeddings (reales) y STT/TTS falsos deterministas locales; `TestClient` y Proveedor puente en la misma máquina.
- **Diseño del modo real** (todos los escenarios del banco corren; ninguno excluido):
  - `sin_herramienta`, `una_herramienta` y `varias_frases_tts`: Turno real con el modelo configurado; del `guion_fake` del banco solo se usa la transcripción (texto que devuelve el STT falso) y `speech_seconds` (WAV del TTS falso); `chat_replies` no se usa.
  - `memoria_con_inyeccion`: precarga no medida con un Turno real («recuerda que vivo en Rosario») sobre el mismo Perfil; el Recuerdo se guarda por la Herramienta `recuerdo` o por la extracción automática del Turno y se verifica `GET /api/memories` no vacío; luego se mide el Turno real «¿Dónde vivo?», que exige `recuerdos_inyectados >= 1` y `modo_recuperacion=vectorial`. El costo de la precarga no se atribuye al Turno medido y queda en `uso_proveedor.totales`.
  - `interrumpido`: streaming real; el arnés envía `{"type":"cancel"}` por WebSocket al recibir el primer `assistant.audio` (`cancelar_tras=primer_audio`, también soporta `primer_delta`); el Turno se persiste y reporta `interrumpido` con `cancel_enviado=true`.
  - `fallido`: el puente inyecta un 500 en `/v1/chat/completions` (`chat_mode`, documentado como `fallo_inyectado: "chat_mode"`), sin llamar al upstream; el Turno responde `turn.failed` con `proveedor_no_disponible` y sin audio. Es un fallo diseñado: cuenta en la tasa de error y no es error del arnés.
  - **Criterio real** (`criterio_grader: "equivalencia-latencia-real-v1"`): siguen estrictos estado del Turno, Herramientas esperadas/ausentes, `codigo_error_turno`, `recuerdos_inyectados_min` con `modo_recuperacion=vectorial` y `cancel_enviado`; las expectativas derivadas del guion fake se relajan solo en el número exacto de frases TTS (se exige al menos 1 audio emitido en escenarios completados y al menos 2 en `varias_frases_tts` porque el texto lo decide el modelo real). El resultado literal se conserva en `casos[].grader_literal`, `resumen.aciertos_literal` y `grader_real`.
  - **Medición y costo**: las etapas salen de `turn_metrics` (backend real); `stt_ms`/`tts_ms` incluyen el salto HTTP local al puente con audio falso; `contexto_ms` incluye el embedding real de la consulta y la recuperación; `primer_delta_ms` y `total_ms` incluyen red y modelo del chat real. `casos[].tokens` y `casos[].costo_usd` suman las llamadas upstream del Turno medido (incluida la extracción en segundo plano que dispara); `resumen.costo_usd` suma los Turnos medidos y `uso_proveedor.totales` incluye además el calentamiento y la precarga. El costo real de cada llamada upstream es `usage.opencode.list_cost` (`billing_source: "go-plus"`), nunca una estimación; `tabla_precios` (fecha `2026-12-21`, fuente `docs/opencode-go.md`) solo estima el peor costo antes de cada llamada para el tope de presupuesto.
- **Resultado**: 30 intentos (6 escenarios × 5): `completado` 20, `interrumpido` 5, `fallido` 5; 30/30 expectativas con el criterio real (14/30 con el grader literal); tasa de error 16.7 % (5/30, IC 95 % Wilson [7.3 %, 33.6 %], los 5 `fallido` inyectados). Tokens de los Turnos medidos 84 177/11 650 (ent/sal, total 95 827); uso total del proveedor 239 llamadas (118 upstream, 121 locales), 114 408/13 469 tokens (ent/sal) en `uso_proveedor.totales`. Costo real: `resumen.costo_usd = 0.01688103` USD (medio `0.0005627` USD/Turno medido); `uso_proveedor.totales.list_cost_usd = costo_usd = 0.0204609` USD con calentamiento y precarga; `billing_source=go-plus`; las 5 llamadas de chat del escenario `fallido` quedaron con `fallo_inyectado="chat_mode"`, `upstream=false`, `status=500` y `costo_usd=0`.
- **Tiempos (ms, nearest-rank)**:
  - Tiempo a primer audio: N=25 (sin los 5 `fallido`), p50 4985.32, p95 10137.89.
  - `stt_ms`: N=30, p50 467.99, p95 541.63; `contexto_ms`: N=30, p50 1145.59, p95 1312.46; `primer_delta_ms`: N=25, p50 2703.29, p95 7776.23; `tts_ms`: N=25, p50 465.97, p95 480.22; `total_ms`: N=30, p50 5704.57, p95 10626.99.
  - Por escenario (primer audio p50/p95 y total p50/p95, ms): `sin_herramienta` 4469.1/4797.6 y 5904.7/6216.3; `una_herramienta` 6223.5/7307.7 y 6718.2/7808.6; `varias_frases_tts` 4734.4/39098.9 y 7024.5/41005.6; `interrumpido` 5351.8/10137.9 y 5516.4/10627.0; `memoria_con_inyeccion` 4661.1/5614.6 y 5012.2/6111.4; `fallido` sin primer audio y total 2125.2/2964.6. La tabla completa está en [`docs/evaluacion-voz.md`](../../docs/evaluacion-voz.md) y se obtiene con `python -m evals tablas evals/resultados/20261223-162527-latencia-opencode-go.json`.
- **Límites de la corrida**: N=5 por escenario (p95 con N=5 es el máximo observado o casi; no es una cola estable, y `varias_frases_tts` tiene un p95 de 39,1 s por una llamada lenta puntual al modelo); incluye la red y el modelo del proveedor en chat/embeddings, pero STT/TTS son falsos locales (no mide audio real ni latencia de audio); `interrumpido` corta tras el primer audio (1 frase TTS); `fallido` no mide chat ni TTS; el costo de `resumen` excluye calentamiento y precarga (están en `uso_proveedor.totales`); el calentamiento es 1 Turno no medido. El modo de audio real (`opencode-console`) es un modo previsto pendiente de créditos y no implementado en Fase B (ticket 14).

## Resultado crudo JSON

Un archivo por corrida en `evals/resultados/<YYYYMMDD-HHMMSS>-<banco>-<modo>.json`:

```json
{
  "schema_version": 1,
  "fecha": "2026-12-22T00:20:11+00:00",
  "commit": "86b463125f0a595ccabe19759c4405659a42bb6e",
  "modo": "fake",
  "proveedor": "fake",
  "modelos": {"chat": "fake-model", "stt": "fake-stt", "tts": "fake-tts", "embeddings": "fake-embeddings"},
  "banco": {"id": "tool_calling", "version": 1, "sha256": "7a786c2ad87983d3e2a03c88bfb3d46d09f8b57dbd8852c48419c5b5d617a0f5", "n": 50},
  "configuracion": {"semilla": 0, "repeticiones": 1, "max_casos": null, "presupuesto_max_usd": null},
  "resumen": {
    "n": 50,
    "aciertos": 50,
    "exactitud": 1.0,
    "ic95_wilson": [0.9287, 1.0],
    "latencia_ms": {"p50": 3461.12, "p95": 5238.09},
    "pasos_medios": 2.2,
    "tokens": {"entrada": 1285, "salida": 784, "total": 2069, "disponible": true},
    "costo_usd": null,
    "tasa_error": 0.0,
    "errores": 0
  },
  "por_categoria": {
    "una_herramienta": {"n": 16, "aciertos": 16, "exactitud": 1.0, "ic95_wilson": [0.8064, 1.0], "latencia_ms": {"p50": 3236.33, "p95": 5130.5}, "pasos_medios": 2.0, "tokens": {"entrada": 369, "salida": 224, "total": 593, "disponible": true}, "costo_usd": null, "tasa_error": 0.0, "errores": 0}
  },
  "casos": [
    {
      "id": "tc-001-una-herramienta-hora-fecha",
      "categoria": "una_herramienta",
      "repeticion": 0,
      "passed": true,
      "estado": "ok",
      "error": null,
      "errores": [],
      "herramientas_esperadas": ["hora_fecha"],
      "herramientas_llamadas": ["hora_fecha"],
      "pasos": 2,
      "latencia_ms": 4543.57,
      "turn_metrics": {
        "estado": "completado",
        "error_code": null,
        "stt_ms": 2202.655, "contexto_ms": 720.364, "primer_delta_ms": 1067.734, "tts_ms": 507.018,
        "primer_audio_ms": 4498.208, "total_ms": 4543.567,
        "pasos_herramientas": 2,
        "recuerdos_inyectados": 0,
        "modo_recuperacion": "fallback",
        "herramientas": [{"nombre": "hora_fecha", "call_id": "call_hora_1", "ok": true, "error": null, "duracion_ms": 0.171}],
        "uso": {"disponible": true, "llamadas": 5, "llamadas_con_uso": 3, "entrada_tokens": 23, "salida_tokens": 14, "total_tokens": 37, "por_operacion": {}}
      }
    }
  ]
}
```

*(valores reales de la corrida `20261222-002011-tool_calling-fake.json`, anterior al campo `condiciones`; el ejemplo muestra el resumen, una categoría y el primer caso). Los resultados nuevos agregan `condiciones` (plataforma/SO, CPU, núcleos, Python y host/puerto/base de base de datos sin credenciales; en modo real, proveedor/upstream); los JSON versionados antes del campo no se reescriben ni se completan y el reporte muestra «no registrada en el crudo (corrida anterior al campo)».*

Significado de los campos por caso:

- `estado`: `"ok"` si el Turno se ejecutó y terminó con `assistant.done`; `"error"` si hubo un fallo del **Proveedor** (`turn.failed`) o del arnés. En `error`, `error` es `{"tipo": "proveedor", "codigo": "<code>"}` o `{"tipo": "arnes", "codigo": "..."}` y `errores` queda vacío.
- `errores`: lista de incumplimientos de expectativa del grader (estado, herramientas, argumentos, resultado, pasos, texto, efectos).
- `passed`: `true` solo si `estado == "ok"` y `errores` está vacío.
- `tasa_error` y `errores` (en `resumen`/`por_categoria`): proporción y conteo de casos con `estado == "error"`, separados de los fallos de expectativa. `aciertos` cuenta solo `passed: true`.
- `costo_usd`: `null` significa "no disponible" (sin tabla de precios verificada); las tablas muestran "no disponible".
- `latencia_ms` del caso: `turn_metrics.total_ms` si existe (recepción del audio → fin del Turno), o tiempo de pared del arnés si no hubo métricas.
- `pasos`: `turn_metrics.pasos_herramientas` (vueltas del bucle de Herramientas / llamadas al modelo con herramientas).
- El JSON no contiene la clave ficticia de sesión, tokens de autorización ni audio; sí incluye los textos sintéticos de los escenarios, argumentos/errores del modelo y Recuerdos de prueba necesarios para auditar fallos (nunca PII real). Los logs de producción (`turn`/`turn_metrics`) y las trazas OTel no llevan contenido de conversación, Recuerdos, audio, vectores ni Clave.

### Corrida determinista del banco `tool_calling` v1

El resultado crudo vigente de `tool_calling` v1 es `evals/resultados/20261222-002011-tool_calling-fake.json` (fecha `2026-12-22T00:20:11+00:00`, commit `86b463125f0a595ccabe19759c4405659a42bb6e`, modo `fake`, banco `tool_calling` v1, SHA-256 `7a786c2ad87983d3e2a03c88bfb3d46d09f8b57dbd8852c48419c5b5d617a0f5`, N=50). Resultado: 50/50, exactitud 100.0 % con IC 95 % de Wilson [92.9 %, 100.0 %], 2.20 pasos medios, 1285/784 tokens (entrada/salida), costo "no disponible", tasa de error 0.0 %. La corrida histórica del tracer bullet de 3 casos permanece en `evals/resultados/20261221-232706-tool_calling-fake.json`.

Tabla generada con `python -m evals tablas evals/resultados/20261222-002011-tool_calling-fake.json`:

| Modo | Banco | N | Aciertos | Exactitud (IC 95 %) | p50 (ms) | p95 (ms) | Pasos | Tokens (ent/sal) | Costo (USD) | Tasa de error |
|---|---|---|---|---|---|---|---|---|---|---|
| fake (determinista) | tool_calling v1 | 50 | 50/50 | 100.0 % [92.9, 100.0] | 3461.1 | 5238.1 | 2.20 | 1285/784 | no disponible | 0.0 % |

| Categoría | N | Aciertos | Exactitud (IC 95 %) | p50 (ms) | p95 (ms) | Pasos | Costo (USD) |
|---|---|---|---|---|---|---|---|
| argumentos_invalidos | 7 | 7/7 | 100.0 % [64.6, 100.0] | 3211.4 | 3382.1 | 2.00 | no disponible |
| buscar_web_desactivada | 2 | 2/2 | 100.0 % [34.2, 100.0] | 3195.7 | 3746.4 | 2.00 | no disponible |
| error_estructurado | 10 | 10/10 | 100.0 % [72.3, 100.0] | 3868.4 | 4292.2 | 2.20 | no disponible |
| limite_iteraciones | 2 | 2/2 | 100.0 % [34.2, 100.0] | 7537.0 | 7864.8 | 5.00 | no disponible |
| multi_herramienta | 8 | 8/8 | 100.0 % [67.6, 100.0] | 4442.7 | 5238.1 | 2.88 | no disponible |
| sin_herramienta | 5 | 5/5 | 100.0 % [56.6, 100.0] | 2766.7 | 3461.1 | 1.00 | no disponible |
| una_herramienta | 16 | 16/16 | 100.0 % [80.6, 100.0] | 3236.3 | 5130.5 | 2.00 | no disponible |

Las latencias son las de esa corrida determinista en el entorno de pruebas (incluyen el overhead del `TestClient`, PostgreSQL y el **Proveedor falso**; no representan la red ni un modelo real).

### Resultado crudo del banco `memoria`

Mantiene el mismo esquema de nivel superior que `tool_calling` (`schema_version`, `fecha`, `commit`, `modo`, `proveedor`, `modelos`, `banco`, `configuracion`, `resumen`, `por_categoria`, `casos`) y lo amplía con:

- `contaminacion_perfiles`: total de eventos de contaminación entre **Perfiles** en la corrida (esperado `0`).
- `duplicados_residuales`: total de **Recuerdos** duplicados o contradicciones residuales (esperado `0`).
- `latencia_inyeccion_ms`: `{"p50", "p95"}` en ms, derivada de `turn_metrics.contexto_ms` de los **Turnos** (recuperación de **Memoria** + construcción del prompt), es decir, **fin de STT → prompt listo**. También aparece dentro de `resumen` y de cada entrada de `por_categoria`.
- `resumen` y `por_categoria`: `n`, `aciertos`, `exactitud`, `ic95_wilson`, `latencia_inyeccion_ms`, `tasa_error` y `errores` (conteo de casos con `estado == "error"`).
- Cada caso de `casos[]`: `id`, `categoria`, `repeticion`, `passed`, `estado`, `error`, `errores`, `perfiles` (etiqueta `A`/`B` → UUID del **Perfil**), `pasos`, `recuerdos_finales`, `contaminacion_perfiles` y `duplicados_residuales`.
  - `pasos[]`: `indice`, `perfil`, `estado` del **Turno**, `error_code`, `herramientas_llamadas`, `prompt_recuerdos` (líneas del bloque de **Recuerdos** inyectadas en el system prompt recibido por el **Proveedor falso**), `latencia_ms` y `turn_metrics` (resumen con `estado`, `contexto_ms`, `recuerdos_inyectados`, `modo_recuperacion`, `uso`…).
  - `recuerdos_finales`: por **Perfil**, lista de `{"id", "contenido", "critico"}` leída de `GET /api/memories`. Solo contiene los datos ficticios del banco.
- **Corrida versionada**: `evals/resultados/20261222-001136-memoria-fake.json` (SHA-256 del archivo `20b53a264a1322a38cced2622afb9fa2c3c310174d49191b396ed85302a249e3`), generada con `python -m evals run --banco memoria --modo fake` sobre el commit `6dde5f1`, banco `memoria` v1 (`c6b4da10ca931d96f113c4ae3ac369d7f03e51a3f8893b90c2fd014caa31a8ce`). Resultado: 30/30, exactitud 1.0 (IC 95 % Wilson [0.8865, 1.0]), latencia de inyección p50 701.66 ms / p95 909.19 ms, 0 contaminaciones entre **Perfiles**, 0 duplicados residuales y tasa de error 0.0 %, en modo `fake` (verifica arnés, contrato y grader, no la calidad de un modelo; condiciones de la máquina del worktree).

Tabla generada con `python -m evals tablas evals/resultados/20261222-001136-memoria-fake.json`:

| Modo | Banco | N | Aciertos | Exactitud (IC 95 %) | Inyección p50 (ms) | Inyección p95 (ms) | Contaminación | Duplicados residuales | Tasa de error |
|---|---|---|---|---|---|---|---|---|---|
| fake (determinista) | memoria v1 | 30 | 30/30 | 100.0 % [88.7, 100.0] | 701.7 | 909.2 | 0 | 0 | 0.0 % |

| Categoría | N | Aciertos | Exactitud (IC 95 %) | Inyección p50 (ms) | Inyección p95 (ms) | Tasa de error |
|---|---|---|---|---|---|---|
| actualizar_preferencia | 5 | 5/5 | 100.0 % [56.6, 100.0] | 712.4 | 930.6 | 0.0 % |
| aislar_perfiles | 4 | 4/4 | 100.0 % [51.0, 100.0] | 648.2 | 856.2 | 0.0 % |
| contradecir | 4 | 4/4 | 100.0 % [51.0, 100.0] | 688.5 | 842.8 | 0.0 % |
| fallback_sin_embeddings | 4 | 4/4 | 100.0 % [51.0, 100.0] | 691.4 | 859.7 | 0.0 % |
| guardar_automatico | 5 | 5/5 | 100.0 % [56.6, 100.0] | 720.1 | 919.4 | 0.0 % |
| guardar_explicito | 4 | 4/4 | 100.0 % [51.0, 100.0] | 677.5 | 909.2 | 0.0 % |
| olvidar | 4 | 4/4 | 100.0 % [51.0, 100.0] | 666.9 | 1054.8 | 0.0 % |

## Estadística y tablas

- **Proporciones**: intervalo de confianza de Wilson al 95 % con `z = 1.959963984540054`, redondeado a 4 decimales en JSON. Con `n = 0` se publica `[0.0, 1.0]`.
- **Latencias**: percentil nearest-rank: `rango = ceil(p/100 · n)`, elemento `rango - 1` de los datos ordenados, redondeado a 2 decimales. `p50` y `p95` se calculan sobre `latencia_ms` de los casos (tool calling), sobre `contexto_ms` de los pasos (memoria) o sobre las marcas de tiempo del resultado crudo del banco `interrupcion`.
- **Tablas Markdown**: `evals.tablas.tabla_resumen(resultado)`, `tabla_categorias(resultado)`, `tablas_markdown(resultado)` y `tabla_consolidada(resultados)` para `tool_calling`. Para resultados con `banco.id == "memoria"`, `tablas_markdown` y `python -m evals tablas` usan `tabla_resumen_memoria(resultado)` (con IC, inyección p50/p95, contaminación, duplicados y tasa de error) y `tabla_categorias_memoria(resultado)` (por categoría con inyección p50/p95 y tasa de error). Para `banco.id == "interrupcion"` usan `tabla_resumen_interrupcion(resultado)` (OK, FP/FN del VAD, audio detenido, persistido interrumpido, contexto conservado y p50/p95 de detección y envío) y `tabla_categorias_interrupcion(resultado)`. Para `banco.id == "latencia"` usan `tabla_resumen_latencia(resultado)` (modo, condición —fake = overhead propio sin red ni modelo—, N, estados, interrupciones, tasa de error con IC, primer audio y total p50/p95, tokens y costo) y `tabla_escenarios_latencia(resultado)` (por escenario: N, estados, p50/p95 de primer audio, STT, contexto, primer delta, TTS y total, tasa de error con IC y costo). La etiqueta de modo `fake` se muestra como `fake (determinista)`; el costo ausente como `no disponible`.
- **Reporte consolidado** (`evals/reporte.py`, `python -m evals reporte`): genera `docs/evaluacion-voz.md` a partir de los resultados crudos (selecciona la corrida más reciente por banco y modo) con problema, método, bancos y hashes, condiciones por corrida, tablas por suite, qué prueba y qué no prueba cada modo, análisis de fallos, límites y comandos de reproducción. Las cifras no se escriben a mano; `python -m evals reporte --verificar` y `tests/test_evals_reporte.py` fallan si el documento queda desincronizado de los JSON.

## Estructura

- `evals/bancos/`: bancos JSON versionados con manifiesto embebido: `tool_calling.json` v1 (50 casos), `memoria.json` v1 (30 escenarios), `interrupcion.json` v1 (9 escenarios con WAV etiquetados) y `latencia.json` v1 (6 escenarios de medición).
- `evals/resultados/`: resultados crudos JSON versionados de los bancos: `tool_calling` fake (`20261221-232706-tool_calling-fake.json` tracer de 3 casos y `20261222-002011-tool_calling-fake.json` de 50), `memoria` fake (`20261222-001136-memoria-fake.json`), `interrupcion` fake (`20261222-011407-interrupcion-fake.json`), `latencia` fake (`20261222-020346-latencia-fake.json`) y las tres corridas reales `opencode-go` (`20261223-154537-tool_calling-opencode-go.json`, `20261223-160435-memoria-opencode-go.json` y `20261223-162527-latencia-opencode-go.json`).
- `evals/esquema.py`: carga, validación offline y manifiesto SHA-256; despacha por `banco` a `memoria` y `interrupcion`.
- `evals/interrupcion.py`: validación específica del banco `interrupcion` (fixtures, etiquetas, SHA-256, expectativas y coherencia con el guion).
- `evals/memoria.py`: validación específica del banco `memoria`, grader determinista de **Memoria** y arnés de escenarios (Perfiles UUID, extracción en segundo plano con espera acotada, captura de prompt y `turn_metrics`).
- `evals/estadistica.py`: Wilson y percentiles nearest-rank.
- `evals/grader.py`: grader determinista de tool calling (argumentos, resultados, pasos, texto, eventos, API, herramientas ofrecidas y logs).
- `evals/arnes.py`: arnés contra backend real + Proveedor falso + stub local de Open-Meteo + captura de `turn_metrics`, herramientas ofrecidas y logs del Turno; deriva el banco `memoria` a `evals/memoria.py`.
- `evals/resultados.py`: agregación y guardado de resultados crudos.
- `evals/tablas.py`: generador de tablas Markdown (tool calling, memoria, interrupcion y latencia).
- `evals/latencia.py`: validación del banco `latencia`, arnés de latencia y costo y agregación por escenario/global (estados, etapas, tokens, costo, tasa de error).
- `evals/reporte.py`: generador/verificador del reporte consolidado `docs/evaluacion-voz.md` desde los JSON crudos.
- `evals/cli.py` y `evals/__main__.py`: CLI `python -m evals`.
- `frontend/e2e/eval-interrupcion.spec.ts`: arnés de navegador (Playwright) para `interrupcion` v1.
- `frontend/e2e/fixtures/` y `frontend/e2e/fixtures/eval/`: WAV etiquetados y sus JSON `*.etiquetas.json`.
- `scripts/eval/generar_fixtures_voz.py` y `scripts/eval/etiquetar_wavs.py`: generación reproducible de los WAV nuevos y derivación de etiquetas RMS.
- Pruebas: `tests/test_evals_estadistica.py`, `tests/test_evals_esquema.py`, `tests/test_evals_grader.py`, `tests/test_evals_banco_tool_calling.py`, `tests/test_evals_arnes.py`, `tests/test_evals_tablas.py`, `tests/test_evals_memoria_esquema.py`, `tests/test_evals_memoria_grader.py`, `tests/test_evals_memoria_arnes.py`, `tests/test_evals_memoria_tablas.py`, `tests/test_evals_interrupcion_esquema.py`, `tests/test_evals_interrupcion_tablas.py`, `tests/test_evals_latencia_esquema.py`, `tests/test_evals_latencia_arnes.py`, `tests/test_evals_latencia_tablas.py`, `tests/test_evals_reporte.py` y `tests/test_fake_provider_server.py` (endpoint `/__peticiones`).

## Reutilización por P4 (Eval-lab ES)

Los bancos `tool_calling` (50 casos, manifiesto SHA-256 `7a786c2ad87983d3e2a03c88bfb3d46d09f8b57dbd8852c48419c5b5d617a0f5`) y `memoria` (30 escenarios, manifiesto SHA-256 `c6b4da10ca931d96f113c4ae3ac369d7f03e51a3f8893b90c2fd014caa31a8ce`) son originales de **Vox** y se publican bajo la licencia [MIT](../../LICENSE). **P2 confirma que P4 (Eval-lab ES) puede reutilizar hasta 20 escenarios de los bancos de tool calling y memoria de Vox con atribución al repositorio (`JuanAresse/asistente-ia-voz`), cita del banco/versión y de su hash SHA-256**, conservando la licencia MIT y sin PII ni secretos. El banco `interrupcion` y sus WAV etiquetados quedan fuera de esa reutilización: son evidencia reproducible de este repositorio y su audio sintetizado depende de voces SAPI de Windows. El banco `latencia` tampoco forma parte del paquete reutilizable por P4: sus escenarios miden el overhead propio del pipeline de Vox con el Proveedor falso y no son escenarios de evaluación de calidad transferibles.

## CI

El job `backend` de `.github/workflows/ci.yml` ejecuta, sin red externa y tras migrar la base:

```bash
python -m evals validar
python -m evals run --banco tool_calling --modo fake --no-guardar
python -m evals run --banco memoria --modo fake --no-guardar
python -m evals run --banco latencia --modo fake --no-guardar --repeticiones 1
python -m evals reporte --verificar
```

`run` valida primero el banco y ejecuta los 50 casos de `tool_calling`, los 30 escenarios de `memoria` o los 6 escenarios de `latencia` en modo `fake` contra el backend real y PostgreSQL (sin guardar resultado); es una corrida que verifica el arnés y el contrato, no la calidad de un modelo. En CI `latencia` corre acotada con `--repeticiones 1` (6 Turnos, incluido el calentamiento) para no disparar el tiempo total; la cifra publicada en `docs/evaluacion-voz.md` es la de N=20 por escenario del resultado crudo versionado. `reporte --verificar` comprueba que `docs/evaluacion-voz.md` siga derivándose exactamente de los JSON crudos. `validar` incluye también el banco `interrupcion` (esquema, fixtures, etiquetas y hashes) sin levantarse el stack.

El job `e2e` de `.github/workflows/ci.yml` levanta el Proveedor falso, el backend y `vite preview` como se describe arriba y corre `npx playwright test` con `VOX_EVAL_SALIDA=${{ runner.temp }}/eval-interrupcion.json`: los 15 E2E existentes más el escenario de eval `interrupcion` v1 (1 test que recorre sus 9 escenarios y escribe el resultado crudo en el archivo temporal del runner, sin ensuciar el árbol).

`run` valida primero el banco y ejecuta los 50 casos de `tool_calling` o los 30 escenarios de `memoria` en modo `fake` contra el backend real y PostgreSQL (sin guardar resultado); es una corrida de varios minutos que verifica el arnés y el contrato, no la calidad de un modelo.

## Modo `opencode-go` (corrida real con Proveedor puente)

El modo `opencode-go` mide chat y embeddings reales de OpenCode Go manteniendo STT y TTS con audio falso determinista (Go no cubre audio). La clave real nunca entra en la app Vox ni en los resultados: Vox corre en modo servidor contra un **Proveedor puente** local con la clave ficticia `OPENAI_API_KEY=sk-puente-fake`, y solo el proceso del puente lee `OPENCODE_API_KEY`.

### Requisitos y clave

- `OPENCODE_API_KEY` en el entorno o en `.env.local` del hub (`portafolio-ai/.env.local`, ruta configurable con `OPENCODE_ENV_LOCAL`). El puente también acepta `OPENCODE_API_KEY` dentro de un `.env.local` encontrado subiendo desde `backend/` hasta el hub.
- Si falta la clave, `python -m evals run --modo opencode-go ...` devuelve código `1` con el mensaje `pendiente de clave OpenCode Go: define OPENCODE_API_KEY en el entorno o en .env.local del hub`, sin escribir resultado y sin imprimir secretos.
- Upstream por defecto: `https://opencode.ai/inference/go/openai/v1` (configurable con `OPENCODE_GO_BASE_URL`; se rechaza `/inference/openai/v1`, que es Console y da 402 con la clave Go).
- Pruebas de contrato sin red con un upstream simulado local: `tests/test_evals_go_real.py`. Ningún test ni job de CI llama a OpenCode Go.

### Comando

```bash
cd backend
export PYTHONPATH="$PWD"
export DATABASE_URL="postgresql+asyncpg://vox:vox@localhost:5433/vox"
python -m evals run --banco tool_calling --modo opencode-go \
  --repeticiones 2 --presupuesto-max-usd 2.0
python -m evals run --banco memoria --modo opencode-go \
  --repeticiones 1 --presupuesto-max-usd 2.0
```

Opciones del modo real: `--presupuesto-max-usd` (por defecto `2.0`), `--modelo-chat` (`deepseek-v4.1-flash`), `--modelo-embeddings` (`text-embedding-3-small`), `--repeticiones`, `--max-casos`, `--salida`, `--no-guardar`. El resultado por defecto se guarda en `evals/resultados/<YYYYMMDD-HHMMSS>-<banco>-opencode-go.json`.

### Qué es real y qué es falso

- **Real (reenviado al upstream)**: `POST /v1/chat/completions` (streaming con `stream_options.include_usage`, resumen no streaming y extracción estructurada con `response_format` json_schema), `POST /v1/embeddings` y `POST /v1/responses` (búsqueda web nativa de la Herramienta `buscar_web`). El puente reenvía el cuerpo (añade `max_tokens`/`max_output_tokens=4096` si la petición no trae tope, para acotar el peor costo) con `Authorization: Bearer <clave real>`, `User-Agent: vox-evals-opencode-go/1.0` y `x-opencode-session`; devuelve la respuesta tal cual (SSE incluido).
- **Falso determinista local (no sale a red)**: `POST /v1/audio/transcriptions` devuelve `{"text": <enunciado del caso o paso>}` y `POST /v1/audio/speech` devuelve un WAV de prueba; los modelos de audio registrados son `fake-determinista`. La Herramienta `clima` usa el stub local `FakeOpenMeteo`; `buscar_web` usa el `/v1/responses` real del puente. Los Perfiles/Conversaciones son UUID nuevos por caso/repetición contra PostgreSQL real.
- **`guion_fake` en modo real**: solo aporta la transcripción (el enunciado), la duración del WAV, los fallos inyectados y las overrides de proveedor. **No** se usan `chat_replies`, `extraction_replies`, `embedding_map` ni `responses_replies`: el modelo real elige Herramientas, textos, argumentos y extracción, y los embeddings son reales.
- **Inyección de fallos documentada** (se responde localmente sin llamar al upstream, marcada `fallo_inyectado` en `uso_proveedor.por_llamada`): `fail_embeddings: true` devuelve 500 en `/v1/embeddings` durante ese paso (cubre `memoria` fallback sin embeddings); `extraction_mode: "500"` devuelve 500 en la extracción estructurada (`mem-007`); `responses_mode: "500"` devuelve 500 en `/v1/responses` (`tc-046`).
- **Overrides de proveedor del guion**: los casos que declaran `proveedor` en `guion_fake` (búsqueda web desactivada en `tc-047`/`tc-048`, capacidades declaradas sin embeddings en `mem-028`) corren en modo cliente compatible contra el puente con clave ficticia `sk-puente-fake` para conservar la capacidad declarada; el resto corre en modo servidor real. En ambos casos la clave real vive solo en el puente.
- **Sesión OpenCode**: en modo servidor Vox envía `x-opencode-session: vox-<perfil_id>-<conversacion_id|conexion_id>` en chat/estructurado (también en embeddings); el puente la reenvía y, si faltara, genera un id estable `vox-evals-go-<hex>` por puente. La sesión es estable por conexión/caso dentro de la corrida.

### Precios, captura de uso y presupuesto

- Tabla versionada `evals/precios.json` (fecha `2026-12-21`, fuente `docs/opencode-go.md`): `deepseek-v4.1-flash` entrada USD 0.15/M y salida USD 0.60/M; `text-embedding-3-small` sin precio por token verificado (`null`, "no disponible"): su costo real se toma de `usage.opencode.list_cost` que OpenCode Go reporta también en embeddings.
- Por cada llamada upstream el puente registra (sin clave ni `Authorization`): caso/repetición/turno, operación (`chat`, `resumen`, `extraccion`, `embeddings`, `busqueda_web`, y `stt`/`tts` locales), modelo pedido y de respuesta, estado, `stream`, latencia, tokens normalizados (`prompt`/`completion`/`total` o `input`/`output`/`total`), `usage.opencode` completo (`billing_source`, `list_cost`, `allowance`, `tokens`) y costo efectivo (`list_cost` o estimación con la tabla; `0.0` en llamadas locales/fallos inyectados).
- El resultado crudo agrega `proveedor: "opencode-go"`, `modelos` reales (`chat`, `embeddings`, `stt`/`tts` = `fake-determinista`), `configuracion` con `presupuesto_max_usd`, `tope_salida_tokens=4096`, `audio` y `upstream_base_url`, y `uso_proveedor: {por_llamada, por_modelo, por_operacion, totales}`. Cada caso guarda `tokens` y `costo_usd`; `resumen` y `por_categoria` agregan `tokens` y `costo_usd` (suma de `list_cost`; estimación si faltara; `null` "no disponible" si no hay precio ni `list_cost`).
- **Presupuesto**: antes de cada llamada real se estima el peor costo con la tabla (`tokens de entrada ≈ bytes/2 + 32` y tope de salida `4096`, o el `max_tokens` recibido). Si el modelo no tiene precio verificado en la tabla (p. ej. `text-embedding-3-small`), la estimación usa una **tarifa de reserva conservadora** explícita (`RESERVA_CONSERVADORA_USD_POR_MILLON = 1.0` USD/M de entrada y salida): es solo una reserva de presupuesto, no un precio publicado, y nunca se publica como `costo_usd`. Bajo un lock se comprueba `gastado + reservado + estimado <= --presupuesto-max-usd` y se reserva el estimado de forma atómica antes de reenviar; si no cabe, el puente responde `402 presupuesto_excedido` localmente sin llamar al upstream y el arnés aborta la corrida con error claro sin guardar resultado. Al terminar cada llamada se libera la reserva y se reconcilia con el costo real: `usage.opencode.list_cost` si vino; si no, la estimación con la tabla de precios verificada si hay uso; si tampoco, se carga la reserva conservadora como gasto (sin publicarla como costo) para que el tope no se pueda eludir. Las llamadas que fallan después de reenviarse (HTTP 5xx, error de transporte o timeout sin uso) consumen la reserva de la misma forma conservadora; solo los rechazos y fallos locales definitivos (402, fallos inyectados, audio falso) no reservan ni gastan. Si el costo real supera o alcanza el tope se marca `presupuesto_agotado` y se corta la corrida. El costo reportado en los JSON sigue siendo solo real (`list_cost` o tarifa verificada) o `null`/"no disponible".

### Grader de tool calling en modo real

El banco `tool_calling` también deriva expectativas del guion fake (frases exactas de `texto_contiene`, mayúsculas/puntuación de argumentos de texto libre, `pasos_min` cuando el guion separa llamadas en pasos y URLs de citas `web.sources`). Sin retocar el banco ni debilitar el grader en silencio, en modo real se evalúa con un criterio propio (`criterio_grader: "equivalencia-tool-calling-real-v1"`) y se conserva el resultado literal:

- Siguen **estrictos**: estado del **Turno** y `assistant.done`, nombres y orden de las **Herramientas** esperadas (y ausencia de no esperadas / `sin_herramientas`), esquema Pydantic de argumentos, `resultado.ok` y código de error esperado (`argumentos_invalidos`, `url_invalida`, `fecha_pasada`, `lista_duplicada`, `herramienta_desconocida`, etc.), `pasos_max`, `texto_no_vacio`, `herramientas_ofrecidas_incluye`/`no_incluye`, efecto `log` (`tool_limit_reached`), `browser.action` y status de la API.
- Se **relajan** solo expectativas derivadas del guion fake: `texto_contiene` se ignora en equivalencia (se conserva en `grader_literal`); `pasos_min` se ignora porque el modelo real puede agrupar **Herramientas** en menos pasos (el tope `pasos_max` sigue estricto); los argumentos de texto libre (`ciudad`, `consulta`, `contenido`, `etiqueta`, `nombre`, `texto`) se comparan por claves normalizadas con la misma regla que Memoria (minúsculas, sin acentos ni signos, raíz de 5 letras, sin stopwords ni genéricos en español e inglés, umbral 2/3 redondeado hacia arriba) y una pista de texto libre ausente no se penaliza si el esquema Pydantic valida otra representación válida (p. ej. `lista_id` en lugar de `nombre` o `nota_id` en lugar de `contenido`), mientras enums, números, fechas, URLs e ids siguen por igualdad; `contiene`/`no_contiene` de efectos API se comparan como subcadena normalizada (minúsculas, sin acentos, signos como espacio y espacios colapsados); en `web.sources` se ignora el `call_id` guionizado en `iguales` y, si `contiene` solo traía URLs `http(s)` del fake, se exige al menos una fuente `http(s)` real en el evento en lugar de las URLs literales (si `contiene` trae texto no-URL, se compara normalizado).
- El JSON crudo guarda por caso `errores` (equivalencia), `passed`, `grader_literal: {passed, errores}` y `criterio_grader`; `resumen`/`por_categoria` agregan `aciertos_literal`, `exactitud_literal` e `ic95_wilson_literal`, y `grader_real` resume el criterio, la regla y ambos conteos. Las tablas muestran la exactitud por equivalencia y el literal entre paréntesis; el modo `fake` no cambia y sigue usando el grader literal.

### Grader de Memoria en modo real

El grader literal del banco `memoria` compara contenidos exactos del guion; el modelo real parafrasea y añade puntuación. Para no debilitar el grader en silencio, en modo real se evalúa con un criterio de equivalencia uniforme (`criterio_grader: "equivalencia-claves-normalizadas-v1"`) y se conserva el resultado literal:

- Claves normalizadas: texto en minúsculas, sin acentos ni signos, raíz de 5 letras por palabra, descartando stopwords y verbos/roles genéricos en español e inglés (`usuario`/`user`, `vox`, `vive`/`lives`, `tiene`, `llama`/`name`, `gusta`/`like`, `encanta`, `prefiere`/`prefers`, `habla`, `trabaja`/`works`, `ahora`, `alergia`/`allergic`, etc.). Un contenido esperado (`exactos`, `contiene`, pistas `contenido`/`contenido_anterior` de `recuerdo`, o líneas del prompt) coincide con un Recuerdo observado si cubre al menos 2/3 (redondeado hacia arriba) de sus claves; `no_contiene` prohíbe si se cubre ese mismo umbral. El emparejamiento de `exactos` es uno a uno. Una pista de texto libre ausente no se penaliza si el resultado/efecto la reemplaza por otra representación válida.
- Siguen **estrictos**: cantidad de Recuerdos por Perfil, estados y `assistant.done`, nombres/orden/resultados de Herramientas, `accion` y demás argumentos no textuales, expectativas de `metricas` (`modo_recuperacion`, `recuerdos_inyectados`), contaminación entre Perfiles = 0 y duplicados/contradicciones residuales = 0.
- El JSON crudo guarda por caso `errores` (equivalencia), `passed`, `grader_literal: {passed, errores}`, `criterio_grader`; en `resumen`/`por_categoria` añade `aciertos_literal`, `exactitud_literal` e `ic95_wilson_literal`, y en `grader_real` resume ambos. Las tablas usan la exactitud por equivalencia y el README publica ambos resultados.

### Resultados reales

Corridas reales con OpenCode Go ejecutadas desde el worktree del ticket 06 (semilla 0, fecha UTC en cada JSON, audio `fake-determinista` local, chat `deepseek-v4.1-flash` y embeddings `text-embedding-3-small`): `tool_calling` y `memoria` sobre el commit `5bb40edafd4401eb5153b89b244d9a0c3bd0ee43` con `--presupuesto-max-usd 2.0`, y `latencia` sobre el commit `d9a83046233c017fc88aa4a233d8d79a4335d468` con `--presupuesto-max-usd 0.5`. La clave real solo vivió en el proceso del puente; los JSON crudos se escanean para comprobar que no aparecen la clave, `Authorization`, `Bearer` ni la clave ficticia del puente.

| Corrida | Archivo | Fecha (UTC) | Modo / N | Equivalencia | Grader literal | Costo real (`list_cost`) | Tasa de error |
|---|---|---|---|---:|---:|---:|---:|
| `tool_calling` (2 reps) | [`resultados/20261223-154537-tool_calling-opencode-go.json`](resultados/20261223-154537-tool_calling-opencode-go.json) | `2026-12-23T15:21:28+00:00` | `opencode-go`, N=100 (50 casos × 2) | 64/100 — 64.0 % (IC 95 % Wilson [54.2, 72.7]) | 22/100 — 22.0 % (IC 95 % [15.0, 31.1]) | 0.0603893 USD | 0.0 % (0 errores de ejecución) |
| `memoria` (1 rep) | [`resultados/20261223-160435-memoria-opencode-go.json`](resultados/20261223-160435-memoria-opencode-go.json) | `2026-12-23T15:45:51+00:00` | `opencode-go`, N=30 (30 escenarios × 1) | 8/30 — 26.7 % (IC 95 % Wilson [14.2, 44.5]) | 2/30 — 6.7 % (IC 95 % [1.8, 21.3]) | 0.05018211 USD | 0.0 % (0 errores de ejecución) |
| `latencia` (5 reps) | [`resultados/20261223-162527-latencia-opencode-go.json`](resultados/20261223-162527-latencia-opencode-go.json) | `2026-12-23T16:25:33+00:00` | `opencode-go`, N=30 (6 escenarios × 5) | 30/30 expectativas (sin `exactitud`/IC en `resumen` de latencia) | 14/30 — 46.7 % (IC 95 % [30.2, 63.9]) | 0.0204609 USD (0.01688103 en Turnos medidos) | 16.7 % (5/30 `fallido` inyectado) |

- **Costo real total de las corridas publicadas**: **USD 0.13103231** (`0.0603893 + 0.05018211 + 0.0204609`, `usage.opencode.list_cost` reportado por el upstream; `billing_source: "go-plus"` en todas las llamadas reales; 410 llamadas upstream en `tool_calling`, 336 en `memoria` y 118 en `latencia`, todas con `usage.opencode` y `list_cost`, más las llamadas locales de audio/fallos inyectados con costo 0.0). Precios de la tabla versionada `evals/precios.json` (`2026-12-21`, `docs/opencode-go.md`).
- **Token y latencia reales**:
  - `tool_calling`: 555164 tokens de entrada / 26511 de salida; latencia por Turno p50 8094.66 ms / p95 16591.55 ms; 2.00 pasos medios.
  - `memoria`: 321929 tokens de entrada / 25245 de salida; latencia de inyección (fin de STT → prompt listo) p50 1168.86 ms / p95 1300.74 ms; 0 contaminaciones entre Perfiles y 3 duplicados/contradicciones residuales.
  - `latencia`: 30 intentos (6 escenarios × 5): `completado` 20, `interrumpido` 5, `fallido` 5; 30/30 expectativas reales (14/30 literales); tasa de error 16.7 % (5/30 `fallido` inyectado por el puente, IC 95 % [7.3, 33.6]); primer audio p50 4985.32 ms / p95 10137.89 ms (N=25 de 30); `total_ms` p50 5704.57 / p95 10626.99; uso total del proveedor 239 llamadas (118 upstream, 121 locales), 114408/13469 tokens; costo real 0.01688103 USD en los 30 Turnos medidos y 0.0204609 USD con calentamiento y precarga.
- **Uso real verificado en el JSON**: `modo: "opencode-go"`, `proveedor: "opencode-go"`, `uso_proveedor.totales.list_cost_usd == costo_usd`, `billing_source: "go-plus"`, `usage.opencode` presente en cada llamada upstream (410/410 y 336/336), por caso `grader_literal: {passed, errores}`, `criterio_grader` y en `resumen`/`por_categoria` los campos `aciertos_literal`, `exactitud_literal` e `ic95_wilson_literal`.
- **Tablas generadas** con `python -m evals tablas` desde los JSON crudos:

`tool_calling`:

| Modo | Banco | N | Aciertos | Exactitud (IC 95 %) | p50 (ms) | p95 (ms) | Pasos | Tokens (ent/sal) | Costo (USD) | Tasa de error |
|---|---|---|---|---|---|---|---|---|---|---|
| opencode-go (real: chat+embeddings; audio falso) | tool_calling v1 | 100 | 64/100 (literal 22/100) | 64.0 % [54.2, 72.7] | 8094.7 | 16591.5 | 2.00 | 555164/26511 | 0.0604 | 0.0 % |

| Categoría | N | Aciertos | Exactitud (IC 95 %) | p50 (ms) | p95 (ms) | Pasos | Costo (USD) |
|---|---|---|---|---|---|---|---|
| argumentos_invalidos | 14 | 0/14 (literal 0/14) | 0.0 % [0.0, 21.5] | 6716.9 | 8072.6 | 1.71 | 0.0072 |
| buscar_web_desactivada | 4 | 0/4 (literal 0/4) | 0.0 % [0.0, 49.0] | 8751.8 | 12020.3 | 1.75 | 0.0025 |
| error_estructurado | 20 | 10/20 (literal 4/20) | 50.0 % [29.9, 70.1] | 9147.5 | 31622.4 | 2.10 | 0.0120 |
| limite_iteraciones | 4 | 0/4 (literal 0/4) | 0.0 % [0.0, 49.0] | 8624.3 | 16591.5 | 2.25 | 0.0030 |
| multi_herramienta | 16 | 14/16 (literal 4/16) | 87.5 % [64.0, 96.5] | 10565.4 | 15099.0 | 2.75 | 0.0125 |
| sin_herramienta | 10 | 10/10 (literal 5/10) | 100.0 % [72.3, 100.0] | 5305.1 | 27948.5 | 1.00 | 0.0040 |
| una_herramienta | 32 | 30/32 (literal 9/32) | 93.8 % [79.9, 98.3] | 7809.1 | 18610.2 | 2.00 | 0.0192 |

`memoria`:

| Modo | Banco | N | Aciertos | Exactitud (IC 95 %) | Inyección p50 (ms) | Inyección p95 (ms) | Contaminación | Duplicados residuales | Tokens (ent/sal) | Costo (USD) | Tasa de error |
|---|---|---|---|---|---|---|---|---|---|---|---|
| opencode-go (real: chat+embeddings; audio falso) | memoria v1 | 30 | 8/30 (literal 2/30) | 26.7 % [14.2, 44.5] | 1168.9 | 1300.7 | 0 | 3 | 321929/25245 | 0.0502 | 0.0 % |

| Categoría | N | Aciertos | Exactitud (IC 95 %) | Inyección p50 (ms) | Inyección p95 (ms) | Tokens (ent/sal) | Costo (USD) | Tasa de error |
|---|---|---|---|---|---|---|---|---|
| actualizar_preferencia | 5 | 0/5 (literal 0/5) | 0.0 % [0.0, 43.5] | 1176.1 | 1263.8 | 59689/6136 | 0.0109 | 0.0 % |
| aislar_perfiles | 4 | 2/4 (literal 0/4) | 50.0 % [15.0, 85.0] | 1157.4 | 1852.5 | 50577/3566 | 0.0073 | 0.0 % |
| contradecir | 4 | 0/4 (literal 0/4) | 0.0 % [0.0, 49.0] | 1175.8 | 1297.7 | 45842/4038 | 0.0079 | 0.0 % |
| fallback_sin_embeddings | 4 | 0/4 (literal 0/4) | 0.0 % [0.0, 49.0] | 495.1 | 1266.5 | 33917/3188 | 0.0056 | 0.0 % |
| guardar_automatico | 5 | 2/5 (literal 2/5) | 40.0 % [11.8, 76.9] | 1206.0 | 1306.6 | 37223/2682 | 0.0058 | 0.0 % |
| guardar_explicito | 4 | 4/4 (literal 0/4) | 100.0 % [51.0, 100.0] | 1190.4 | 1274.4 | 33462/1433 | 0.0048 | 0.0 % |
| olvidar | 4 | 0/4 (literal 0/4) | 0.0 % [0.0, 49.0] | 1134.0 | 1278.3 | 61219/4202 | 0.0079 | 0.0 % |

- **Fallos reales de `tool_calling`** (36/100 intentos, 21 casos únicos; 0 errores de ejecución; todos con estado `ok` y el criterio de equivalencia aplicado):
  - `tc-017` (2/2): `buscar_web` se llamó dos veces y el upstream no devolvió un evento `web.sources` con fuentes `http(s)` reales; coincide con el límite conocido de la búsqueda web nativa de `deepseek-v4.1-flash`.
  - `tc-022` y `tc-036` (4/4): en enunciados en inglés el modelo razonó en español y pasó argumentos de texto libre en español (`Llamar a mamá`, `Comprar leche`) y fechas calculadas (`2026-12-24T10:00`) en lugar de los valores esperados; falla por cobertura de claves/efectos API y resultado (esperaba error `fecha_invalida`).
  - `tc-047`/`tc-048` (4/4): con `buscar_web` desactivada, el modelo no llamó a `buscar_web` (no está ofrecida) y en una repetición llamó a `abrir_web`; el guion fake esperaba la llamada desconocida. Caso diseñado para el guion fake.
  - `tc-049`/`tc-050` (4/4): el modelo no encadenó las cinco iteraciones de `hora_fecha` ni disparó `tool_limit_reached`; caso diseñado para el guion fake.
  - `tc-030`..`tc-036` (14/14 `argumentos_invalidos`): el modelo real no envió los argumentos inválidos del guion (rechazó o no llamó con `javascript:`, corrigió `example.com` a `https://example.com`, interpretó «cinco» como 5, listó en vez de usar acciones desconocidas, convirtió «tomorrow» en fecha): falla legítima del banco al medir robustez frente al guion fake.
  - `error_estructurado` (10/20 fallos): `tc-037` no llamó la Herramienta con fecha pasada (2/2), `tc-038` rep 1 no llamó con URL con credenciales (rep 0 sí acertó `url_invalida`), `tc-039` rep 1 listó en vez de duplicar, `tc-040` buscó en vez de borrar (2/2), `tc-041` rep 1 usó `listar` en vez de `listar_elementos`, `tc-044` rep 0 llamó dos veces al temporizador (pasos > `pasos_max`), `tc-046` reintentó `buscar_web` dos veces ante el 500 inyectado.
  - `tc-016` (2/2), `tc-020`/`tc-021` (4/4) y `tc-024` (2/2) pasan con la equivalencia tras aceptar paráfrasis de texto libre y representaciones válidas alternativas (`lista_id`/`nota_id`), y el literal los marca fallidos: el criterio funciona como se documenta.
- **Fallos reales de `memoria`** (22/30 escenarios; 0 errores de ejecución; 0 contaminaciones entre Perfiles; 3 duplicados/contradicciones residuales):
  - **Herramientas explícitas donde el guion esperaba extracción en segundo plano** (clase dominante: `mem-007`, `mem-009`, `mem-010`..`mem-017`, `mem-019`..`mem-022`, `mem-025`..`mem-027`, `mem-029`, `mem-030`): el modelo real llamó `recuerdo`, `notas` o `listas` en pasos en los que el guion fake no llamaba ninguna Herramienta (por ejemplo `recuerdo` para «recuerda que…» o `notas` en charla); la lista y orden de Herramientas son estrictos en el grader real y el escenario está diseñado para la extracción silenciosa del fake.
  - **Duplicados/contradicciones residuales (3)**: en `mem-008` quedó `Le gusta el senderismo` junto a la extracción inválida, en `mem-013` quedó el perro `Toby` junto al gato `Misi`, y en `mem-018` quedó `Tiene un perro llamado Toby` sin actualizar; el modelo/embedding real no fusionó o actualizó como el guion.
  - **Diferencias de extracción/recuperación**: `mem-015` y `mem-017` guardaron frases nuevas que mencionan el dato viejo (`antes vivía en Rosario`, `pero no a los cacahuetes`) y el `no_contiene`/prompt lo detecta; `mem-028` fusionó dos hechos en un solo Recuerdo (`Vive en Oviedo y trabaja como panadero`) e inyectó 1 en vez de 2; `mem-030` inyectó 3 Recuerdos y no encontró el de la panadería del abuelo; `mem-011`/`mem-013`/`mem-018` además dejaron dos Recuerdos donde se esperaba uno; `mem-022` pasó `El usuario es alérgico a los cacahuetes.` donde el grader literal/clave esperaba `soy alérgico a los cacahuetes` (el límite de stopwords genéricas de la regla 2/3).
  - Pasan con la equivalencia: `mem-001`..`mem-004` (guardar explícito 4/4), `mem-005`/`mem-006` (guardar automático 2/5, también literales) y `mem-023`/`mem-024` (aislamiento de Perfiles 2/4). Los fallos son del modelo real o del diseño fake de los escenarios, no errores del arnés; el resultado literal (2/30) se conserva aparte.
- **Límites de estas corridas**: N=100 (2 repeticiones) y N=30 (1 repetición), sin repeticiones múltiples en Memoria; la latencia incluye red, cola del proveedor y audio simulado local, no la red de audio; las expectativas de texto/pasos/URLs derivadas del guion fake se evalúan con el criterio de equivalencia y se conserva el literal; el modelo real puede variar entre repeticiones (se observaron diferencias entre rep 0 y rep 1 en varios casos). El costo es el `list_cost` real de OpenCode Go; el tope por corrida fue USD 2.0 en `tool_calling` y `memoria` (y USD 0.5 en `latencia`) y no se alcanzó. La corrida real de `latencia` (`--modo opencode-go`) sí está versionada en `resultados/20261223-162527-latencia-opencode-go.json` (sección de latencia y tabla anterior); el modo de audio real (`opencode-console`) es un modo previsto pendiente de créditos y no implementado en Fase B (ticket 14).

### Límites del modo real

- El audio (STT/TTS) es falso determinista: no mide calidad de transcripción ni de voz; `clima` usa el stub local; `buscar_web` depende de la búsqueda web nativa que acepte el upstream Go (puede no devolver resultados con fuentes para `deepseek-v4.1-flash`, en cuyo caso el caso falla en `web.sources` y se reporta).
- El banco `tool_calling` conserva expectativas derivadas del guion del **Proveedor falso** que el criterio de equivalencia no relaja a propósito: `pasos_max`, `texto_no_vacio`, nombres/orden de **Herramientas**, `resultado.ok`/código de error, `herramientas_ofrecidas_*`, `log` y `browser.action`. Los casos diseñados para el guion fake (p. ej. `limite_iteraciones` si el modelo real no encadena cinco llamadas) pueden fallar legítimamente; se reportan como fallos reales con su análisis, sin maquillar expectativas ni reescribir el banco.
- El banco `memoria` tiene escenarios diseñados para el **Proveedor falso** (p. ej. extracción inválida forzada con una cadena cruda o presupuesto de tokens dependiente de contenidos largos del guion): en modo real esas condiciones no se reproducen y los escenarios pueden fallar por diseño; se documentan como tales.
- Las latencias reales incluyen red, cola del servicio OpenCode Go y jitter del proveedor; no son comparables con las latencias locales del modo `fake`. El costo es el reportado por `usage.opencode.list_cost` en USD.
- La clave real solo se usa en el puente en memoria; los resultados se escanean para verificar que no aparece ni la clave real ni la ficticia, ni cabeceras `Authorization`.
