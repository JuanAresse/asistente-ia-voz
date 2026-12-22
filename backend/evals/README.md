# Evals de voz de Vox

Arnés de evaluación que recorre el backend real de **Vox** (FastAPI, WebSocket `/ws/conversation`, API REST y PostgreSQL con pgvector) con el **Proveedor falso** en proceso y sin red externa. Los bancos son JSON versionados con manifiesto SHA-256; el validador es offline; el grader es determinista; los resultados crudos se guardan como JSON y las tablas Markdown se generan desde ellos.

Metodología y límites en el [ADR 0008](../../docs/adr/0008-evaluacion-de-voz-con-proveedor-falso-y-corridas-reales.md). En modo `fake` el **Proveedor falso** emite las llamadas guionizadas: la corrida verifica el arnés, el contrato y el grader, **no** la calidad de un modelo. Los bancos y resultados se publican bajo la licencia MIT del repositorio.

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
  "descripcion": "…",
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
    "sha256": "<64 hex>",
    "n_casos": 3,
    "categorias": ["multi_herramienta", "sin_herramienta", "una_herramienta"]
  }
}
```

- **Manifiesto**: se calcula sobre el JSON canónico del banco sin el campo `manifiesto` (`json.dumps(..., sort_keys=True, ensure_ascii=False, separators=(",", ":"))` en UTF-8) con SHA-256. Incluye `n_casos` y las `categorias` ordenadas. Cualquier cambio en el banco invalida el hash hasta correr `python -m evals manifest`.
- **Caso**: `id` estable único (letras, números, `.`, `_`, `-`), `categoria` no vacía, `enunciado` no vacío, `idioma` opcional (`es`/`en`, por defecto `es`), `zona_horaria` opcional (por defecto `Europe/Madrid`), `notas` opcional, `esperado` no vacío y `guion_fake` no vacío (obligatorio en modo fake).
- **`esperado`** (banco `tool_calling`):
  - `herramientas`: lista ordenada de `{"nombre", "argumentos" (pistas opcionales), "resultado"}`; `resultado` omitido equivale a `{"ok": true}`; para errores estructurados usar `{"ok": false, "error": "<codigo>"}`. Los nombres deben existir en el registro de Herramientas (`hora_fecha`, `clima`, `abrir_web`, `recuerdo`, `notas`, `listas`, `temporizador`, `recordatorio`, `buscar_web`).
  - `sin_herramientas`: booleano, `true` si y solo si `herramientas` está vacía.
  - `estado_turno`: `completado`, `interrumpido` o `fallido`.
  - `pasos_max` (entero ≥ 1) y `pasos_min` opcional (≥ 0).
  - `texto_no_vacio` (booleano) y `texto_contiene` (texto o lista de textos) opcionales.
  - `efectos`: lista opcional de efectos observables:
    - `{"tipo": "evento", "evento": "browser.action", "iguales": {"url": "https://example.com"}}` (cualquier campo del evento WS).
    - `{"tipo": "api", "metodo": "GET", "ruta": "/api/notes", "contiene": "comprar pan"}` (consulta la API REST con `X-Vox-Profile` del Perfil del caso; `contiene` texto o lista; `status` opcional, por defecto 200).
- **`guion_fake`**: opciones del **Proveedor falso** para el caso: `chat_replies` (lista no vacía en `tool_calling`; cada una con `texto`, `tool_calls` `[{id, name, arguments}]`, `retraso`, `piezas`), `transcriptions` (por defecto `[enunciado]`), `responses_replies`, `responses_mode`, `web_search_replies`, `completion_replies`, `extraction_replies`, `extraction_mode`, `embedding_replies`, `embedding_map`, `fail_embeddings`, `usage` (objeto `{entrada_tokens, salida_tokens, total_tokens}` o `null`), `transcription_usage`, `mode` y `mode_por_ruta` (p. ej. `"401"`), `delay_seconds`, `speech_delay_seconds`, `speech_seconds` y `proveedor` (overrides de `usar_busqueda_web_nativa`, `modelos`, `voces`).
- Consistencia: el validador exige que la secuencia de nombres de `esperado.herramientas` coincida con la de `tool_calls` de `guion_fake.chat_replies` y que las pistas de `argumentos` coincidan con los argumentos guionizados.
- `guion_fake.proveedor` admite además `capacidades_declaradas` (`stt`, `tts`, `embeddings`: booleanos) para simular un **Proveedor** personalizado sin alguna capacidad (el arnés lo configura con `preset: "custom"` y `base_url` del **Proveedor falso**).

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
  "fecha": "2026-12-21T12:30:45+00:00",
  "commit": "<git rev-parse HEAD del worktree o 'desconocido'>",
  "modo": "fake",
  "proveedor": "fake",
  "modelos": {"chat": "fake-model", "stt": "fake-stt", "tts": "fake-tts", "embeddings": "fake-embeddings"},
  "banco": {"id": "tool_calling", "version": 1, "sha256": "<64 hex>", "n": 3},
  "configuracion": {"semilla": 0, "repeticiones": 1, "max_casos": null, "presupuesto_max_usd": null},
  "resumen": {
    "n": 3,
    "aciertos": 3,
    "exactitud": 1.0,
    "ic95_wilson": [0.4385, 1.0],
    "latencia_ms": {"p50": 120.5, "p95": 180.25},
    "pasos_medios": 2.0,
    "tokens": {"entrada": 69, "salida": 42, "total": 111, "disponible": true},
    "costo_usd": null,
    "tasa_error": 0.0,
    "errores": 0
  },
  "por_categoria": {
    "una_herramienta": {"n": 1, "aciertos": 1, "exactitud": 1.0, "ic95_wilson": [0.2065, 1.0], "latencia_ms": {"p50": 120.5, "p95": 120.5}, "pasos_medios": 2.0, "tokens": {"entrada": 23, "salida": 14, "total": 37, "disponible": true}, "costo_usd": null, "tasa_error": 0.0, "errores": 0}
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
      "latencia_ms": 120.5,
      "turn_metrics": {
        "estado": "completado",
        "error_code": null,
        "stt_ms": 10.0, "contexto_ms": 15.0, "primer_delta_ms": 20.0, "tts_ms": 12.0,
        "primer_audio_ms": 95.0, "total_ms": 120.5,
        "pasos_herramientas": 2,
        "recuerdos_inyectados": 0,
        "modo_recuperacion": "fallback",
        "herramientas": [{"nombre": "hora_fecha", "call_id": "call_hora_1", "ok": true, "error": null, "duracion_ms": 0.2}],
        "uso": {"disponible": true, "llamadas": 5, "llamadas_con_uso": 3, "entrada_tokens": 23, "salida_tokens": 14, "total_tokens": 37, "por_operacion": {}}
      }
    }
  ]
}
```

