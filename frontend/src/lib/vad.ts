export type ConfigVad = {
  silencioCierreMs: number;
  hablaMinimaMs: number;
  prerollMs: number;
  umbral: number;
  factorRuido: number;
};

export const CONFIG_VAD_POR_DEFECTO: ConfigVad = {
  silencioCierreMs: 900,
  hablaMinimaMs: 250,
  prerollMs: 300,
  umbral: 0.045,
  factorRuido: 2.5,
};

export type EstadoVad = {
  hablando: boolean;
  iniciadoEn: number | null;
  ultimaVozEn: number | null;
  ruido: number;
};

export type EventoVad = "inicio_habla" | "fin_habla" | null;

export function crearEstadoVad(): EstadoVad {
  return { hablando: false, iniciadoEn: null, ultimaVozEn: null, ruido: 0.005 };
}

export function evaluarVad(
  estado: EstadoVad,
  nivel: number,
  ahoraMs: number,
  config: ConfigVad = CONFIG_VAD_POR_DEFECTO,
): { evento: EventoVad; estado: EstadoVad } {
  const umbralEfectivo = Math.max(config.umbral, estado.ruido * config.factorRuido);
  const hayVoz = nivel >= umbralEfectivo;
  let { hablando, iniciadoEn, ultimaVozEn, ruido } = estado;
  let evento: EventoVad = null;

  if (!hablando) {
    ruido = ruido * 0.95 + Math.min(nivel, umbralEfectivo) * 0.05;
    if (hayVoz) {
      iniciadoEn = iniciadoEn ?? ahoraMs;
      if (ahoraMs - iniciadoEn >= config.hablaMinimaMs) {
        hablando = true;
        ultimaVozEn = ahoraMs;
        evento = "inicio_habla";
      }
    } else {
      iniciadoEn = null;
    }
  } else {
    if (hayVoz) {
      ultimaVozEn = ahoraMs;
    }
    if (ultimaVozEn !== null && ahoraMs - ultimaVozEn >= config.silencioCierreMs) {
      hablando = false;
      iniciadoEn = null;
      ultimaVozEn = null;
      evento = "fin_habla";
    }
  }

  return { evento, estado: { hablando, iniciadoEn, ultimaVozEn, ruido } };
}
