# Evals de voz de Vox

Arnés de evaluación que recorre el backend real de **Vox** (FastAPI, WebSocket `/ws/conversation`, API REST y PostgreSQL con pgvector) con el **Proveedor falso** en proceso y sin red externa. Los bancos son JSON versionados con manifiesto SHA-256; el validador es offline; el grader es determinista; los resultados crudos se guardan como JSON y las tablas Markdown se generan desde ellos.

El banco `tool_calling` v1 tiene **50 casos** (16 `una_herramienta`, 8 `multi_herramienta`, 5 `sin_herramienta`, 7 `argumentos_invalidos`, 10 `error_estructurado`, 2 `buscar_web_desactivada` y 2 `limite_iteraciones`), 38 en español y 12 en inglés (24 %). Cubre las nueve **Herramientas** del registro (`hora_fecha`, `clima`, `abrir_web`, `recuerdo`, `notas`, `listas`, `temporizador`, `recordatorio` y `buscar_web`) y sus acciones principales, con `clima` contra el stub local `FakeOpenMeteo` para no usar red externa.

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

## Comandos

```bash
# Validación offline: esquema, expectativas, consistencia con el guion y manifiesto/hash
# (sin --banco valida todos los bancos de evals/bancos: tool_calling y memoria)
python -m evals validar [--banco tool_calling | --banco memoria | --banco ruta/al/banco.json]

# Recalcular y escribir el manifiesto embebido (SHA-256, n_casos, categorias)
python -m evals manifest [--banco tool_calling | --banco memoria | --banco ruta/al/banco.json]

# Correr un banco contra el backend real (por defecto modo fake, semilla 0, 1 repetición)
python -m evals run --banco tool_calling --modo fake \
  [--salida evals/resultados/ | --salida ruta/resultado.json] \
  [--no-guardar] [--semilla 0] [--repeticiones 1] [--max-casos N]

# Corrida determinista del banco de Memoria (30 escenarios)
python -m evals run --banco memoria --modo fake

# Generar tablas Markdown desde resultados crudos (por defecto todos los de evals/resultados/)
python -m evals tablas [ruta/resultado.json ...]
```

- `run` valida el banco antes de ejecutar; si el banco no valida, no corre y devuelve código ≠ 0.
- `run` devuelve `0` solo si todos los casos ejecutados pasan (`aciertos == n`) y no hubo errores de ejecución; si algún caso falla o queda en `error`, devuelve `1` y muestra los fallos con su enunciado.
- `--modo fake` es el único modo disponible por ahora (`opencode-go` y `opencode-console` se agregan en tickets posteriores). `--modo` inválido lo rechaza `argparse`.
- `--salida` acepta una ruta de archivo o un directorio existente (en ese caso usa el nombre estable dentro). Sin `--salida`, escribe en `evals/resultados/<YYYYMMDD-HHMMSS>-<banco>-<modo>.json` (UTC; si el nombre ya existe agrega `-2`, `-3`…). `--no-guardar` ejecuta sin escribir archivo (CI y dry-run).
- `--max-casos N` limita a los primeros N casos del banco (dry-run); se registra en `configuracion.max_casos`.
- `--repeticiones N` repite cada caso N veces (cada repetición estrena Perfil y Conversación y se registra con `repeticion` 0..N-1); por defecto 1.
- `--semilla` se registra en `configuracion.semilla`; el modo fake es determinista.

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

*(valores reales de la corrida `20261222-002011-tool_calling-fake.json`; el ejemplo muestra el resumen, una categoría y el primer caso)*

Significado de los campos por caso:

