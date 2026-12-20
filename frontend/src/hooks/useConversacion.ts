import { useEffect, useReducer, useRef, useState } from "react";

import {
  CapturaMicrofono,
  ErrorMicrofono,
  ReproductorAudio,
  type CodigoErrorMicrofono,
  type Grabacion,
} from "../lib/audio";
import type { AvisoEntrante, TipoAviso } from "../lib/avisos";
import { urlWebSocket } from "../lib/config";
import { ESTADO_INICIAL, reducir, type EstadoConversacion } from "../lib/conversacion";
import { abrirEnPestanaNueva, leerFuentesWeb } from "../lib/herramientas";
import type { ProveedorConfig, ProveedorDefaults } from "../lib/proveedor";
import { calcularNivel } from "../lib/pcm";
import { retrasoReconexion } from "../lib/reconexion";
import { DetectorVad } from "../lib/vad";
import { ClienteVadWorker } from "../lib/vadWorker";
import type { ModoConversacion } from "../store/preferencias";

export type EstadoConexion = "conectando" | "lista" | "reconectando" | "error";

export type ErrorConversacion = { codigo: string; retryAfter?: number | null };

type Parametros = {
  perfilId: string | null;
  idioma: "es" | "en";
  defaults: ProveedorDefaults;
  config: ProveedorConfig | null;
  activo: boolean;
  modo: ModoConversacion;
  silencioCierreMs: number;
  conversacionIdInicial?: string | null;
  alRecibirAviso?: (aviso: AvisoEntrante) => void;
};

type MensajeServidor = Record<string, unknown> & { type?: string };

function zonaHorariaLocal(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  } catch {
    return "UTC";
  }
}

function base64ABuffer(b64: string): ArrayBuffer {
  const binario = atob(b64);
  const bytes = new Uint8Array(binario.length);
  for (let indice = 0; indice < binario.length; indice += 1) {
    bytes[indice] = binario.charCodeAt(indice);
  }
  return bytes.buffer;
}

function proveedorParaInit(
  defaults: ProveedorDefaults,
  config: ProveedorConfig | null,
): Record<string, unknown> | null {
  if (defaults.clave_origen === "servidor" || config === null) {
    return null;
  }
  return {
    preset: config.preset,
    base_url: config.base_url,
    clave: config.clave,
    modelos: config.modelos,
    voces: config.voces,
    usar_busqueda_web_nativa: config.usar_busqueda_web_nativa,
    capacidades_declaradas: config.capacidades_declaradas,
  };
}

async function enviarAudio(
  socket: WebSocket | null,
  grabacion: Grabacion,
  modo: ModoConversacion,
): Promise<"ok" | "sin_conexion" | "error"> {
  try {
    const audio = await grabacion.blob.arrayBuffer();
    if (socket === null || socket.readyState !== WebSocket.OPEN) {
      return "sin_conexion";
    }
    socket.send(JSON.stringify({ type: "utterance", mime: grabacion.mime, modo }));
    socket.send(audio);
    return "ok";
  } catch {
    return "error";
  }
}

