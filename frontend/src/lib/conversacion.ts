import type { FuenteWeb } from "./herramientas";

export type Fase = "en_espera" | "escuchando" | "pensando" | "hablando";

export type EstadoHerramienta = "en_curso" | "ok" | "error";

export type ActividadHerramienta = {
  id: string;
  nombre: string;
  estado: EstadoHerramienta;
};

export type AccionNavegador = {
  id: string;
  url: string;
  abierta: boolean;
};

export type EstadoConversacion = {
  fase: Fase;
  transcripcionUsuario: string;
  textoAsistente: string;
  turnoId: string | null;
  audioRecibido: number;
  audioReproducido: number;
  turnoTerminado: boolean;
  herramientas: ActividadHerramienta[];
  accionesNavegador: AccionNavegador[];
  fuentes: FuenteWeb[];
};

export const ESTADO_INICIAL: EstadoConversacion = {
  fase: "en_espera",
  transcripcionUsuario: "",
  textoAsistente: "",
  turnoId: null,
  audioRecibido: 0,
  audioReproducido: 0,
  turnoTerminado: false,
  herramientas: [],
  accionesNavegador: [],
  fuentes: [],
};

export type EventoConversacion =
  | { tipo: "pulsar_hablar" }
  | { tipo: "soltar_hablar" }
  | { tipo: "cancelar" }
  | { tipo: "reiniciar_conversacion" }
  | { tipo: "turno_aceptado"; turnoId: string }
  | { tipo: "transcripcion_usuario"; texto: string }
  | { tipo: "delta_asistente"; delta: string }
  | { tipo: "audio_listo"; seq: number }
  | { tipo: "audio_reproducido"; seq: number }
  | { tipo: "herramienta_inicio"; id: string; nombre: string }
  | { tipo: "herramienta_fin"; id: string; nombre: string; ok: boolean }
  | { tipo: "accion_navegador"; id: string; url: string; abierta: boolean }
  | { tipo: "fuentes_web"; fuentes: FuenteWeb[] }
  | { tipo: "turno_terminado"; turnoId?: string }
  | { tipo: "turno_fallido" }
  | { tipo: "microfono_error" };

function estadoHerramienta(ok: boolean): EstadoHerramienta {
  return ok ? "ok" : "error";
}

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
    case "reiniciar_conversacion":
      return ESTADO_INICIAL;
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
    case "herramienta_inicio": {
      const existente = estado.herramientas.some((herramienta) => herramienta.id === evento.id);
      return {
        ...estado,
        herramientas: existente
          ? estado.herramientas.map((herramienta) =>
              herramienta.id === evento.id
                ? { ...herramienta, nombre: evento.nombre, estado: "en_curso" }
                : herramienta,
            )
          : [
              ...estado.herramientas,
              { id: evento.id, nombre: evento.nombre, estado: "en_curso" },
            ],
      };
    }
    case "herramienta_fin": {
      const nueva: ActividadHerramienta = {
        id: evento.id,
        nombre: evento.nombre,
        estado: estadoHerramienta(evento.ok),
      };
      const existente = estado.herramientas.some((herramienta) => herramienta.id === evento.id);
      return {
        ...estado,
        herramientas: existente
          ? estado.herramientas.map((herramienta) =>
              herramienta.id === evento.id
                ? {
                    ...herramienta,
                    nombre: evento.nombre || herramienta.nombre,
                    estado: nueva.estado,
                  }
                : herramienta,
            )
          : [...estado.herramientas, nueva],
      };
    }
    case "accion_navegador": {
      if (estado.accionesNavegador.some((accion) => accion.id === evento.id)) {
        return estado;
      }
      return {
        ...estado,
        accionesNavegador: [
          ...estado.accionesNavegador,
          { id: evento.id, url: evento.url, abierta: evento.abierta },
        ],
      };
    }
    case "fuentes_web": {
      const vistas = new Set(estado.fuentes.map((fuente) => fuente.url));
      const nuevas = evento.fuentes.filter((fuente) => {
        if (vistas.has(fuente.url)) {
          return false;
        }
        vistas.add(fuente.url);
        return true;
      });
      if (nuevas.length === 0) {
        return estado;
      }
      return { ...estado, fuentes: [...estado.fuentes, ...nuevas] };
    }
    case "turno_terminado": {
      if (estado.fase === "en_espera") {
        return estado;
      }
      if (
        evento.turnoId !== undefined &&
        (estado.turnoId === null || evento.turnoId !== estado.turnoId)
      ) {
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
