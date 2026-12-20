import { useEffect, useReducer, useRef, useState } from "react";

import {
  CapturaMicrofono,
  ErrorMicrofono,
  ReproductorAudio,
  type CodigoErrorMicrofono,
} from "../lib/audio";
import { ESTADO_INICIAL, reducir, type EstadoConversacion } from "../lib/conversacion";
import type { ProveedorConfig, ProveedorDefaults } from "../lib/proveedor";

export type EstadoConexion = "conectando" | "lista" | "error";

export type ErrorConversacion = { codigo: string };

type Parametros = {
  perfilId: string | null;
  idioma: "es" | "en";
  defaults: ProveedorDefaults;
  config: ProveedorConfig | null;
  activo: boolean;
  conversacionIdInicial?: string | null;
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

function urlSocket(): string {
  const esquema = window.location.protocol === "https:" ? "wss" : "ws";
  return `${esquema}://${window.location.host}/ws/conversation`;
}

export function useConversacion({
  perfilId,
  idioma,
  defaults,
  config,
  activo,
  conversacionIdInicial = null,
}: Parametros): {
  estado: EstadoConversacion;
  conexion: EstadoConexion;
  error: ErrorConversacion | null;
  nivel: number;
  iniciarHabla: () => Promise<void>;
  soltarHabla: () => void;
  cancelarTurno: () => void;
  limpiarError: () => void;
} {
  const [estado, despachar] = useReducer(reducir, ESTADO_INICIAL);
  const [error, setError] = useState<ErrorConversacion | null>(null);
  const [nivel, setNivel] = useState(0);

  const claveConexion = activo && perfilId !== null ? `${perfilId}|${idioma}` : null;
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
    const marcarConexion = (nuevo: EstadoConexion) => {
      setConexionRegistrada({ clave: claveConexion, estado: nuevo });
    };

    let socket: WebSocket;
    try {
      socket = new WebSocket(urlSocket());
    } catch {
      queueMicrotask(() => {
        if (!cerrado) {
          marcarConexion("error");
        }
      });
      return;
    }
    socket.binaryType = "arraybuffer";
    socketRef.current = socket;

    const enviarJson = (mensaje: Record<string, unknown>) => {
      if (socket.readyState === WebSocket.OPEN) {
        socket.send(JSON.stringify(mensaje));
      }
    };

    const manejarMensaje = (mensaje: MensajeServidor) => {
      switch (mensaje.type) {
        case "session.ready":
          setError(null);
          marcarConexion("lista");
          break;
        case "turn.accepted": {
          const turnoId = typeof mensaje.turno_id === "string" ? mensaje.turno_id : "";
          if (typeof mensaje.conversacion_id === "string") {
            conversacionIdRef.current = mensaje.conversacion_id;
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
        case "assistant.done":
          despachar({ tipo: "turno_terminado" });
          break;
        case "turn.failed":
          despachar({ tipo: "turno_fallido" });
          setError({
            codigo: typeof mensaje.code === "string" ? mensaje.code : "error_desconocido",
          });
          break;
        case "error": {
          const datos = mensaje.error as { code?: string } | undefined;
          const codigo = datos?.code ?? "error_desconocido";
          if (codigo === "conversacion_no_encontrada") {
            conversacionIdRef.current = null;
          } else {
            setError({ codigo });
          }
          break;
        }
        default:
          break;
      }
    };

    socket.onopen = () => {
      if (cerrado) {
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
      if (typeof evento.data !== "string") {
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
      if (!cerrado) {
        marcarConexion("error");
      }
    };
    socket.onclose = () => {
      if (!cerrado) {
        marcarConexion("error");
      }
    };

    return () => {
      cerrado = true;
      if (socket.readyState === WebSocket.OPEN || socket.readyState === WebSocket.CONNECTING) {
        socket.close();
      }
      socketRef.current = null;
    };
  }, [claveConexion, perfilId, idioma, defaults, config]);

  useEffect(() => {
    return () => {
      if (animacionRef.current !== null) {
        cancelAnimationFrame(animacionRef.current);
      }
      if (capturaRef.current !== null) {
        void capturaRef.current.cancelarGrabacion();
        capturaRef.current = null;
      }
    };
  }, []);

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
      const audio = await grabacion.blob.arrayBuffer();
      const socket = socketRef.current;
      if (socket === null || socket.readyState !== WebSocket.OPEN) {
        despachar({ tipo: "turno_fallido" });
        setError({ codigo: "proveedor_no_disponible" });
        return;
      }
      socket.send(
        JSON.stringify({ type: "utterance", mime: grabacion.mime, modo: "pulsar_para_hablar" }),
      );
      socket.send(audio);
      despachar({ tipo: "soltar_hablar" });
    } catch {
      despachar({ tipo: "microfono_error" });
      setError({ codigo: "microfono_no_disponible" });
    }
  };

  const iniciarHabla = async () => {
    if (conexion !== "lista" || estado.fase === "escuchando") {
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
    if (capturaRef.current?.grabando === true) {
      void enviarTurnoGrabado();
    }
  };

  const cancelarTurno = () => {
    reproductorRef.current?.detener();
    enviarJson({ type: "cancel" });
    queriendoHablarRef.current = false;
    detenerMedidor();
    if (capturaRef.current?.grabando === true) {
      void capturaRef.current.cancelarGrabacion();
    }
    despachar({ tipo: "cancelar" });
  };

  return {
    estado,
    conexion,
    error,
    nivel,
    iniciarHabla,
    soltarHabla,
    cancelarTurno,
    limpiarError: () => setError(null),
  };
}
