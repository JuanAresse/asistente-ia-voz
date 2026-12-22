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
python -m evals validar [--banco tool_calling | --banco ruta/al/banco.json]

# Recalcular y escribir el manifiesto embebido (SHA-256, n_casos, categorias)
python -m evals manifest [--banco tool_calling | --banco ruta/al/banco.json]

# Correr un banco contra el backend real (por defecto modo fake, semilla 0, 1 repetición)
python -m evals run --banco tool_calling --modo fake \
  [--salida evals/resultados/ | --salida ruta/resultado.json] \
  [--no-guardar] [--semilla 0] [--repeticiones 1] [--max-casos N]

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
- El banco y su manifiesto (`sha256 7a786c2ad87983d3e2a03c88bfb3d46d09f8b57dbd8852c48419c5b5d617a0f5`) son originales de Vox, se publican bajo licencia MIT y están versionados en `evals/bancos/tool_calling.json`.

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

## Corrida determinista versionada

El resultado crudo vigente de `tool_calling` v1 es `evals/resultados/20261222-002011-tool_calling-fake.json` (fecha `2026-12-22T00:20:11+00:00`, commit `86b463125f0a595ccabe19759c4405659a42bb6e`, modo `fake`, banco `tool_calling` v1, SHA-256 `7a786c2ad87983d3e2a03c88bfb3d46d09f8b57dbd8852c48419c5b5d617a0f5`, N=50). Resultado: 50/50, exactitud 100.0 % con IC 95 % de Wilson [92.9 %, 100.0 %], 2.20 pasos medios, 1285/784 tokens (entrada/salida), costo "no disponible", tasa de error 0.0 %. La corrida histórica del tracer bullet de 3 casos permanece en `evals/resultados/20261221-232706-tool_calling-fake.json`.

Tabla generada con `python -m evals tablas evals/resultados/20261222-002011-tool_calling-fake.json`:

```markdown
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
```

Las latencias son las de esa corrida determinista en el entorno de pruebas (incluyen el overhead del `TestClient`, PostgreSQL y el **Proveedor falso**; no representan la red ni un modelo real).

## Estadística y tablas

- **Proporciones**: intervalo de confianza de Wilson al 95 % con `z = 1.959963984540054`, redondeado a 4 decimales en JSON. Con `n = 0` se publica `[0.0, 1.0]`.
- **Latencias**: percentil nearest-rank: `rango = ceil(p/100 · n)`, elemento `rango - 1` de los datos ordenados, redondeado a 2 decimales. `p50` y `p95` se calculan sobre `latencia_ms` de los casos.
- **Tablas Markdown**: `evals.tablas.tabla_resumen(resultado)`, `tabla_categorias(resultado)`, `tablas_markdown(resultado)` y `tabla_consolidada(resultados)`. La etiqueta de modo `fake` se muestra como `fake (determinista)`; el costo ausente como `no disponible`.

## Estructura

- `evals/bancos/`: banco `tool_calling.json` v1 con 50 casos y manifiesto SHA-256.
- `evals/resultados/`: resultados crudos JSON versionados (corrida de 50 casos y tracer histórico de 3).
- `evals/esquema.py`: carga, validación offline y manifiesto SHA-256.
- `evals/estadistica.py`: Wilson y percentiles nearest-rank.
- `evals/grader.py`: grader determinista de tool calling (argumentos, resultados, pasos, texto, eventos, API, herramientas ofrecidas y logs).
- `evals/arnes.py`: arnés contra backend real + Proveedor falso + stub local de Open-Meteo + captura de `turn_metrics`, herramientas ofrecidas y logs del Turno.
- `evals/resultados.py`: agregación y guardado de resultados crudos.
- `evals/tablas.py`: generador de tablas Markdown.
- `evals/cli.py` y `evals/__main__.py`: CLI `python -m evals`.
- Pruebas: `tests/test_evals_estadistica.py`, `tests/test_evals_esquema.py`, `tests/test_evals_grader.py`, `tests/test_evals_banco_tool_calling.py`, `tests/test_evals_arnes.py` y `tests/test_evals_tablas.py`.

## Reutilización por P4 (Eval-lab ES)

El banco `tool_calling` v1 de Vox (`evals/bancos/tool_calling.json`, 50 casos, manifiesto SHA-256 `7a786c2ad87983d3e2a03c88bfb3d46d09f8b57dbd8852c48419c5b5d617a0f5`) es original de este repositorio y se publica bajo la licencia [MIT](../../LICENSE). P4 (Eval-lab ES) puede reutilizar hasta 20 escenarios del banco con atribución al repositorio de Vox y cita del hash del manifiesto; cualquier copia o adaptación debe conservar la atribución y la licencia MIT.

## CI

El job `backend` de `.github/workflows/ci.yml` ejecuta, sin red externa y tras migrar la base:

```bash
python -m evals validar
python -m evals run --banco tool_calling --modo fake --no-guardar
```

`run` valida primero el banco y ejecuta los 50 casos en modo `fake` contra el backend real y PostgreSQL (sin guardar resultado); es una corrida de varios minutos que verifica el arnés y el contrato, no la calidad de un modelo.
