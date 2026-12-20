export type Fase = "en_espera" | "escuchando" | "pensando" | "hablando";

export type EstadoConversacion = {
  fase: Fase;
  transcripcionUsuario: string;
  textoAsistente: string;
  turnoId: string | null;
  audioRecibido: number;
  audioReproducido: number;
  turnoTerminado: boolean;
};

export const ESTADO_INICIAL: EstadoConversacion = {
  fase: "en_espera",
  transcripcionUsuario: "",
  textoAsistente: "",
  turnoId: null,
  audioRecibido: 0,
  audioReproducido: 0,
  turnoTerminado: false,
};

export type EventoConversacion =
  | { tipo: "pulsar_hablar" }
  | { tipo: "soltar_hablar" }
  | { tipo: "cancelar" }
  | { tipo: "turno_aceptado"; turnoId: string }
  | { tipo: "transcripcion_usuario"; texto: string }
  | { tipo: "delta_asistente"; delta: string }
  | { tipo: "audio_listo"; seq: number }
  | { tipo: "audio_reproducido"; seq: number }
  | { tipo: "turno_terminado" }
  | { tipo: "turno_fallido" }
  | { tipo: "microfono_error" };

export function reducir(
  estado: EstadoConversacion,
  evento: EventoConversacion,
): EstadoConversacion {
  switch (evento.tipo) {
    case "pulsar_hablar":
      if (estado.fase === "escuchando") {
        return estado;
      }
      return { ...ESTADO_INICIAL, fase: "escuchando" };
    case "soltar_hablar":
      return estado.fase === "escuchando" ? { ...estado, fase: "pensando" } : estado;
    case "cancelar":
      return estado.fase === "en_espera" ? estado : { ...ESTADO_INICIAL };
    case "turno_aceptado":
      return { ...estado, turnoId: evento.turnoId };
    case "transcripcion_usuario":
      return { ...estado, transcripcionUsuario: evento.texto };
    case "delta_asistente":
      return { ...estado, textoAsistente: estado.textoAsistente + evento.delta };
    case "audio_listo":
      return {
        ...estado,
        fase: "hablando",
        audioRecibido: Math.max(estado.audioRecibido, evento.seq + 1),
      };
    case "audio_reproducido": {
      const audioReproducido = Math.max(estado.audioReproducido, evento.seq + 1);
      const terminado = estado.turnoTerminado && audioReproducido >= estado.audioRecibido;
      return {
        ...estado,
        audioReproducido,
        fase: terminado ? "en_espera" : estado.fase,
      };
    }
    case "turno_terminado": {
      if (estado.fase === "en_espera") {
        return estado;
      }
      const audioPendiente = estado.audioReproducido < estado.audioRecibido;
      return {
        ...estado,
        turnoTerminado: true,
        fase: audioPendiente ? "hablando" : "en_espera",
      };
    }
    case "turno_fallido":
    case "microfono_error":
      return { ...estado, fase: "en_espera", turnoTerminado: true };
  }
}
