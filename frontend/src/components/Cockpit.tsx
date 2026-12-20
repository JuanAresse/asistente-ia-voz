import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type PointerEvent as ReactPointerEvent,
} from "react";
import { useTranslation } from "react-i18next";

import { useConversacion } from "../hooks/useConversacion";
import { actualizarPerfil, obtenerPerfil, type Perfil } from "../lib/api";
import { ReproductorAvisos } from "../lib/audio";
import type { AvisoEntrante } from "../lib/avisos";
import { obtenerConversacion } from "../lib/conversaciones";
import type { Fase } from "../lib/conversacion";
import { formatearNumero } from "../lib/formato";
import { CLAVES_NOMBRE_HERRAMIENTA, type FuenteWeb } from "../lib/herramientas";
import {
  esIdioma,
  leerIdiomaConversacion,
  persistirIdiomaConversacion,
  type Idioma,
} from "../lib/idioma";
import {
  CODIGOS_ERROR_PROVEEDOR,
  proveedorEfectivo,
  type ProveedorDefaults,
} from "../lib/proveedor";
import { usePerfilStore } from "../store/perfil";
import {
  SILENCIO_CIERRE_MAX_MS,
  SILENCIO_CIERRE_MIN_MS,
  usePreferenciasStore,
} from "../store/preferencias";
import { useProveedorStore } from "../store/proveedor";
import { AjustesDialog } from "./AjustesDialog";
import { ConnectionBadge, type ConnectionState } from "./ConnectionBadge";
import { ConversationLanguageSwitch } from "./ConversationLanguageSwitch";
import { FONDO, HALO_FONDO } from "./estilos";
import { LanguageSwitch } from "./LanguageSwitch";
import { Marca, Orbe } from "./Marca";
import { PanelMemoria, type PestanaMemoria } from "./PanelMemoria";

const CLAVE_FASE: Record<Fase, string> = {
  en_espera: "states.idle",
  escuchando: "states.listening",
  pensando: "states.thinking",
  hablando: "states.speaking",
};