- `estado`: `"ok"` si el Turno se ejecutó y terminó con `assistant.done`; `"error"` si hubo un fallo del **Proveedor** (`turn.failed`) o del arnés. En `error`, `error` es `{"tipo": "proveedor", "codigo": "<code>"}` o `{"tipo": "arnes", "codigo": "..."}` y `errores` queda vacío.
- `errores`: lista de incumplimientos de expectativa del grader (estado, herramientas, argumentos, resultado, pasos, texto, efectos).
- `passed`: `true` solo si `estado == "ok"` y `errores` está vacío.
- `tasa_error` y `errores` (en `resumen`/`por_categoria`): proporción y conteo de casos con `estado == "error"`, separados de los fallos de expectativa. `aciertos` cuenta solo `passed: true`.
- `costo_usd`: `null` significa "no disponible" (sin tabla de precios verificada); las tablas muestran "no disponible".
- `latencia_ms` del caso: `turn_metrics.total_ms` si existe (recepción del audio → fin del Turno), o tiempo de pared del arnés si no hubo métricas.
- `pasos`: `turn_metrics.pasos_herramientas` (vueltas del bucle de Herramientas / llamadas al modelo con herramientas).
- El JSON no contiene la clave ficticia de sesión, tokens de autorización, audio ni texto de conversación.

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
- **Latencias**: percentil nearest-rank: `rango = ceil(p/100 · n)`, elemento `rango - 1` de los datos ordenados, redondeado a 2 decimales. `p50` y `p95` se calculan sobre `latencia_ms` de los casos (tool calling) o sobre `contexto_ms` de los pasos (memoria).
- **Tablas Markdown**: `evals.tablas.tabla_resumen(resultado)`, `tabla_categorias(resultado)`, `tablas_markdown(resultado)` y `tabla_consolidada(resultados)` para `tool_calling`. Para resultados con `banco.id == "memoria"`, `tablas_markdown` y `python -m evals tablas` usan `tabla_resumen_memoria(resultado)` (con IC, inyección p50/p95, contaminación, duplicados y tasa de error) y `tabla_categorias_memoria(resultado)` (por categoría con inyección p50/p95 y tasa de error). La etiqueta de modo `fake` se muestra como `fake (determinista)`; el costo ausente como `no disponible`.

## Estructura

- `evals/bancos/`: bancos JSON versionados con manifiesto embebido: `tool_calling.json` v1 (50 casos) y `memoria.json` v1 (30 escenarios).
- `evals/resultados/`: resultados crudos JSON versionados (tracer histórico de 3 casos, corrida de 50 de `tool_calling` y corrida de 30 de `memoria`).
- `evals/esquema.py`: carga, validación offline y manifiesto SHA-256.
- `evals/memoria.py`: validación específica del banco `memoria`, grader determinista de **Memoria** y arnés de escenarios (Perfiles UUID, extracción en segundo plano con espera acotada, captura de prompt y `turn_metrics`).
- `evals/estadistica.py`: Wilson y percentiles nearest-rank.
- `evals/grader.py`: grader determinista de tool calling (argumentos, resultados, pasos, texto, eventos, API, herramientas ofrecidas y logs).
- `evals/arnes.py`: arnés contra backend real + Proveedor falso + stub local de Open-Meteo + captura de `turn_metrics`, herramientas ofrecidas y logs del Turno; deriva el banco `memoria` a `evals/memoria.py`.
- `evals/resultados.py`: agregación y guardado de resultados crudos.
- `evals/tablas.py`: generador de tablas Markdown (tool calling y memoria).
- `evals/cli.py` y `evals/__main__.py`: CLI `python -m evals`.
- Pruebas: `tests/test_evals_estadistica.py`, `tests/test_evals_esquema.py`, `tests/test_evals_grader.py`, `tests/test_evals_banco_tool_calling.py`, `tests/test_evals_arnes.py`, `tests/test_evals_tablas.py`, `tests/test_evals_memoria_esquema.py`, `tests/test_evals_memoria_grader.py`, `tests/test_evals_memoria_arnes.py` y `tests/test_evals_memoria_tablas.py`.

## Reutilización por P4 (Eval-lab ES)

Los bancos `tool_calling` (50 casos, manifiesto SHA-256 `7a786c2ad87983d3e2a03c88bfb3d46d09f8b57dbd8852c48419c5b5d617a0f5`) y `memoria` (30 escenarios, manifiesto SHA-256 `c6b4da10ca931d96f113c4ae3ac369d7f03e51a3f8893b90c2fd014caa31a8ce`) son originales de **Vox** y se publican bajo la licencia [MIT](../../LICENSE). **P2 confirma que P4 (Eval-lab ES) puede reutilizar hasta 20 escenarios de los bancos de tool calling y memoria de Vox con atribución al repositorio (`JuanAresse/asistente-ia-voz`), cita del banco/versión y de su hash SHA-256**, conservando la licencia MIT y sin PII ni secretos.