Significado de los campos por caso:

- `estado`: `"ok"` si el Turno se ejecutó y terminó con `assistant.done`; `"error"` si hubo un fallo del **Proveedor** (`turn.failed`) o del arnés. En `error`, `error` es `{"tipo": "proveedor", "codigo": "<code>"}` o `{"tipo": "arnes", "codigo": "..."}` y `errores` queda vacío.
- `errores`: lista de incumplimientos de expectativa del grader (estado, herramientas, argumentos, resultado, pasos, texto, efectos).
- `passed`: `true` solo si `estado == "ok"` y `errores` está vacío.
- `tasa_error` y `errores` (en `resumen`/`por_categoria`): proporción y conteo de casos con `estado == "error"`, separados de los fallos de expectativa. `aciertos` cuenta solo `passed: true`.
- `costo_usd`: `null` significa "no disponible" (sin tabla de precios verificada); las tablas muestran "no disponible".
- `latencia_ms` del caso: `turn_metrics.total_ms` si existe (recepción del audio → fin del Turno), o tiempo de pared del arnés si no hubo métricas.
- `pasos`: `turn_metrics.pasos_herramientas` (vueltas del bucle de Herramientas / llamadas al modelo con herramientas).
- El JSON no contiene la clave ficticia de sesión, tokens de autorización, audio ni texto de conversación.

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

- `evals/bancos/`: bancos JSON (`tool_calling.json` tracer bullet de 3 casos; se amplía en tickets posteriores; `memoria.json` v1 con 30 escenarios).
- `evals/resultados/`: resultados crudos JSON versionados.
- `evals/esquema.py`: carga, validación offline y manifiesto SHA-256.
- `evals/memoria.py`: validación específica del banco `memoria`, grader determinista de **Memoria** y arnés de escenarios (Perfiles UUID, extracción en segundo plano con espera acotada, captura de prompt y `turn_metrics`).
- `evals/estadistica.py`: Wilson y percentiles nearest-rank.
- `evals/grader.py`: grader determinista de tool calling.
- `evals/arnes.py`: arnés contra backend real + Proveedor falso + captura de `turn_metrics`; deriva el banco `memoria` a `evals/memoria.py`.
- `evals/resultados.py`: agregación y guardado de resultados crudos.
- `evals/tablas.py`: generador de tablas Markdown (tool calling y memoria).
- `evals/cli.py` y `evals/__main__.py`: CLI `python -m evals`.
- Pruebas: `tests/test_evals_estadistica.py`, `tests/test_evals_esquema.py`, `tests/test_evals_arnes.py`, `tests/test_evals_tablas.py`, `tests/test_evals_memoria_esquema.py`, `tests/test_evals_memoria_grader.py`, `tests/test_evals_memoria_arnes.py`, `tests/test_evals_memoria_tablas.py`.

## Reutilización por P4 (Eval-lab ES)

Los bancos `tool_calling` y `memoria` son originales de **Vox** y se publican bajo la licencia MIT del repositorio. Cada banco lleva su manifiesto embebido con SHA-256; la reutilización debe citar el repositorio (Vox, `JuanAresse/asistente-ia-voz`), el nombre/versión del banco y el hash SHA-256 del manifiesto (para `memoria` v1: `c6b4da10ca931d96f113c4ae3ac369d7f03e51a3f8893b90c2fd014caa31a8ce`). **P2 confirma que P4 (Eval-lab ES) puede reutilizar hasta 20 escenarios de los bancos de tool calling y memoria de Vox con atribución y hash**, sin cambiar la licencia MIT de los escenarios originales.

## CI

El job `backend` de `.github/workflows/ci.yml` ejecuta, sin red externa y tras migrar la base:

```bash
python -m evals validar
python -m evals run --banco tool_calling --modo fake --no-guardar
python -m evals run --banco memoria --modo fake --no-guardar
```