const CLAVES_ERROR_VOZ: Record<string, string> = {
  permiso_microfono_denegado: "voice.errors.permiso_microfono_denegado",
  microfono_no_disponible: "voice.errors.microfono_no_disponible",
  vad_no_disponible: "voice.errors.vad_no_disponible",
  sin_voz: "voice.errors.sin_voz",
  audio_demasiado_grande: "voice.errors.audio_demasiado_grande",
  clave_requerida: "voice.errors.clave_requerida",
  conexion_perdida: "voice.errors.conexion_perdida",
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
  const queryClient = useQueryClient();
  const idiomaInterfaz: Idioma = i18n.resolvedLanguage === "en" ? "en" : "es";
  const [idiomaConversacion, setIdiomaConversacion] = useState<Idioma>(
    () => leerIdiomaConversacion() ?? idiomaInterfaz,
  );
  const adoptarIdiomaPerfilRef = useRef(false);
  const perfilId = usePerfilStore((state) => state.perfilId);
  const iniciarPerfil = usePerfilStore((state) => state.iniciarPerfil);
  const restaurarPerfil = usePerfilStore((state) => state.restaurarPerfil);
  const config = useProveedorStore((state) => state.config);
  const [ajustesAbiertos, setAjustesAbiertos] = useState(false);
  const [panelAbierto, setPanelAbierto] = useState(false);
  const [pestanaPanel, setPestanaPanel] = useState<PestanaMemoria>("recuerdos");
  const [avisosVisibles, setAvisosVisibles] = useState<AvisoEntrante[]>([]);
  const reproductorAvisosRef = useRef<ReproductorAvisos | null>(null);
  const recibirAviso = useCallback((aviso: AvisoEntrante) => {
    setAvisosVisibles((actuales) =>
      actuales.some((existente) => existente.id === aviso.id)
        ? actuales
        : [...actuales, aviso],
    );
    const reproductor = (reproductorAvisosRef.current ??= new ReproductorAvisos());
    void reproductor.reproducir(aviso.audio);
  }, []);
  const cerrarAviso = (avisoId: string) => {
    setAvisosVisibles((actuales) => actuales.filter((aviso) => aviso.id !== avisoId));
  };
  const abrirPanel = (pestana: PestanaMemoria) => {
    setPestanaPanel(pestana);
    setPanelAbierto(true);
  };
  const modo = usePreferenciasStore((state) => state.modo);
  const silencioCierreMs = usePreferenciasStore((state) => state.silencioCierreMs);
  const cargarPreferencias = usePreferenciasStore((state) => state.cargar);
  const cambiarModo = usePreferenciasStore((state) => state.cambiarModo);
  const cambiarSilencioCierre = usePreferenciasStore((state) => state.cambiarSilencioCierre);

  useEffect(() => {
    iniciarPerfil();
    cargarPreferencias();
  }, [iniciarPerfil, cargarPreferencias]);

  useEffect(() => {
    return () => {
      reproductorAvisosRef.current?.cerrar();
    };
  }, []);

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

  const idiomaPerfil = perfilQuery.data?.idioma_preferido;
  const perfilCargadoId = perfilQuery.data?.id;
  useEffect(() => {
    if (!esIdioma(idiomaPerfil)) {
      return;
    }
    const debeAdoptar = adoptarIdiomaPerfilRef.current || leerIdiomaConversacion() === null;
    if (!debeAdoptar) {
      return;
    }
    adoptarIdiomaPerfilRef.current = false;
    setIdiomaConversacion(idiomaPerfil);
    persistirIdiomaConversacion(idiomaPerfil);
  }, [idiomaPerfil, perfilCargadoId]);

  const cambiarIdiomaConversacion = (nuevo: Idioma) => {
    if (nuevo === idiomaConversacion) {
      return;
    }
    setIdiomaConversacion(nuevo);
    persistirIdiomaConversacion(nuevo);
    if (perfilId === null) {
      return;
    }
    queryClient.setQueryData<Perfil>(["perfil", perfilId], (actual) =>
      actual === undefined ? actual : { ...actual, idioma_preferido: nuevo },
    );
    void actualizarPerfil(perfilId, nuevo)
      .then((perfilActualizado) => {
        queryClient.setQueryData(["perfil", perfilId], perfilActualizado);
      })
      .catch(() => {
        // El idioma queda guardado en el navegador y se sincroniza al reconectar.
      });
  };

  const conversacion = useConversacion({
    perfilId,
    idioma: idiomaConversacion,
    defaults,
    config,
    activo: true,
    modo,
    silencioCierreMs,
    alRecibirAviso: recibirAviso,
  });
  const { estado, conexion, error, nivel, micSilenciado } = conversacion;
  const escuchando = estado.fase === "escuchando";
  const enMarcha = estado.fase === "pensando" || estado.fase === "hablando";
  const manosLibres = modo === "manos_libres";

  const detalleQuery = useQuery({
    queryKey: ["conversacion", perfilId, conversacion.conversacionId, conversacion.revision],
    queryFn: ({ signal }) => {
      if (perfilId === null || conversacion.conversacionId === null) {
        return Promise.reject(new Error("No hay Conversación activa"));
      }
      return obtenerConversacion(perfilId, conversacion.conversacionId, signal);
    },
    enabled: perfilId !== null && conversacion.conversacionId !== null,
    retry: 1,
  });
  const turnosGuardados = detalleQuery.data?.turnos ?? [];
  const ultimoTurno = turnosGuardados.length > 0 ? turnosGuardados[turnosGuardados.length - 1] : undefined;
  const textoUsuarioVisible =
    estado.transcripcionUsuario !== ""
      ? estado.transcripcionUsuario
      : (ultimoTurno?.texto_usuario ?? "");
  const textoAsistenteVisible =
    estado.textoAsistente !== "" ? estado.textoAsistente : (ultimoTurno?.texto_asistente ?? "");
  const fuentesPersistidas: FuenteWeb[] = (ultimoTurno?.herramientas ?? []).flatMap(
    (herramienta) => herramienta.fuentes ?? [],
  );
  const fuentesVisibles: FuenteWeb[] =
    estado.fuentes.length > 0
      ? estado.fuentes
      : estado.turnoId === null && estado.textoAsistente === ""
        ? fuentesPersistidas
        : [];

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
      if (
        evento.code !== "Space" ||
        evento.repeat ||
        ajustesAbiertos ||
        panelAbierto ||
        manosLibres
      ) {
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
      if (
        evento.code !== "Space" ||
        ajustesAbiertos ||
        panelAbierto ||
        manosLibres ||
        esCampoDeTexto(evento.target)
      ) {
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

  const connection: ConnectionState = perfilQuery.isError
    ? "error"
    : conexion === "reconectando"
      ? "reconnecting"
      : conexion === "error"
        ? "error"
        : perfilQuery.isSuccess && conexion === "lista"
          ? "connected"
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
  const valorSilencio = formatearNumero(silencioCierreMs / 1000, i18n.resolvedLanguage, {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  });

  let textoAyuda: string;
  if (conexion === "reconectando") {
    textoAyuda = t("voice.reconnecting");
  } else if (conexion === "conectando") {
    textoAyuda = t("voice.connecting");
  } else if (conexion === "error") {
    textoAyuda = t("voice.disconnected");
  } else if (micSilenciado) {
    textoAyuda = t("talk.mutedHint");
  } else if (manosLibres) {
    textoAyuda = t("talk.handsFreeHint");
  } else if (escuchando) {
    textoAyuda = t("talk.holding");
  } else {
    textoAyuda = t("talk.hint");
  }

  const elegirModo = (nuevo: typeof modo) => {
    if (nuevo === modo) {
      return;
    }
    conversacion.cancelarTurno();
    cambiarModo(nuevo);
  };

  const nombreHerramienta = (nombre: string): string => {
    const clave = CLAVES_NOMBRE_HERRAMIENTA[nombre];
    return clave !== undefined ? t(clave) : nombre;
  };

  return (
    <div className={FONDO}>
      <div aria-hidden="true" className={HALO_FONDO} />

      <header className="relative z-10 flex flex-col gap-3 px-4 py-4 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between sm:gap-4 sm:px-8 sm:py-5">
        <Marca conEncabezado />
        <nav
          aria-label={t("nav.actions")}
          className="flex w-full flex-wrap items-center gap-2 sm:w-auto sm:justify-end sm:gap-3"
        >
          <ConnectionBadge state={connection} />
          <LanguageSwitch />
          <ConversationLanguageSwitch
            idioma={idiomaConversacion}
            onCambiar={cambiarIdiomaConversacion}
          />
          <button
            type="button"
            onClick={() => abrirPanel("conversaciones")}
            aria-haspopup="dialog"
            className="rounded-full border border-white/10 bg-white/[0.04] px-3 py-2 text-xs text-slate-200 transition-colors hover:bg-white/10 hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 sm:py-1.5"
          >
            {t("conversations.open")}
          </button>
          <button
            type="button"
            onClick={() => abrirPanel("recuerdos")}
            aria-haspopup="dialog"
            className="rounded-full border border-white/10 bg-white/[0.04] px-3 py-2 text-xs text-slate-200 transition-colors hover:bg-white/10 hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 sm:py-1.5"
          >
            {t("memory.open")}
          </button>
          <button
            type="button"
            onClick={() => setAjustesAbiertos(true)}
            aria-haspopup="dialog"
            className="rounded-full border border-white/10 bg-white/[0.04] px-3 py-2 text-xs text-slate-200 transition-colors hover:bg-white/10 hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 sm:py-1.5"
          >
            {t("settings.open")}
          </button>
        </nav>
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

        <section
          aria-label={t("transcript.region")}
          aria-live="polite"
          aria-atomic="false"
          className="w-full max-w-xl space-y-2.5 text-left"
        >
          {textoUsuarioVisible !== "" && (
            <div className="rounded-2xl border border-white/10 bg-white/[0.04] px-4 py-3 backdrop-blur">
              <p className="text-[10px] font-semibold uppercase tracking-[0.2em] text-slate-400">
                {t("transcript.you")}
              </p>
              <p className="mt-1 text-sm text-slate-100 sm:text-base">{textoUsuarioVisible}</p>
            </div>
          )}
          {textoAsistenteVisible !== "" && (
            <div className="rounded-2xl border border-cyan-300/15 bg-cyan-300/[0.06] px-4 py-3 backdrop-blur">
              <p className="text-[10px] font-semibold uppercase tracking-[0.2em] text-cyan-200/80">
                {t("transcript.vox")}
              </p>
              <p className="mt-1 text-sm text-cyan-50 sm:text-base">{textoAsistenteVisible}</p>
            </div>
          )}
          {textoUsuarioVisible === "" && textoAsistenteVisible === "" && (
            <p className="mx-auto max-w-md text-balance text-center text-sm text-slate-400 sm:text-base">
              {t("cockpit.hint")}
            </p>
          )}
        </section>

        {fuentesVisibles.length > 0 && (
          <section
            aria-label={t("sources.region")}
            className="w-full max-w-xl rounded-2xl border border-cyan-300/15 bg-cyan-300/[0.04] px-4 py-3 text-left backdrop-blur"
          >
            <h2 className="text-[10px] font-semibold uppercase tracking-[0.2em] text-cyan-200/70">
              {t("sources.title")}
            </h2>
            <ul aria-label={t("sources.listLabel")} className="mt-1.5 space-y-1.5">
              {fuentesVisibles.map((fuente) => (
                <li key={fuente.url} className="text-sm">
                  <a
                    href={fuente.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="font-medium text-cyan-300 underline decoration-cyan-300/40 underline-offset-2 hover:text-cyan-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300"
                  >
                    {fuente.titulo}
                  </a>
                  <span className="ml-2 break-all text-xs text-slate-400">{fuente.url}</span>
                </li>
              ))}
            </ul>
          </section>
        )}

        {(estado.herramientas.length > 0 || estado.accionesNavegador.length > 0) && (
          <div className="flex w-full max-w-xl flex-col gap-2.5 text-left">
            {estado.herramientas.length > 0 && (
              <ul
                aria-label={t("tools.activityRegion")}
                aria-live="polite"
                className="flex flex-wrap items-center justify-center gap-2 sm:justify-start"
              >
                {estado.herramientas.map((herramienta) => (
                  <li
                    key={herramienta.id}
                    data-estado={herramienta.estado}
                    className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs backdrop-blur ${
                      herramienta.estado === "error"
                        ? "border-rose-400/30 bg-rose-400/10 text-rose-200"
                        : herramienta.estado === "ok"
                          ? "border-emerald-300/25 bg-emerald-300/10 text-emerald-100"
                          : "border-cyan-300/25 bg-cyan-300/10 text-cyan-100"
                    }`}
                  >
                    <span
                      aria-hidden="true"
                      className={`h-1.5 w-1.5 rounded-full ${
                        herramienta.estado === "error"
                          ? "bg-rose-300"
                          : herramienta.estado === "ok"
                            ? "bg-emerald-300"
                            : "bg-cyan-300 motion-safe:animate-pulse"
                      }`}
                    />
                    <span>{nombreHerramienta(herramienta.nombre)}</span>
                    <span className="text-slate-400">
                      {t(`tools.status.${herramienta.estado}`)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
            {estado.accionesNavegador.map((accion) => (
              <section
                key={accion.id}
                aria-label={t("tools.browserAction.title")}
                className="rounded-2xl border border-indigo-300/25 bg-indigo-300/[0.07] px-4 py-3 backdrop-blur"
              >
                <p className="text-[10px] font-semibold uppercase tracking-[0.2em] text-indigo-200/70">
                  {t("tools.browserAction.title")}
                </p>
                <p className="mt-1 text-sm text-slate-200">
                  {t(
                    accion.abierta
                      ? "tools.browserAction.opened"
                      : "tools.browserAction.blocked",
                  )}
                </p>
                <a
                  href={accion.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="mt-2 inline-block max-w-full truncate text-sm font-medium text-cyan-300 underline decoration-cyan-300/40 underline-offset-2 hover:text-cyan-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300"
                >
                  {accion.url}
                </a>
              </section>
            ))}
          </div>
        )}

        {error !== null && (
          <div
            role="alert"
            className="flex max-w-xl flex-col items-center gap-2 rounded-xl border border-rose-400/30 bg-rose-400/10 px-4 py-2 text-sm text-rose-200"
          >
            <p>{t(claveDeError(error.codigo), { segundos: error.retryAfter ?? 5 })}</p>
            {(error.codigo === "clave_invalida" || error.codigo === "clave_requerida") && (
              <button
                type="button"
                onClick={() => setAjustesAbiertos(true)}
                className="rounded-full border border-rose-300/40 px-3 py-1 text-xs font-medium text-rose-100 transition-colors hover:bg-rose-300/15 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-rose-200"
              >
                {t("voice.openSettings")}
              </button>
            )}
          </div>
        )}

        <div className="mt-1 flex w-full flex-col items-center gap-3">
          <div
            role="group"
            aria-label={t("modes.label")}
            className="inline-flex max-w-full flex-wrap items-center justify-center rounded-full border border-white/10 bg-white/[0.04] p-0.5"
          >
            {(["pulsar_para_hablar", "manos_libres"] as const).map((opcion) => (
              <button
                key={opcion}
                type="button"
                aria-pressed={modo === opcion}
                onClick={() => elegirModo(opcion)}
                className={`rounded-full px-3 py-2 text-xs transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 sm:py-1.5 ${
                  modo === opcion
                    ? "bg-cyan-300/90 font-semibold text-slate-950"
                    : "text-slate-300 hover:text-white"
                }`}
              >
                {t(opcion === "pulsar_para_hablar" ? "modes.pulsar" : "modes.manosLibres")}
              </button>
            ))}
          </div>

          {manosLibres && (
            <label className="flex max-w-full flex-wrap items-center justify-center gap-2 text-xs text-slate-300 sm:gap-3">
              <span>{t("talk.silenceLabel")}</span>
              <input
                type="range"
                min={SILENCIO_CIERRE_MIN_MS}
                max={SILENCIO_CIERRE_MAX_MS}
                step={100}
                value={silencioCierreMs}
                onChange={(evento) => cambiarSilencioCierre(Number(evento.target.value))}
                aria-label={t("talk.silenceLabel")}
                aria-valuetext={t("talk.silenceValue", { valor: valorSilencio })}
                className="h-1.5 w-36 cursor-pointer accent-cyan-300"
              />
              <span aria-hidden="true" className="w-12 text-right font-mono text-slate-200">
                {t("talk.silenceValue", { valor: valorSilencio })}
              </span>
            </label>
          )}

          <div className="flex flex-wrap items-center justify-center gap-3">
            {enMarcha && (
              <button
                type="button"
                onClick={conversacion.cancelarTurno}
                className="rounded-full border border-white/10 bg-white/[0.04] px-4 py-2.5 text-xs text-slate-200 transition-colors hover:bg-white/10 hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300"
              >
                {t("talk.cancel")}
              </button>
            )}
            {!manosLibres && (
              <button
                type="button"
                onPointerDown={alPulsarBoton}
                onPointerUp={alSoltarBoton}
                onPointerCancel={alSoltarBoton}
                onContextMenu={(evento) => evento.preventDefault()}
                disabled={conexion !== "lista" || micSilenciado}
                aria-pressed={escuchando}
                aria-label={t("talk.button")}
                aria-keyshortcuts="Space"
                aria-describedby="ayuda-voz"
                className={`relative flex h-16 w-16 items-center justify-center rounded-full bg-gradient-to-br from-cyan-300 to-indigo-400 text-slate-950 shadow-[0_0_40px_-6px_rgba(34,211,238,0.8)] transition-transform focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-cyan-300 disabled:cursor-not-allowed disabled:opacity-40 motion-reduce:transition-none sm:h-20 sm:w-20 ${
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
            )}
            <button
              type="button"
              onClick={conversacion.alternarMicrofono}
              aria-pressed={micSilenciado}
              className={`rounded-full border px-4 py-2.5 text-xs transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 ${
                micSilenciado
                  ? "border-rose-400/40 bg-rose-400/10 text-rose-200 hover:bg-rose-400/20"
                  : "border-white/10 bg-white/[0.04] text-slate-200 hover:bg-white/10 hover:text-white"
              }`}
            >
              {t(micSilenciado ? "talk.unmute" : "talk.mute")}
            </button>
          </div>
          <p id="ayuda-voz" aria-live="polite" className="text-xs text-slate-300 sm:text-sm">
            {textoAyuda}
          </p>
        </div>
      </main>

      <footer className="relative z-10 flex flex-col items-center gap-1.5 px-4 pb-6 text-center text-xs text-slate-400 sm:px-6">
        <div className="flex flex-wrap items-center justify-center gap-x-4 gap-y-1">
          <span className="inline-flex items-center gap-1.5">
            <span>{t("profile.label")}</span>
            {perfilId !== null && (
              <span className="font-mono text-slate-300" title={perfilId}>
                {perfilId.slice(0, 8)}
              </span>
            )}
          </span>
          <span
            data-testid="provider-summary"
            className="inline-flex max-w-full items-center gap-1.5 break-words"
          >
            <span>{t("provider.summaryLabel")}:</span>
            <span className="text-slate-300">
              {resumenProveedor} · {origenClave}
            </span>
          </span>
        </div>
      </footer>

      {avisosVisibles.length > 0 && (
        <section
          aria-label={t("notices.regionLabel")}
          aria-live="assertive"
          className="pointer-events-none fixed inset-x-0 top-4 z-50 flex flex-col items-center gap-2 px-4 sm:items-end sm:pr-6"
        >
          {avisosVisibles.map((aviso) => (
            <div
              key={aviso.id}
              role="alert"
              data-testid={`aviso-toast-${aviso.id}`}
              className="pointer-events-auto w-full max-w-sm rounded-2xl border border-amber-300/40 bg-slate-900/95 px-4 py-3 text-left shadow-xl backdrop-blur"
            >
              <p className="text-[10px] font-semibold uppercase tracking-[0.2em] text-amber-200">
                {t(
                  aviso.tipo === "recordatorio"
                    ? "notices.types.recordatorio"
                    : "notices.types.temporizador",
                )}
              </p>
              <p className="mt-1 text-sm text-slate-100">{aviso.texto}</p>
              <div className="mt-2 flex justify-end">
                <button
                  type="button"
                  onClick={() => cerrarAviso(aviso.id)}
                  aria-label={t("notices.dismissLabel", { texto: aviso.texto })}
                  className="rounded-full border border-white/10 px-3 py-1 text-xs text-slate-300 transition-colors hover:bg-white/10 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300"
                >
                  {t("notices.dismiss")}
                </button>
              </div>
            </div>
          ))}
        </section>
      )}

      {ajustesAbiertos && (
        <AjustesDialog defaults={defaults} onCerrar={() => setAjustesAbiertos(false)} />
      )}
      {panelAbierto && (
        <PanelMemoria
          key={perfilId ?? "sin-perfil"}
          perfilId={perfilId}
          conversacionActivaId={conversacion.conversacionId}
          revision={conversacion.revision}
          proveedor={defaults.clave_origen === "cliente" ? config : null}
          pestana={pestanaPanel}
          onCambiarPestana={setPestanaPanel}
          onSeleccionar={conversacion.seleccionarConversacion}
          onRestaurarPerfil={(id) => {
            adoptarIdiomaPerfilRef.current = true;
            conversacion.seleccionarConversacion(null);
            restaurarPerfil(id);
          }}
          onMemoriaBorrada={() => conversacion.seleccionarConversacion(null)}
          onCerrar={() => setPanelAbierto(false)}
        />
      )}
    </div>
  );
}