## CI

El job `backend` de `.github/workflows/ci.yml` ejecuta, sin red externa y tras migrar la base:

```bash
python -m evals validar
python -m evals run --banco tool_calling --modo fake --no-guardar
python -m evals run --banco memoria --modo fake --no-guardar
```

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
- **Presupuesto**: antes de cada llamada real se estima el peor costo con la tabla (`tokens de entrada ≈ bytes/2 + 32` y tope de salida `4096`, o el `max_tokens` recibido) y se suma al costo ya reportado/acumulado. Si excedería `--presupuesto-max-usd`, el puente responde `402 presupuesto_excedido` localmente sin llamar al upstream y el arnés aborta la corrida con error claro sin guardar resultado; también se corta si el costo acumulado reportado alcanza el tope. Limitación: `text-embedding-3-small` no tiene precio en la tabla, así que su costo no se puede estimar antes de la llamada; se controla con el acumulado de `list_cost` reportado (micro-USD por llamada).

### Grader de Memoria en modo real

El grader literal del banco `memoria` compara contenidos exactos del guion; el modelo real parafrasea y añade puntuación. Para no debilitar el grader en silencio, en modo real se evalúa con un criterio de equivalencia uniforme (`criterio_grader: "equivalencia-claves-normalizadas-v1"`) y se conserva el resultado literal:

- Claves normalizadas: texto en minúsculas, sin acentos ni signos, raíz de 5 letras por palabra, descartando stopwords y verbos/roles genéricos (`usuario`, `vox`, `vive`, `tiene`, `llama`, `gusta`, `encanta`, `prefiere`, `habla`, `trabaja`, `ahora`, `alergia`/`alérgico`, etc.). Un contenido esperado (`exactos`, `contiene`, pistas `contenido`/`contenido_anterior` de `recuerdo`, o líneas del prompt) coincide con un Recuerdo observado si cubre al menos 2/3 (redondeado hacia arriba) de sus claves; `no_contiene` prohíbe si se cubre ese mismo umbral. El emparejamiento de `exactos` es uno a uno.
- Siguen **estrictos**: cantidad de Recuerdos por Perfil, estados y `assistant.done`, nombres/orden/resultados de Herramientas, `accion` y demás argumentos no textuales, expectativas de `metricas` (`modo_recuperacion`, `recuerdos_inyectados`), contaminación entre Perfiles = 0 y duplicados/contradicciones residuales = 0.
- El JSON crudo guarda por caso `errores` (equivalencia), `passed`, `grader_literal: {passed, errores}`, `criterio_grader`; en `resumen`/`por_categoria` añade `aciertos_literal`, `exactitud_literal` e `ic95_wilson_literal`, y en `grader_real` resume ambos. Las tablas usan la exactitud por equivalencia y el README publica ambos resultados.

### Resultados reales

PENDIENTE_RESULTADOS_REALES

### Límites del modo real

- El audio (STT/TTS) es falso determinista: no mide calidad de transcripción ni de voz; `clima` usa el stub local; `buscar_web` depende de la búsqueda web nativa que acepte el upstream Go (puede no devolver resultados con fuentes para `deepseek-v4.1-flash`).
- El banco `tool_calling` tiene expectativas de texto y argumentos tomadas del guion del **Proveedor falso**; el grader en modo real es el mismo y **no se retocan expectativas**: fallos de fraseo literal se reportan como fallos reales del caso (junto con selección de Herramienta, argumentos, efectos y pasos).
- El banco `memoria` tiene escenarios diseñados para el **Proveedor falso** (p. ej. extracción inválida forzada con una cadena cruda o presupuesto de tokens dependiente de contenidos largos del guion): en modo real esas condiciones no se reproducen y los escenarios pueden fallar por diseño; se documentan como tales.
- Las latencias reales incluyen red, cola del servicio OpenCode Go y jitter del proveedor; no son comparables con las latencias locales del modo `fake`. El costo es el reportado por `usage.opencode.list_cost` en USD.
- La clave real solo se usa en el puente en memoria; los resultados se escanean para verificar que no aparece ni la clave real ni la ficticia, ni cabeceras `Authorization`.