export function useConversacion({
  perfilId,
  idioma,
  defaults,
  config,
  activo,
  modo,
  silencioCierreMs,
  conversacionIdInicial = null,
  alRecibirAviso,
}: Parametros): {
  estado: EstadoConversacion;
  conexion: EstadoConexion;
  error: ErrorConversacion | null;
  nivel: number;
  micSilenciado: boolean;
  conversacionId: string | null;
  revision: number;
  iniciarHabla: () => Promise<void>;
  soltarHabla: () => void;
  cancelarTurno: () => void;
  alternarMicrofono: () => void;
  seleccionarConversacion: (id: string | null) => void;
  limpiarError: () => void;
} {
  const [estado, despachar] = useReducer(reducir, ESTADO_INICIAL);
  const [error, setError] = useState<ErrorConversacion | null>(null);
  const [nivel, setNivel] = useState(0);
  const [micSilenciado, setMicSilenciado] = useState(false);
  const [conversacionId, setConversacionId] = useState<string | null>(conversacionIdInicial);
  const [conexionNonce, setConexionNonce] = useState(0);
  const [revision, setRevision] = useState(0);

  const claveConexion =
    activo && perfilId !== null ? `${perfilId}|${idioma}|${conexionNonce}` : null;
  const [conexionRegistrada, setConexionRegistrada] = useState<{
    clave: string;
    estado: EstadoConexion;
  }>({ clave: "", estado: "conectando" });
  const conexion: EstadoConexion =
    claveConexion !== null && conexionRegistrada.clave === claveConexion
      ? conexionRegistrada.estado
      : "conectando";

  const socketRef = useRef<WebSocket | null>(null);
  const capturaRef = useRef<CapturaMicrofono | null>(null);
  const reproductorRef = useRef<ReproductorAudio | null>(null);
  const animacionRef = useRef<number | null>(null);
  const queriendoHablarRef = useRef(false);
  const conversacionIdRef = useRef<string | null>(conversacionIdInicial);
  const estadoRef = useRef(estado);
  const alRecibirAvisoRef = useRef(alRecibirAviso);
  const avisosVistosRef = useRef<Set<string>>(new Set());

  useEffect(() => {
    estadoRef.current = estado;
  }, [estado]);

  useEffect(() => {
    alRecibirAvisoRef.current = alRecibirAviso;
  }, [alRecibirAviso]);

  useEffect(() => {
    const reproductor = (reproductorRef.current ??= new ReproductorAudio());
    reproductor.configurar((seq) => despachar({ tipo: "audio_reproducido", seq }));
    return () => {
      reproductor.detener();
    };
  }, []);

  useEffect(() => {
    if (claveConexion === null || perfilId === null) {
      return;
    }
    let cerrado = false;
    let socketActual: WebSocket | null = null;
    let temporizadorReintento: number | null = null;
    let intento = 0;

    const marcarConexion = (nuevo: EstadoConexion) => {
      if (!cerrado) {
        setConexionRegistrada({ clave: claveConexion, estado: nuevo });
      }
    };

    const limpiarTemporizador = () => {
      if (temporizadorReintento !== null) {
        window.clearTimeout(temporizadorReintento);
        temporizadorReintento = null;
      }
    };

    const cerrarSocket = (socket: WebSocket) => {
      socket.onopen = null;
      socket.onmessage = null;
      socket.onerror = null;
      socket.onclose = null;
      if (socket.readyState === WebSocket.OPEN || socket.readyState === WebSocket.CONNECTING) {
        try {
          socket.close();
        } catch {
          // El socket ya estaba cerrado.
        }
      }
    };

    let conectar = () => {};

    const programarReconexion = () => {
      if (cerrado || temporizadorReintento !== null) {
        return;
      }
      const fase = estadoRef.current.fase;
      if (fase === "pensando" || fase === "hablando") {
        despachar({ tipo: "turno_fallido" });
        setError({ codigo: "conexion_perdida" });
      }
      const retraso = retrasoReconexion(intento);
      intento += 1;
      marcarConexion("reconectando");
      temporizadorReintento = window.setTimeout(() => {
        temporizadorReintento = null;
        if (!cerrado) {
          conectar();
        }
      }, retraso);
    };

    const manejarMensaje = (mensaje: MensajeServidor) => {
      switch (mensaje.type) {
        case "session.ready":
          intento = 0;
          setError(null);
          marcarConexion("lista");
          setRevision((actual) => actual + 1);
          break;
        case "turn.accepted": {
          const turnoId = typeof mensaje.turno_id === "string" ? mensaje.turno_id : "";
          if (typeof mensaje.conversacion_id === "string") {
            conversacionIdRef.current = mensaje.conversacion_id;
            setConversacionId(mensaje.conversacion_id);
          }
          setError(null);
          despachar({ tipo: "turno_aceptado", turnoId });
          break;
        }
        case "transcript.user":
          despachar({
            tipo: "transcripcion_usuario",
            texto: typeof mensaje.text === "string" ? mensaje.text : "",
          });
          break;
        case "assistant.delta":
          despachar({
            tipo: "delta_asistente",
            delta: typeof mensaje.delta === "string" ? mensaje.delta : "",
          });
          break;
        case "assistant.audio": {
          const seq = typeof mensaje.seq === "number" ? mensaje.seq : 0;
          const audio = typeof mensaje.audio_b64 === "string" ? mensaje.audio_b64 : "";
          despachar({ tipo: "audio_listo", seq });
          const reproductor = reproductorRef.current;
          if (reproductor !== null && audio !== "") {
            reproductor.encolar(seq, base64ABuffer(audio)).catch(() => {
              despachar({ tipo: "audio_reproducido", seq });
            });
          } else {
            despachar({ tipo: "audio_reproducido", seq });
          }
          break;
        }
        case "tool.activity": {
          const nombre = typeof mensaje.tool === "string" ? mensaje.tool : "herramienta";
          const id = typeof mensaje.call_id === "string" ? mensaje.call_id : nombre;
          if (mensaje.phase === "start") {
            despachar({ tipo: "herramienta_inicio", id, nombre });
          } else if (mensaje.phase === "end") {
            despachar({
              tipo: "herramienta_fin",
              id,
              nombre,
              ok: mensaje.ok === true,
            });
          }
          break;
        }
        case "browser.action": {
          const url = typeof mensaje.url === "string" ? mensaje.url : "";
          if (url === "") {
            break;
          }
          const id =
            typeof mensaje.call_id === "string" ? mensaje.call_id : `navegador-${url}`;
          const abierta = abrirEnPestanaNueva(url);
          despachar({ tipo: "accion_navegador", id, url, abierta });
          break;
        }
        case "web.sources": {
          const fuentes = leerFuentesWeb(mensaje.fuentes);
          if (fuentes.length > 0) {
            despachar({ tipo: "fuentes_web", fuentes });
          }
          break;
        }
        case "aviso.due": {
          const avisoId = typeof mensaje.aviso_id === "string" ? mensaje.aviso_id : "";
          if (avisoId === "" || avisosVistosRef.current.has(avisoId)) {
            break;
          }
          avisosVistosRef.current.add(avisoId);
          setRevision((actual) => actual + 1);
          const tipo: TipoAviso =
            mensaje.tipo === "recordatorio" ? "recordatorio" : "temporizador";
          const texto = typeof mensaje.texto === "string" ? mensaje.texto : "";
          let audio: ArrayBuffer | null = null;
          if (typeof mensaje.audio_b64 === "string" && mensaje.audio_b64 !== "") {
            try {
              audio = base64ABuffer(mensaje.audio_b64);
            } catch {
              audio = null;
            }
          }
          alRecibirAvisoRef.current?.({
            id: avisoId,
            tipo,
            texto,
            audio,
            mime: typeof mensaje.mime === "string" ? mensaje.mime : null,
          });
          break;
        }
        case "assistant.done": {
          setRevision((actual) => actual + 1);
          const turnoId = typeof mensaje.turno_id === "string" ? mensaje.turno_id : undefined;
          despachar({ tipo: "turno_terminado", turnoId });
          break;
        }
        case "turn.failed":
          setRevision((actual) => actual + 1);
          despachar({ tipo: "turno_fallido" });
          setError({
            codigo: typeof mensaje.code === "string" ? mensaje.code : "error_desconocido",
            retryAfter: typeof mensaje.retry_after === "number" ? mensaje.retry_after : null,
          });
          break;
        case "error": {
          const datos = mensaje.error as
            | { code?: string; retry_after?: number }
            | undefined;
          const codigo = datos?.code ?? "error_desconocido";
          if (codigo === "conversacion_no_encontrada") {
            conversacionIdRef.current = null;
          } else {
            const retryAfter =
              typeof datos?.retry_after === "number"
                ? datos.retry_after
                : typeof mensaje.retry_after === "number"
                  ? mensaje.retry_after
                  : null;
            setError({ codigo, retryAfter });
          }
          break;
        }
        default:
          break;
      }
    };

    conectar = () => {
      if (cerrado) {
        return;
      }
      if (socketActual !== null) {
        const anterior = socketActual;
        socketActual = null;
        cerrarSocket(anterior);
      }
      let socket: WebSocket;
      try {
        socket = new WebSocket(urlWebSocket("/ws/conversation"));
      } catch {
        programarReconexion();
        return;
      }
      socket.binaryType = "arraybuffer";
      socketActual = socket;
      socketRef.current = socket;

      const enviarJson = (mensaje: Record<string, unknown>) => {
        if (socket.readyState === WebSocket.OPEN) {
          socket.send(JSON.stringify(mensaje));
        }
      };

      socket.onopen = () => {
        if (cerrado || socket !== socketActual) {
          return;
        }
        enviarJson({
          type: "session.init",
          perfil_id: perfilId,
          idioma,
          zona_horaria: zonaHorariaLocal(),
          conversacion_id: conversacionIdRef.current,
          proveedor: proveedorParaInit(defaults, config),
        });
      };
      socket.onmessage = (evento) => {
        if (cerrado || socket !== socketActual || typeof evento.data !== "string") {
          return;
        }
        let mensaje: MensajeServidor;
        try {
          mensaje = JSON.parse(evento.data) as MensajeServidor;
        } catch {
          return;
        }
        manejarMensaje(mensaje);
      };
      socket.onerror = () => {
        if (cerrado || socket !== socketActual) {
          return;
        }
        programarReconexion();
      };
      socket.onclose = () => {
        if (cerrado || socket !== socketActual) {
          return;
        }
        if (socketRef.current === socket) {
          socketRef.current = null;
        }
        socketActual = null;
        programarReconexion();
      };
    };

    conectar();

    return () => {
      cerrado = true;
      limpiarTemporizador();
      const socket = socketActual;
      socketActual = null;
      if (socket !== null) {
        cerrarSocket(socket);
      }
      if (socketRef.current === socket) {
        socketRef.current = null;
      }
    };
  }, [claveConexion, perfilId, idioma, defaults, config]);

  useEffect(() => {
    return () => {
      if (animacionRef.current !== null) {
        cancelAnimationFrame(animacionRef.current);
      }
      if (capturaRef.current !== null) {
        void capturaRef.current.cancelarGrabacion();
        void capturaRef.current.detenerEscuchaContinua();
        capturaRef.current = null;
      }
    };
  }, []);

  const manosLibresActivas =
    activo && modo === "manos_libres" && conexion === "lista" && !micSilenciado && claveConexion !== null;

  useEffect(() => {
    if (!manosLibresActivas) {
      return;
    }
    let cancelado = false;
    let clienteVad: ClienteVadWorker | null = null;
    const captura = (capturaRef.current ??= new CapturaMicrofono());
    const detector = new DetectorVad({ silencioCierreMs });
    const framesPendientes: { muestras: Float32Array; indice: number }[] = [];

    const alErrorVad = () => {
      if (cancelado) {
        return;
      }
      void captura.detenerEscuchaContinua();
      setNivel(0);
      setError({ codigo: "vad_no_disponible" });
      despachar({ tipo: "microfono_error" });
    };

    const probabilidadRecibida = (probabilidad: number, secuencia: number) => {
      if (cancelado) {
        return;
      }
      const evento = detector.evaluar(probabilidad, secuencia);
      if (evento === null) {
        return;
      }
      if (evento.tipo === "inicio_habla") {
        const fase = estadoRef.current.fase;
        if (fase === "pensando" || fase === "hablando") {
          reproductorRef.current?.detener();
          const socket = socketRef.current;
          if (socket !== null && socket.readyState === WebSocket.OPEN) {
            socket.send(JSON.stringify({ type: "cancel" }));
          }
        }
        despachar({ tipo: "pulsar_hablar" });
        return;
      }
      void enviarAudio(socketRef.current, evento.grabacion, "manos_libres").then(
        (resultadoEnvio) => {
          if (cancelado) {
            return;
          }
          if (resultadoEnvio === "ok") {
            despachar({ tipo: "soltar_hablar" });
          } else if (resultadoEnvio === "sin_conexion") {
            despachar({ tipo: "turno_fallido" });
            setError({ codigo: "proveedor_no_disponible" });
          } else {
            despachar({ tipo: "microfono_error" });
            setError({ codigo: "microfono_no_disponible" });
          }
        },
      );
    };

    const arrancar = async () => {
      try {
        await captura.iniciarEscuchaContinua((muestras, indice) => {
          if (cancelado) {
            return;
          }
          detector.agregarFrame(muestras);
          setNivel(calcularNivel(muestras));
          if (clienteVad !== null) {
            clienteVad.procesar(muestras, indice);
          } else {
            framesPendientes.push({ muestras, indice });
          }
        });
      } catch (fallo) {
        if (cancelado) {
          return;
        }
        const codigo: CodigoErrorMicrofono =
          fallo instanceof ErrorMicrofono ? fallo.codigo : "microfono_no_disponible";
        setError({ codigo });
        despachar({ tipo: "microfono_error" });
        setNivel(0);
        return;
      }
      if (cancelado) {
        await captura.detenerEscuchaContinua();
        return;
      }
      const cliente = new ClienteVadWorker(probabilidadRecibida, { alError: alErrorVad });
      clienteVad = cliente;
      try {
        const inicio = cliente.iniciar();
        for (const pendiente of framesPendientes.splice(0)) {
          cliente.procesar(pendiente.muestras, pendiente.indice);
        }
        await inicio;
      } catch {
        if (cancelado) {
          return;
        }
        cliente.cerrar();
        if (clienteVad === cliente) {
          clienteVad = null;
        }
        await captura.detenerEscuchaContinua();
        setNivel(0);
        setError({ codigo: "vad_no_disponible" });
        despachar({ tipo: "microfono_error" });
      }
    };
    void arrancar();

    return () => {
      cancelado = true;
      clienteVad?.cerrar();
      clienteVad = null;
      setNivel(0);
      void captura.detenerEscuchaContinua();
    };
  }, [manosLibresActivas, silencioCierreMs]);

  const iniciarMedidor = () => {
    const paso = () => {
      setNivel(capturaRef.current?.nivel() ?? 0);
      animacionRef.current = requestAnimationFrame(paso);
    };
    animacionRef.current = requestAnimationFrame(paso);
  };

  const detenerMedidor = () => {
    if (animacionRef.current !== null) {
      cancelAnimationFrame(animacionRef.current);
      animacionRef.current = null;
    }
    setNivel(0);
  };

  const enviarJson = (mensaje: Record<string, unknown>) => {
    const socket = socketRef.current;
    if (socket !== null && socket.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify(mensaje));
    }
  };

  const enviarTurnoGrabado = async () => {
    const captura = capturaRef.current;
    if (captura === null || !captura.grabando) {
      return;
    }
    detenerMedidor();
    try {
      const grabacion = await captura.detenerGrabacion();
      const resultado = await enviarAudio(socketRef.current, grabacion, "pulsar_para_hablar");
      if (resultado === "ok") {
        despachar({ tipo: "soltar_hablar" });
      } else if (resultado === "sin_conexion") {
        despachar({ tipo: "turno_fallido" });
        setError({ codigo: "proveedor_no_disponible" });
      } else {
        despachar({ tipo: "microfono_error" });
        setError({ codigo: "microfono_no_disponible" });
      }
    } catch {
      despachar({ tipo: "microfono_error" });
      setError({ codigo: "microfono_no_disponible" });
    }
  };

  const iniciarHabla = async () => {
    if (micSilenciado || conexion !== "lista" || estado.fase === "escuchando") {
      return;
    }
    if (estado.fase === "pensando" || estado.fase === "hablando") {
      reproductorRef.current?.detener();
      enviarJson({ type: "cancel" });
    }
    setError(null);
    queriendoHablarRef.current = true;
    despachar({ tipo: "pulsar_hablar" });
    if (capturaRef.current === null) {
      capturaRef.current = new CapturaMicrofono();
    }
    try {
      await capturaRef.current.iniciarGrabacion();
    } catch (fallo) {
      queriendoHablarRef.current = false;
      const codigo: CodigoErrorMicrofono =
        fallo instanceof ErrorMicrofono ? fallo.codigo : "microfono_no_disponible";
      setError({ codigo });
      despachar({ tipo: "microfono_error" });
      return;
    }
    if (!queriendoHablarRef.current) {
      await enviarTurnoGrabado();
      return;
    }
    iniciarMedidor();
  };

  const soltarHabla = () => {
    if (!queriendoHablarRef.current) {
      return;
    }
    queriendoHablarRef.current = false;
    if (capturaRef.current?.grabando === true && !capturaRef.current.escuchandoContinuo) {
      void enviarTurnoGrabado();
    }
  };

  const cancelarTurno = () => {
    reproductorRef.current?.detener();
    enviarJson({ type: "cancel" });
    queriendoHablarRef.current = false;
    detenerMedidor();
    if (capturaRef.current?.grabando === true && !capturaRef.current.escuchandoContinuo) {
      void capturaRef.current.cancelarGrabacion();
    }
    despachar({ tipo: "cancelar" });
  };

  const seleccionarConversacion = (id: string | null) => {
    if (id === conversacionIdRef.current) {
      return;
    }
    reproductorRef.current?.detener();
    const socket = socketRef.current;
    if (socket !== null && socket.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify({ type: "cancel" }));
    }
    queriendoHablarRef.current = false;
    detenerMedidor();
    if (capturaRef.current?.grabando === true && !capturaRef.current.escuchandoContinuo) {
      void capturaRef.current.cancelarGrabacion();
    }
    conversacionIdRef.current = id;
    setConversacionId(id);
    setConexionNonce((actual) => actual + 1);
    despachar({ tipo: "reiniciar_conversacion" });
    setError(null);
  };

  const alternarMicrofono = () => {
    const nuevo = !micSilenciado;
    setMicSilenciado(nuevo);
    if (nuevo) {
      reproductorRef.current?.detener();
      enviarJson({ type: "cancel" });
      queriendoHablarRef.current = false;
      detenerMedidor();
      if (capturaRef.current?.grabando === true && !capturaRef.current.escuchandoContinuo) {
        void capturaRef.current.cancelarGrabacion();
      }
      despachar({ tipo: "cancelar" });
    }
  };

  return {
    estado,
    conexion,
    error,
    nivel,
    micSilenciado,
    conversacionId,
    revision,
    iniciarHabla,
    soltarHabla,
    cancelarTurno,
    alternarMicrofono,
    seleccionarConversacion,
    limpiarError: () => setError(null),
  };
}
