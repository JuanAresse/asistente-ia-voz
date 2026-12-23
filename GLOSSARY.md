# Vox — Asistente IA por Voz

Contexto único del proyecto: una app web donde un **Usuario** mantiene conversaciones por voz con **Vox**, un asistente de IA que usa **Herramientas** y recuerda información entre sesiones.

## Language

### Conversación

**Vox**:
El asistente de IA con el que el **Usuario** conversa por voz.
_Avoid_: bot, asistente virtual, chatbot

**Usuario**:
La persona que mantiene una **Conversación** con **Vox**.
_Avoid_: cliente, cuenta, player

**Perfil**:
El espacio anónimo y persistente de un **Usuario** en un navegador, al que pertenecen sus **Conversaciones**, **Recuerdos** y datos de **Herramientas**.
_Avoid_: cuenta, usuario registrado, sesión

**Conversación**:
Un hilo de **Turnos** entre el **Usuario** y **Vox**, guardado en el **Perfil**.
_Avoid_: chat, sesión de chat

**Turno**:
Una intervención completa de la **Conversación**: lo que dice el **Usuario** y la respuesta de **Vox**.
_Avoid_: mensaje, intercambio

**Transcripción**:
El texto de lo dicho por el **Usuario** o de la respuesta de **Vox** que se muestra en pantalla.
_Avoid_: subtítulo, caption

### Voz

**Manos libres**:
Forma de conversación en la que la voz del **Usuario** se detecta automáticamente, sin pulsar ningún botón.
_Avoid_: modo automático, modo continuo

**Pulsar para hablar**:
Forma de conversación en la que el **Usuario** mantiene pulsado un botón mientras habla.
_Avoid_: push-to-talk, PTT

**Interrupción**:
Cuando el **Usuario** empieza a hablar mientras **Vox** está respondiendo y la reproducción se detiene para escucharlo.
_Avoid_: barge-in, corte

**Silencio de cierre**:
El intervalo de pausa tras el cual se considera que el **Usuario** ha terminado su **Turno** en **Manos libres**.
_Avoid_: timeout, fin de habla

### Memoria

**Memoria**:
El conjunto de **Recuerdos**, **Conversaciones** y datos de **Herramientas** que pertenecen a un **Perfil** y sobreviven entre sesiones.
_Avoid_: base de datos, historial

**Recuerdo**:
Un hecho o preferencia sobre el **Usuario** que **Vox** conserva para personalizar **Turnos** futuros (por ejemplo, su nombre o sus gustos).
_Avoid_: hecho, dato, preferencia

**Panel de memoria**:
La pantalla donde el **Usuario** consulta, edita y borra su **Memoria**.
_Avoid_: ajustes, dashboard

### Herramientas

**Herramienta**:
Una capacidad que **Vox** puede invocar durante un **Turno** para obtener información o actuar en nombre del **Usuario**.
_Avoid_: skill, plugin, comando

**Recordatorio**:
Un aviso que **Vox** debe dar al **Usuario** en un momento futuro.
_Avoid_: alarma, evento

**Temporizador**:
Una cuenta atrás que avisa al **Usuario** cuando termina.
_Avoid_: timer, cronómetro

**Nota**:
Un texto libre que el **Usuario** pide a **Vox** guardar en su **Perfil**.
_Avoid_: memo, apunte

**Lista**:
Una colección con nombre de elementos que el **Usuario** gestiona a través de **Vox** (por ejemplo, la lista de la compra).
_Avoid_: checklist, conjunto

**Acción de navegador**:
Una **Herramienta** cuya ejecución ocurre en el navegador del **Usuario** y no en el servidor (por ejemplo, abrir un sitio web).
_Avoid_: comando de cliente, acción local

### Acceso y proveedor

**Proveedor**:
El servicio externo que aporta a **Vox** la escucha, el razonamiento y la voz.
_Avoid_: modelo, motor, API

**Clave**:
La credencial que conecta **Vox** con su **Proveedor**. En la demo pública la configura el propietario en el servidor (modo servidor, con créditos de OpenCode Console) y el **Usuario** no aporta ninguna; en modo BYOK la aporta el **Usuario** desde la app o desde `.env`.
_Avoid_: API key, token, secreto

### Evaluación

**Evaluación de voz**:
Medición reproducible de **Vox** sobre bancos de **Escenarios** versionados, con condiciones publicadas y resultados crudos que cualquiera puede auditar o reproducir.
_Avoid_: benchmark, test manual

**Escenario**:
Un caso de un banco de evaluación con su entrada, sus expectativas verificables y, en **Corrida determinista**, el guion del **Proveedor falso**.
_Avoid_: ejemplo, prueba

**Proveedor falso**:
Implementación local del **Proveedor** que responde de forma guionizada y determinista para pruebas y evaluaciones, sin red externa ni **Clave** real.
_Avoid_: mock, stub

**Corrida determinista**:
Ejecución de una **Evaluación de voz** con el **Proveedor falso** y semilla fija, sin red externa, contra el backend y la base de datos reales; verifica el arnés y el contrato, no la calidad de un modelo.
_Avoid_: test unitario, simulación

**Corrida real**:
Ejecución de una **Evaluación de voz** contra un **Proveedor** externo con **Clave** y presupuesto máximo, etiquetada con modo, modelos, fecha, commit y N; sus cifras miden el modelo y la red en esas condiciones.
_Avoid_: prueba en producción, benchmark

**Traza GenAI**:
El registro jerárquico de spans de una ejecución de **Vox** (un **Turno** y su extracción de **Memoria**) con atributos del estándar GenAI y propios de Vox, sin contenido sensible por defecto y exportado solo si la observabilidad está activada.
_Avoid_: log, métrica, telemetría
