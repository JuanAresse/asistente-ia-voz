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

## Estadística y tablas

- **Proporciones**: intervalo de confianza de Wilson al 95 % con `z = 1.959963984540054`, redondeado a 4 decimales en JSON. Con `n = 0` se publica `[0.0, 1.0]`.
- **Latencias**: percentil nearest-rank: `rango = ceil(p/100 · n)`, elemento `rango - 1` de los datos ordenados, redondeado a 2 decimales. `p50` y `p95` se calculan sobre `latencia_ms` de los casos.
- **Tablas Markdown**: `evals.tablas.tabla_resumen(resultado)`, `tabla_categorias(resultado)`, `tablas_markdown(resultado)` y `tabla_consolidada(resultados)`. La etiqueta de modo `fake` se muestra como `fake (determinista)`; el costo ausente como `no disponible`.

## Estructura

- `evals/bancos/`: bancos JSON (`tool_calling.json` tracer bullet de 3 casos; se amplía en tickets posteriores).
- `evals/resultados/`: resultados crudos JSON versionados.
- `evals/esquema.py`: carga, validación offline y manifiesto SHA-256.
- `evals/estadistica.py`: Wilson y percentiles nearest-rank.
- `evals/grader.py`: grader determinista de tool calling.
- `evals/arnes.py`: arnés contra backend real + Proveedor falso + captura de `turn_metrics`.
- `evals/resultados.py`: agregación y guardado de resultados crudos.
- `evals/tablas.py`: generador de tablas Markdown.
- `evals/cli.py` y `evals/__main__.py`: CLI `python -m evals`.
- Pruebas: `tests/test_evals_estadistica.py`, `tests/test_evals_esquema.py`, `tests/test_evals_arnes.py`, `tests/test_evals_tablas.py`.

## CI

El job `backend` de `.github/workflows/ci.yml` ejecuta, sin red externa y tras migrar la base:

```bash
python -m evals validar
python -m evals run --banco tool_calling --modo fake --no-guardar
```
