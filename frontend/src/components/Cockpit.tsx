import { useQuery } from "@tanstack/react-query";
import { useEffect, useState, type PointerEvent as ReactPointerEvent } from "react";
import { useTranslation } from "react-i18next";

import { useConversacion } from "../hooks/useConversacion";
import { obtenerPerfil } from "../lib/api";
import type { Fase } from "../lib/conversacion";
import {
  CODIGOS_ERROR_PROVEEDOR,
  proveedorEfectivo,
  type ProveedorDefaults,
} from "../lib/proveedor";
import { usePerfilStore } from "../store/perfil";
import { useProveedorStore } from "../store/proveedor";
import { AjustesDialog } from "./AjustesDialog";
import { ConnectionBadge, type ConnectionState } from "./ConnectionBadge";
import { FONDO, HALO_FONDO } from "./estilos";
import { LanguageSwitch } from "./LanguageSwitch";
import { Marca, Orbe } from "./Marca";

const CLAVE_FASE: Record<Fase, string> = {
  en_espera: "states.idle",
  escuchando: "states.listening",
  pensando: "states.thinking",
  hablando: "states.speaking",
};

const CLAVES_ERROR_VOZ: Record<string, string> = {
  permiso_microfono_denegado: "voice.errors.permiso_microfono_denegado",
  microfono_no_disponible: "voice.errors.microfono_no_disponible",
  sin_voz: "voice.errors.sin_voz",
  audio_demasiado_grande: "voice.errors.audio_demasiado_grande",
  clave_requerida: "voice.errors.clave_requerida",
  error_desconocido: "voice.errors.error_desconocido",
};

function claveDeError(codigo: string): string {
  if (CLAVES_ERROR_VOZ[codigo] !== undefined) {
    return CLAVES_ERROR_VOZ[codigo];
  }
  if ((CODIGOS_ERROR_PROVEEDOR as readonly string[]).includes(codigo)) {
    return `provider.errors.${codigo}`;
  }
  return "voice.errors.error_desconocido";
}

export function Cockpit({ defaults }: { defaults: ProveedorDefaults }) {
  const { t, i18n } = useTranslation();
  const perfilId = usePerfilStore((state) => state.perfilId);
  const iniciarPerfil = usePerfilStore((state) => state.iniciarPerfil);
  const config = useProveedorStore((state) => state.config);
  const [ajustesAbiertos, setAjustesAbiertos] = useState(false);

  useEffect(() => {
    iniciarPerfil();
  }, [iniciarPerfil]);

  const perfilQuery = useQuery({
    queryKey: ["perfil", perfilId],
    queryFn: ({ signal }) => {
      if (perfilId === null) {
        return Promise.reject(new Error("El Perfil aún no está inicializado"));
      }
      return obtenerPerfil(perfilId, signal);
    },
    enabled: perfilId !== null,
    retry: 1,
  });

  const idioma: "es" | "en" = i18n.resolvedLanguage === "en" ? "en" : "es";
  const conversacion = useConversacion({
    perfilId,
    idioma,
    defaults,
    config,
    activo: true,
  });
  const { estado, conexion, error, nivel } = conversacion;
  const escuchando = estado.fase === "escuchando";
  const enMarcha = estado.fase === "pensando" || estado.fase === "hablando";

  useEffect(() => {
    const esCampoDeTexto = (objetivo: EventTarget | null): boolean => {
      if (!(objetivo instanceof HTMLElement)) {
        return false;
      }
      return (
        objetivo.tagName === "INPUT" ||
        objetivo.tagName === "TEXTAREA" ||
        objetivo.tagName === "SELECT" ||
        objetivo.isContentEditable
      );
    };
    const alPulsar = (evento: KeyboardEvent) => {
      if (evento.code !== "Space" || evento.repeat || ajustesAbiertos) {
        return;
      }
      const objetivo = evento.target;
      if (esCampoDeTexto(objetivo)) {
        return;
      }
      if (objetivo instanceof Element && objetivo.closest("[role='dialog']") !== null) {
        return;
      }
      evento.preventDefault();
      void conversacion.iniciarHabla();
    };
    const alSoltar = (evento: KeyboardEvent) => {
      if (evento.code !== "Space" || ajustesAbiertos || esCampoDeTexto(evento.target)) {
        return;
      }
      evento.preventDefault();
      conversacion.soltarHabla();
    };
    window.addEventListener("keydown", alPulsar);
    window.addEventListener("keyup", alSoltar);
    return () => {
      window.removeEventListener("keydown", alPulsar);
      window.removeEventListener("keyup", alSoltar);
    };
  });

  const connection: ConnectionState = perfilQuery.isSuccess
    ? "connected"
    : perfilQuery.isError
      ? "error"
      : "connecting";

  const efectivo = proveedorEfectivo(defaults, config);
  const resumenProveedor = `${t(
    efectivo.preset === "openai" ? "provider.presetOpenai" : "provider.presetCustom",
  )} · ${efectivo.modeloChat}`;
  const origenClave = t(
    efectivo.claveOrigen === "servidor" ? "provider.summaryServerKey" : "provider.summaryClientKey",
  );

  const alPulsarBoton = (evento: ReactPointerEvent<HTMLButtonElement>) => {
    evento.preventDefault();
    evento.currentTarget.setPointerCapture?.(evento.pointerId);
    void conversacion.iniciarHabla();
  };
  const alSoltarBoton = (evento: ReactPointerEvent<HTMLButtonElement>) => {
    evento.preventDefault();
    conversacion.soltarHabla();
  };

  let textoAyuda: string;
  if (conexion === "conectando") {
    textoAyuda = t("voice.connecting");
  } else if (conexion === "error") {
    textoAyuda = t("voice.disconnected");
  } else if (escuchando) {
    textoAyuda = t("talk.holding");
  } else {
    textoAyuda = t("talk.hint");
  }

  return (
    <div className={FONDO}>
      <div aria-hidden="true" className={HALO_FONDO} />

      <header className="relative z-10 flex flex-wrap items-center justify-between gap-4 px-5 py-5 sm:px-8">
        <Marca conEncabezado />
        <div className="flex flex-wrap items-center gap-3 sm:gap-4">
          <ConnectionBadge state={connection} />
          <LanguageSwitch />
          <button
            type="button"
            onClick={() => setAjustesAbiertos(true)}
            aria-haspopup="dialog"
            className="rounded-full border border-white/10 bg-white/[0.04] px-3 py-1.5 text-xs text-slate-300 transition-colors hover:bg-white/10 hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300"
          >
            {t("settings.open")}
          </button>
        </div>
      </header>

      <main className="relative z-10 flex flex-1 flex-col items-center justify-center gap-5 px-4 pb-8 pt-2 text-center sm:gap-6 sm:px-6">
        <Orbe
          etiqueta={t("cockpit.orbLabel")}
          className="h-40 w-40 sm:h-52 sm:w-52"
          nivel={escuchando ? nivel : 0}
        />

        <div
          role="status"
          aria-live="polite"
          className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.05] px-4 py-1.5 text-sm text-cyan-100 backdrop-blur"
        >
          <span
            aria-hidden="true"
            className={`h-1.5 w-1.5 rounded-full bg-cyan-300 ${escuchando || enMarcha ? "motion-safe:animate-pulse" : ""}`}
          />
          {t(CLAVE_FASE[estado.fase])}
        </div>

        {estado.transcripcionUsuario !== "" || estado.textoAsistente !== "" ? (
          <section
            aria-label={t("transcript.region")}
            className="w-full max-w-xl space-y-2.5 text-left"
          >
            {estado.transcripcionUsuario !== "" && (
              <div className="rounded-2xl border border-white/10 bg-white/[0.04] px-4 py-3 backdrop-blur">
                <p className="text-[10px] font-semibold uppercase tracking-[0.2em] text-slate-500">
                  {t("transcript.you")}
                </p>
                <p className="mt-1 text-sm text-slate-200 sm:text-base">
                  {estado.transcripcionUsuario}
                </p>
              </div>
            )}
            {estado.textoAsistente !== "" && (
              <div className="rounded-2xl border border-cyan-300/15 bg-cyan-300/[0.06] px-4 py-3 backdrop-blur">
                <p className="text-[10px] font-semibold uppercase tracking-[0.2em] text-cyan-200/70">
                  {t("transcript.vox")}
                </p>
                <p aria-live="polite" className="mt-1 text-sm text-cyan-50 sm:text-base">
                  {estado.textoAsistente}
                </p>
              </div>
            )}
          </section>
        ) : (
          <p className="max-w-md text-balance text-sm text-slate-500 sm:text-base">
            {t("cockpit.hint")}
          </p>
        )}

        {error !== null && (
          <p
            role="alert"
            className="max-w-xl rounded-xl border border-rose-400/30 bg-rose-400/10 px-4 py-2 text-sm text-rose-200"
          >
            {t(claveDeError(error.codigo))}
          </p>
        )}

        <div className="mt-1 flex flex-col items-center gap-3">
          <div className="flex items-center gap-3">
            {enMarcha && (
              <button
                type="button"
                onClick={conversacion.cancelarTurno}
                className="rounded-full border border-white/10 bg-white/[0.04] px-4 py-2.5 text-xs text-slate-300 transition-colors hover:bg-white/10 hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300"
              >
                {t("talk.cancel")}
              </button>
            )}
            <button
              type="button"
              onPointerDown={alPulsarBoton}
              onPointerUp={alSoltarBoton}
              onPointerCancel={alSoltarBoton}
              onContextMenu={(evento) => evento.preventDefault()}
              disabled={conexion !== "lista"}
              aria-pressed={escuchando}
              aria-label={t("talk.button")}
              className={`relative flex h-16 w-16 items-center justify-center rounded-full bg-gradient-to-br from-cyan-300 to-indigo-400 text-slate-950 shadow-[0_0_40px_-6px_rgba(34,211,238,0.8)] transition-transform focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-cyan-300 disabled:cursor-not-allowed disabled:opacity-40 sm:h-20 sm:w-20 ${
                escuchando ? "scale-110 ring-4 ring-cyan-300/40" : "hover:scale-105 active:scale-95"
              }`}
            >
              <svg
                aria-hidden="true"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
                className="h-7 w-7 sm:h-8 sm:w-8"
              >
                <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" />
                <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
                <path d="M12 19v3" />
              </svg>
            </button>
          </div>
          <p aria-live="polite" className="text-xs text-slate-400 sm:text-sm">
            {textoAyuda}
          </p>
        </div>
      </main>

      <footer className="relative z-10 flex flex-col items-center gap-1.5 px-6 pb-6 text-center text-[11px] text-slate-600">
        <div className="flex flex-wrap items-center justify-center gap-x-4 gap-y-1">
          <span className="inline-flex items-center gap-1.5">
            <span>{t("profile.label")}</span>
            {perfilId !== null && (
              <span className="font-mono text-slate-500" title={perfilId}>
                {perfilId.slice(0, 8)}
              </span>
            )}
          </span>
          <span data-testid="provider-summary" className="inline-flex items-center gap-1.5">
            <span>{t("provider.summaryLabel")}:</span>
            <span className="text-slate-500">
              {resumenProveedor} · {origenClave}
            </span>
          </span>
        </div>
      </footer>

      {ajustesAbiertos && (
        <AjustesDialog defaults={defaults} onCerrar={() => setAjustesAbiertos(false)} />
      )}
    </div>
  );
}
