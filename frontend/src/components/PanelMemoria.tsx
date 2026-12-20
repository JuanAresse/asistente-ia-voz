import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { useTranslation } from "react-i18next";

import { useDialogoAccesible } from "../hooks/useDialogoAccesible";
import { crearFormatoFecha } from "../lib/formato";
import {
  borrarConversacion as borrarConversacionApi,
  listarConversaciones,
  obtenerConversacion,
  type ConversacionResumen,
  type Turno,
} from "../lib/conversaciones";
import { descargarJson, nombreArchivoMemoria } from "../lib/descargas";
import { CLAVES_NOMBRE_HERRAMIENTA } from "../lib/herramientas";
import {
  actualizarRecuerdo,
  borrarMemoria,
  borrarRecuerdo,
  exportarMemoria,
  listarRecuerdos,
  type Recuerdo,
} from "../lib/memoria";
import { normalizarPerfilId } from "../lib/profile";
import type { ProveedorConfig } from "../lib/proveedor";
import { CAMPO, ETIQUETA } from "./estilos";
import { PanelAvisos } from "./PanelAvisos";
import { PanelListas } from "./PanelListas";
import { PanelNotas } from "./PanelNotas";

export type PestanaMemoria = "recuerdos" | "conversaciones" | "notas" | "listas" | "avisos";

type Props = {
  perfilId: string | null;
  conversacionActivaId: string | null;
  revision: number;
  proveedor: ProveedorConfig | null;
  pestana: PestanaMemoria;
  onCambiarPestana: (pestana: PestanaMemoria) => void;
  onSeleccionar: (id: string | null) => void;
  onRestaurarPerfil: (id: string) => void;
  onMemoriaBorrada: () => void;
  onCerrar: () => void;
};

const CLAVES_ESTADO_TURNO: Record<string, string> = {
  completado: "turns.status.completado",
  interrumpido: "turns.status.interrumpido",
  fallido: "turns.status.fallido",
};

const ORDEN_PESTANAS: readonly PestanaMemoria[] = [
  "recuerdos",
  "conversaciones",
  "notas",
  "listas",
  "avisos",
];

const ID_PESTANA: Record<PestanaMemoria, string> = {
  recuerdos: "tab-recuerdos",
  conversaciones: "tab-conversaciones",
  notas: "tab-notas",
  listas: "tab-listas",
  avisos: "tab-avisos",
};

async function copiarAlPortapapeles(texto: string): Promise<void> {
  if (navigator.clipboard?.writeText !== undefined) {
    await navigator.clipboard.writeText(texto);
    return;
  }
  const area = document.createElement("textarea");
  area.value = texto;
  area.setAttribute("readonly", "");
  area.style.position = "fixed";
  area.style.opacity = "0";
  document.body.appendChild(area);
  area.select();
  const copiado = typeof document.execCommand === "function" && document.execCommand("copy");
  area.remove();
  if (!copiado) {
    throw new Error("No se pudo copiar");
  }
}

const BOTON_PELIGRO =
  "rounded-full bg-rose-400 px-3 py-1 text-xs font-semibold text-slate-950 transition hover:brightness-110 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-rose-300 disabled:opacity-50";

const BOTON_SECUNDARIO_PEQUENO =
  "rounded-full border border-white/10 px-3 py-1 text-xs text-slate-300 transition-colors hover:bg-white/10 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 disabled:opacity-50";

function TarjetaTurno({ turno, indice }: { turno: Turno; indice: number }) {
  const { t, i18n } = useTranslation();
  const formatoFecha = crearFormatoFecha(i18n.resolvedLanguage);
  const claveEstado = CLAVES_ESTADO_TURNO[turno.estado];
  const fuentesTurno = turno.herramientas.flatMap((herramienta) => herramienta.fuentes ?? []);

  return (
    <li className="rounded-xl border border-white/10 bg-white/[0.02] p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
          {t("turns.label", { orden: turno.orden })}
        </p>
        <span
          data-testid={`turno-estado-${indice}`}
          className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${
            turno.estado === "completado"
              ? "bg-emerald-300/15 text-emerald-200"
              : turno.estado === "interrumpido"
                ? "bg-amber-300/15 text-amber-200"
                : "bg-rose-300/15 text-rose-200"
          }`}
        >
          {claveEstado !== undefined ? t(claveEstado) : turno.estado}
        </span>
      </div>
      <p className="mt-1 text-[11px] text-slate-400">
        <time dateTime={turno.creado_en}>{formatoFecha.format(new Date(turno.creado_en))}</time>
      </p>
      {turno.texto_usuario !== "" && (
        <div className="mt-2">
          <p className="text-[10px] font-semibold uppercase tracking-[0.2em] text-slate-400">
            {t("transcript.you")}
          </p>
          <p className="mt-0.5 text-sm text-slate-200">{turno.texto_usuario}</p>
        </div>
      )}
      {turno.texto_asistente !== "" && (
        <div className="mt-2">
          <p className="text-[10px] font-semibold uppercase tracking-[0.2em] text-cyan-200/70">
            {t("transcript.vox")}
          </p>
          <p className="mt-0.5 text-sm text-cyan-50">{turno.texto_asistente}</p>
        </div>
      )}
      <div className="mt-2">
        {turno.herramientas.length > 0 ? (
          <>
            <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              {t("turns.toolsLabel")}
            </p>
            <ul
              aria-label={t("turns.toolsLabel")}
              className="mt-1 flex flex-wrap items-center gap-1.5"
            >
              {turno.herramientas.map((herramienta, indiceHerramienta) => {
                const claveNombre = CLAVES_NOMBRE_HERRAMIENTA[herramienta.nombre];
                const nombre =
                  claveNombre !== undefined ? t(claveNombre) : herramienta.nombre;
                return (
                  <li
                    key={`${herramienta.nombre}-${indiceHerramienta}`}
                    className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] ${
                      herramienta.ok
                        ? "border-emerald-300/25 bg-emerald-300/10 text-emerald-100"
                        : "border-rose-400/30 bg-rose-400/10 text-rose-200"
                    }`}
                  >
                    <span>{nombre}</span>
                    <span className="text-slate-400">
                      {t(herramienta.ok ? "tools.status.ok" : "tools.status.error")}
                    </span>
                  </li>
                );
              })}
            </ul>
          </>
        ) : (
          <p className="text-[11px] text-slate-400">{t("turns.noTools")}</p>
        )}
      </div>
      {fuentesTurno.length > 0 && (
        <div className="mt-2">
          <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
            {t("turns.sourcesLabel")}
          </p>
          <ul aria-label={t("turns.sourcesLabel")} className="mt-1 space-y-1">
            {fuentesTurno.map((fuente) => (
              <li key={fuente.url} className="text-xs">
                <a
                  href={fuente.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-cyan-300 underline decoration-cyan-300/40 underline-offset-2 hover:text-cyan-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300"
                >
                  {fuente.titulo}
                </a>
                <span className="ml-2 break-all text-[11px] text-slate-400">{fuente.url}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </li>
  );
}

export function PanelMemoria({
  perfilId,
  conversacionActivaId,
  revision,
  proveedor,
  pestana,
  onCambiarPestana,
  onSeleccionar,
  onRestaurarPerfil,
  onMemoriaBorrada,
  onCerrar,
}: Props) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const [copiado, setCopiado] = useState(false);
  const [errorCopiar, setErrorCopiar] = useState(false);
  const [perfilInput, setPerfilInput] = useState("");
  const [perfilInvalido, setPerfilInvalido] = useState(false);
  const [editandoId, setEditandoId] = useState<string | null>(null);
  const [contenidoEditado, setContenidoEditado] = useState("");
  const [confirmandoRecuerdoId, setConfirmandoRecuerdoId] = useState<string | null>(null);
  const [confirmandoBorrarTodo, setConfirmandoBorrarTodo] = useState(false);
  const [expandidaId, setExpandidaId] = useState<string | null>(null);
  const [confirmandoConversacionId, setConfirmandoConversacionId] = useState<string | null>(null);

  const recuerdosQuery = useQuery({
    queryKey: ["memorias", perfilId, revision],
    queryFn: ({ signal }) => {
      if (perfilId === null) {
        return Promise.reject(new Error("El Perfil aún no está inicializado"));
      }
      return listarRecuerdos(perfilId, signal);
    },
    enabled: perfilId !== null,
    retry: 1,
    refetchInterval: 2000,
  });

  const conversacionesQuery = useQuery({
    queryKey: ["conversaciones", perfilId, revision],
    queryFn: ({ signal }) => {
      if (perfilId === null) {
        return Promise.reject(new Error("El Perfil aún no está inicializado"));
      }
      return listarConversaciones(perfilId, signal);
    },
    enabled: perfilId !== null,
    retry: 1,
  });

  const detalleQuery = useQuery({
    queryKey: ["conversacion", perfilId, expandidaId, revision],
    queryFn: ({ signal }) => {
      if (perfilId === null || expandidaId === null) {
        return Promise.reject(new Error("No hay Conversación seleccionada"));
      }
      return obtenerConversacion(perfilId, expandidaId, signal);
    },
    enabled: perfilId !== null && expandidaId !== null,
    retry: 1,
  });

  const editarRecuerdo = useMutation({
    mutationFn: ({ id, contenido }: { id: string; contenido: string }) => {
      if (perfilId === null) {
        return Promise.reject(new Error("El Perfil aún no está inicializado"));
      }
      return actualizarRecuerdo(perfilId, id, contenido, proveedor);
    },
    onSuccess: () => {
      setEditandoId(null);
      setContenidoEditado("");
      void queryClient.invalidateQueries({ queryKey: ["memorias", perfilId] });
    },
  });

  const eliminarRecuerdo = useMutation({
    mutationFn: (id: string) => {
      if (perfilId === null) {
        return Promise.reject(new Error("El Perfil aún no está inicializado"));
      }
      return borrarRecuerdo(perfilId, id);
    },
    onSuccess: () => {
      setConfirmandoRecuerdoId(null);
      void queryClient.invalidateQueries({ queryKey: ["memorias", perfilId] });
    },
  });

  const eliminarMemoria = useMutation({
    mutationFn: () => {
      if (perfilId === null) {
        return Promise.reject(new Error("El Perfil aún no está inicializado"));
      }
      return borrarMemoria(perfilId);
    },
    onSuccess: () => {
      setConfirmandoBorrarTodo(false);
      setExpandidaId(null);
      setEditandoId(null);
      void queryClient.invalidateQueries({ queryKey: ["memorias", perfilId] });
      void queryClient.invalidateQueries({ queryKey: ["conversaciones", perfilId] });
      void queryClient.invalidateQueries({ queryKey: ["conversacion", perfilId] });
      void queryClient.invalidateQueries({ queryKey: ["notas", perfilId] });
      void queryClient.invalidateQueries({ queryKey: ["listas", perfilId] });
      void queryClient.invalidateQueries({ queryKey: ["avisos", perfilId] });
      onMemoriaBorrada();
    },
  });

  const exportar = useMutation({
    mutationFn: async () => {
      if (perfilId === null) {
        throw new Error("El Perfil aún no está inicializado");
      }
      const datos = await exportarMemoria(perfilId);
      descargarJson(nombreArchivoMemoria(perfilId), datos);
    },
  });

  const eliminarConversacion = useMutation({
    mutationFn: (id: string) => {
      if (perfilId === null) {
        return Promise.reject(new Error("El Perfil aún no está inicializado"));
      }
      return borrarConversacionApi(perfilId, id);
    },
    onSuccess: (_datos, id) => {
      setConfirmandoConversacionId(null);
      if (id === expandidaId) {
        setExpandidaId(null);
      }
      if (id === conversacionActivaId) {
        onSeleccionar(null);
      }
      void queryClient.invalidateQueries({ queryKey: ["conversaciones", perfilId] });
      void queryClient.removeQueries({ queryKey: ["conversacion", perfilId, id] });
    },
  });

  const actualizarPanel = () => {
    if (perfilId === null) {
      return;
    }
    void queryClient.invalidateQueries({ queryKey: ["memorias", perfilId] });
    void queryClient.invalidateQueries({ queryKey: ["conversaciones", perfilId] });
    void queryClient.invalidateQueries({ queryKey: ["conversacion", perfilId] });
    void queryClient.invalidateQueries({ queryKey: ["notas", perfilId] });
    void queryClient.invalidateQueries({ queryKey: ["listas", perfilId] });
    void queryClient.invalidateQueries({ queryKey: ["avisos", perfilId] });
  };

  const copiarPerfil = async () => {
    if (perfilId === null) {
      return;
    }
    try {
      await copiarAlPortapapeles(perfilId);
      setCopiado(true);
      setErrorCopiar(false);
    } catch {
      setCopiado(false);
      setErrorCopiar(true);
    }
  };

  const restaurarPerfil = (evento: FormEvent<HTMLFormElement>) => {
    evento.preventDefault();
    const normalizado = normalizarPerfilId(perfilInput);
    if (normalizado === null) {
      setPerfilInvalido(true);
      return;
    }
    setPerfilInvalido(false);
    setPerfilInput("");
    setCopiado(false);
    onRestaurarPerfil(normalizado);
  };

  const formatoFecha = crearFormatoFecha(i18n.resolvedLanguage);
  const dialogoRef = useRef<HTMLElement>(null);
  useDialogoAccesible(dialogoRef, onCerrar);

  const moverPestana = (evento: KeyboardEvent<HTMLButtonElement>, actual: PestanaMemoria) => {
    const indice = ORDEN_PESTANAS.indexOf(actual);
    let destino: PestanaMemoria | null = null;
    if (evento.key === "ArrowRight") {
      destino = ORDEN_PESTANAS[(indice + 1) % ORDEN_PESTANAS.length] ?? null;
    } else if (evento.key === "ArrowLeft") {
      destino =
        ORDEN_PESTANAS[(indice - 1 + ORDEN_PESTANAS.length) % ORDEN_PESTANAS.length] ?? null;
    } else if (evento.key === "Home") {
      destino = ORDEN_PESTANAS[0] ?? null;
    } else if (evento.key === "End") {
      destino = ORDEN_PESTANAS[ORDEN_PESTANAS.length - 1] ?? null;
    }
    if (destino === null) {
      return;
    }
    evento.preventDefault();
    onCambiarPestana(destino);
    document.getElementById(ID_PESTANA[destino])?.focus();
  };

  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-slate-950/60 backdrop-blur-sm">
      <aside
        ref={dialogoRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="memoria-titulo"
        tabIndex={-1}
        className="flex h-full w-full max-w-xl flex-col border-l border-white/10 bg-[#0b1120] shadow-2xl"
      >
        <div className="flex items-center justify-between gap-3 border-b border-white/10 px-5 py-4">
          <h2 id="memoria-titulo" className="text-lg font-semibold tracking-tight">
            {t("memory.panelTitle")}
          </h2>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={actualizarPanel}
              className={BOTON_SECUNDARIO_PEQUENO}
            >
              {t("memory.refresh")}
            </button>
            <button
              type="button"
              onClick={onCerrar}
              aria-label={t("common.close")}
              className="rounded-full border border-white/10 px-2.5 py-1 text-sm text-slate-300 transition-colors hover:bg-white/10 hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300"
            >
              <span aria-hidden="true">✕</span>
            </button>
          </div>
        </div>

        <section
          aria-labelledby="perfil-panel-titulo"
          className="border-b border-white/10 px-5 py-4"
        >
          <h3
            id="perfil-panel-titulo"
            className="text-xs font-semibold uppercase tracking-wider text-slate-400"
          >
            {t("memory.profile.title")}
          </h3>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <span className="text-xs text-slate-400">{t("memory.profile.idLabel")}:</span>
            <code
              data-testid="profile-id"
              className="break-all rounded-lg border border-white/10 bg-slate-950/50 px-2 py-1 font-mono text-[11px] text-slate-300"
            >
              {perfilId ?? "—"}
            </code>
            <button
              type="button"
              onClick={() => void copiarPerfil()}
              disabled={perfilId === null}
              aria-label={t("memory.profile.copyLabel")}
              className={BOTON_SECUNDARIO_PEQUENO}
            >
              {copiado ? t("memory.profile.copied") : t("memory.profile.copy")}
            </button>
            <span role="status" aria-live="polite" className="text-xs text-emerald-300">
              {copiado ? t("memory.profile.copied") : ""}
            </span>
          </div>
          {errorCopiar && (
            <p role="alert" className="mt-2 text-xs text-rose-200">
              {t("memory.profile.copyError")}
            </p>
          )}
          <form onSubmit={restaurarPerfil} className="mt-3">
            <label htmlFor="restaurar-perfil" className={ETIQUETA}>
              {t("memory.profile.restoreLabel")}
            </label>
            <div className="flex gap-2">
              <input
                id="restaurar-perfil"
                type="text"
                value={perfilInput}
                onChange={(evento) => {
                  setPerfilInput(evento.target.value);
                  setPerfilInvalido(false);
                }}
                placeholder={t("memory.profile.restorePlaceholder")}
                aria-describedby="restaurar-perfil-ayuda"
                autoComplete="off"
                spellCheck={false}
                className={`${CAMPO} min-w-0 flex-1`}
              />
              <button type="submit" className={`${BOTON_SECUNDARIO_PEQUENO} shrink-0`}>
                {t("memory.profile.restore")}
              </button>
            </div>
            <p id="restaurar-perfil-ayuda" className="mt-1.5 text-xs text-slate-400">
              {t("memory.profile.restoreHint")}
            </p>
            {perfilInvalido && (
              <p role="alert" className="mt-1.5 text-xs text-rose-200">
                {t("memory.profile.invalid")}
              </p>
            )}
          </form>
        </section>

        <div
          role="tablist"
          aria-label={t("memory.tabsLabel")}
          className="flex flex-wrap gap-1 border-b border-white/10 px-5 pt-3"
        >
          <button
            type="button"
            role="tab"
            id="tab-recuerdos"
            aria-selected={pestana === "recuerdos"}
            aria-controls="panel-recuerdos"
            onClick={() => onCambiarPestana("recuerdos")}
            onKeyDown={(evento) => moverPestana(evento, "recuerdos")}
            className={`rounded-t-lg px-4 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 ${
              pestana === "recuerdos"
                ? "border-b-2 border-cyan-300 text-cyan-100"
                : "text-slate-400 hover:text-slate-100"
            }`}
          >
            {t("memory.tabs.memories")}
          </button>
          <button
            type="button"
            role="tab"
            id="tab-conversaciones"
            aria-selected={pestana === "conversaciones"}
            aria-controls="panel-conversaciones"
            onClick={() => onCambiarPestana("conversaciones")}
            onKeyDown={(evento) => moverPestana(evento, "conversaciones")}
            className={`rounded-t-lg px-4 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 ${
              pestana === "conversaciones"
                ? "border-b-2 border-cyan-300 text-cyan-100"
                : "text-slate-400 hover:text-slate-100"
            }`}
          >
            {t("memory.tabs.conversations")}
          </button>
          <button
            type="button"
            role="tab"
            id="tab-notas"
            aria-selected={pestana === "notas"}
            aria-controls="panel-notas"
            onClick={() => onCambiarPestana("notas")}
            onKeyDown={(evento) => moverPestana(evento, "notas")}
            className={`rounded-t-lg px-4 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 ${
              pestana === "notas"
                ? "border-b-2 border-cyan-300 text-cyan-100"
                : "text-slate-400 hover:text-slate-100"
            }`}
          >
            {t("memory.tabs.notes")}
          </button>
          <button
            type="button"
            role="tab"
            id="tab-listas"
            aria-selected={pestana === "listas"}
            aria-controls="panel-listas"
            onClick={() => onCambiarPestana("listas")}
            onKeyDown={(evento) => moverPestana(evento, "listas")}
            className={`rounded-t-lg px-4 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 ${
              pestana === "listas"
                ? "border-b-2 border-cyan-300 text-cyan-100"
                : "text-slate-400 hover:text-slate-100"
            }`}
          >
            {t("memory.tabs.lists")}
          </button>
          <button
            type="button"
            role="tab"
            id="tab-avisos"
            aria-selected={pestana === "avisos"}
            aria-controls="panel-avisos"
            onClick={() => onCambiarPestana("avisos")}
            onKeyDown={(evento) => moverPestana(evento, "avisos")}
            className={`rounded-t-lg px-4 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 ${
              pestana === "avisos"
                ? "border-b-2 border-cyan-300 text-cyan-100"
                : "text-slate-400 hover:text-slate-100"
            }`}
          >
            {t("memory.tabs.notices")}
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-5 py-4">
          {pestana === "avisos" && (
            <div
              role="tabpanel"
              id="panel-avisos"
              aria-labelledby="tab-avisos"
              className="space-y-4"
            >
              <PanelAvisos perfilId={perfilId} revision={revision} />
            </div>
          )}
          {pestana === "notas" && (
            <div
              role="tabpanel"
              id="panel-notas"
              aria-labelledby="tab-notas"
              className="space-y-4"
            >
              <PanelNotas perfilId={perfilId} revision={revision} />
            </div>
          )}
          {pestana === "listas" && (
            <div
              role="tabpanel"
              id="panel-listas"
              aria-labelledby="tab-listas"
              className="space-y-4"
            >
              <PanelListas perfilId={perfilId} revision={revision} />
            </div>
          )}
          {pestana === "recuerdos" ? (
            <div
              role="tabpanel"
              id="panel-recuerdos"
              aria-labelledby="tab-recuerdos"
              className="space-y-4"
            >
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => exportar.mutate()}
                  disabled={perfilId === null || exportar.isPending}
                  className={BOTON_SECUNDARIO_PEQUENO}
                >
                  {t("memory.export")}
                </button>
                <button
                  type="button"
                  onClick={() => setConfirmandoBorrarTodo(true)}
                  disabled={perfilId === null || eliminarMemoria.isPending}
                  className="rounded-full border border-rose-400/40 px-3 py-1 text-xs text-rose-200 transition-colors hover:bg-rose-400/15 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-rose-300 disabled:opacity-50"
                >
                  {t("memory.deleteAll")}
                </button>
              </div>

              {exportar.isError && (
                <p role="alert" className="text-xs text-rose-200">
                  {t("memory.exportError")}
                </p>
              )}

              {confirmandoBorrarTodo && (
                <div
                  role="alertdialog"
                  aria-labelledby="borrar-todo-titulo"
                  aria-describedby="borrar-todo-detalle"
                  className="rounded-2xl border border-rose-400/30 bg-rose-400/10 p-4"
                >
                  <p id="borrar-todo-titulo" className="text-sm font-semibold text-rose-100">
                    {t("memory.deleteAllConfirm")}
                  </p>
                  <p id="borrar-todo-detalle" className="mt-1 text-xs text-rose-200/90">
                    {t("memory.deleteAllDetail")}
                  </p>
                  {eliminarMemoria.isError && (
                    <p role="alert" className="mt-2 text-xs text-rose-200">
                      {t("memory.deleteAllError")}
                    </p>
                  )}
                  <div className="mt-3 flex flex-wrap items-center justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => setConfirmandoBorrarTodo(false)}
                      className={BOTON_SECUNDARIO_PEQUENO}
                    >
                      {t("memory.cancel")}
                    </button>
                    <button
                      type="button"
                      onClick={() => eliminarMemoria.mutate()}
                      disabled={eliminarMemoria.isPending}
                      className={BOTON_PELIGRO}
                    >
                      {t("memory.deleteAllConfirmButton")}
                    </button>
                  </div>
                </div>
              )}

              {recuerdosQuery.isLoading && (
                <p role="status" className="text-sm text-slate-400">
                  {t("memory.loading")}
                </p>
              )}
              {recuerdosQuery.isError && (
                <p role="alert" className="text-sm text-rose-200">
                  {t("memory.loadError")}
                </p>
              )}
              {recuerdosQuery.isSuccess && recuerdosQuery.data.length === 0 && (
                <p className="text-sm text-slate-400">{t("memory.empty")}</p>
              )}
              {recuerdosQuery.isSuccess && recuerdosQuery.data.length > 0 && (
                <ul aria-label={t("memory.memoriesListLabel")} className="space-y-3">
                  {recuerdosQuery.data.map((recuerdo: Recuerdo) => {
                    const editando = editandoId === recuerdo.id;
                    const confirmando = confirmandoRecuerdoId === recuerdo.id;
                    return (
                      <li
                        key={recuerdo.id}
                        data-testid={`recuerdo-${recuerdo.id}`}
                        className="rounded-2xl border border-white/10 bg-white/[0.03] p-3"
                      >
                        {editando ? (
                          <form
                            onSubmit={(evento) => {
                              evento.preventDefault();
                              const limpio = contenidoEditado.trim();
                              if (limpio === "") {
                                return;
                              }
                              editarRecuerdo.mutate({ id: recuerdo.id, contenido: limpio });
                            }}
                            className="space-y-2"
                          >
                            <label
                              htmlFor={`editar-recuerdo-${recuerdo.id}`}
                              className="sr-only"
                            >
                              {t("memory.editInputLabel")}
                            </label>
                            <textarea
                              id={`editar-recuerdo-${recuerdo.id}`}
                              value={contenidoEditado}
                              onChange={(evento) => setContenidoEditado(evento.target.value)}
                              rows={2}
                              className={CAMPO}
                            />
                            {editarRecuerdo.isError && (
                              <p role="alert" className="text-xs text-rose-200">
                                {t("memory.updateError")}
                              </p>
                            )}
                            <div className="flex items-center justify-end gap-2">
                              <button
                                type="button"
                                onClick={() => {
                                  setEditandoId(null);
                                  setContenidoEditado("");
                                }}
                                className={BOTON_SECUNDARIO_PEQUENO}
                              >
                                {t("memory.cancel")}
                              </button>
                              <button
                                type="submit"
                                disabled={editarRecuerdo.isPending || contenidoEditado.trim() === ""}
                                className={BOTON_PELIGRO}
                              >
                                {editarRecuerdo.isPending
                                  ? t("memory.saving")
                                  : t("memory.save")}
                              </button>
                            </div>
                          </form>
                        ) : (
                          <>
                            <div className="flex items-start justify-between gap-3">
                              <p className="text-sm text-slate-100">{recuerdo.contenido}</p>
                              {recuerdo.critico && (
                                <span className="shrink-0 rounded-full bg-amber-300/15 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-amber-200">
                                  {t("memory.critical")}
                                </span>
                              )}
                            </div>
                            <p className="mt-1 text-[11px] text-slate-400">
                              <time dateTime={recuerdo.actualizado_en}>
                                {formatoFecha.format(new Date(recuerdo.actualizado_en))}
                              </time>
                            </p>
                            <div className="mt-2 flex flex-wrap items-center justify-end gap-2">
                              {confirmando ? (
                                <>
                                  <span className="mr-auto text-xs text-rose-200">
                                    {t("memory.confirmDelete")}
                                  </span>
                                  <button
                                    type="button"
                                    onClick={() => eliminarRecuerdo.mutate(recuerdo.id)}
                                    disabled={eliminarRecuerdo.isPending}
                                    className={BOTON_PELIGRO}
                                  >
                                    {t("memory.confirm")}
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => setConfirmandoRecuerdoId(null)}
                                    className={BOTON_SECUNDARIO_PEQUENO}
                                  >
                                    {t("memory.cancel")}
                                  </button>
                                </>
                              ) : (
                                <>
                                  <button
                                    type="button"
                                    onClick={() => {
                                      setEditandoId(recuerdo.id);
                                      setContenidoEditado(recuerdo.contenido);
                                      editarRecuerdo.reset();
                                    }}
                                    aria-label={t("memory.editLabel", {
                                      contenido: recuerdo.contenido,
                                    })}
                                    className={BOTON_SECUNDARIO_PEQUENO}
                                  >
                                    {t("memory.edit")}
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => {
                                      setConfirmandoRecuerdoId(recuerdo.id);
                                      eliminarRecuerdo.reset();
                                    }}
                                    aria-label={t("memory.deleteLabel", {
                                      contenido: recuerdo.contenido,
                                    })}
                                    className="rounded-full border border-white/10 px-3 py-1 text-xs text-slate-400 transition-colors hover:border-rose-400/40 hover:text-rose-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300"
                                  >
                                    {t("memory.delete")}
                                  </button>
                                </>
                              )}
                            </div>
                          </>
                        )}
                        {!editando && eliminarRecuerdo.isError && confirmando && (
                          <p role="alert" className="mt-2 text-xs text-rose-200">
                            {t("memory.deleteError")}
                          </p>
                        )}
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>
          ) : pestana === "conversaciones" ? (
            <div
              role="tabpanel"
              id="panel-conversaciones"
              aria-labelledby="tab-conversaciones"
              className="space-y-4"
            >
              <button
                type="button"
                onClick={() => {
                  onSeleccionar(null);
                  onCerrar();
                }}
                className="w-full rounded-xl bg-gradient-to-r from-cyan-300 to-indigo-400 px-4 py-2.5 text-sm font-semibold text-slate-950 shadow-[0_0_30px_-8px_rgba(34,211,238,0.8)] transition hover:brightness-110 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300"
              >
                {t("conversations.new")}
              </button>

              {conversacionesQuery.isLoading && (
                <p role="status" className="text-sm text-slate-400">
                  {t("conversations.loading")}
                </p>
              )}
              {conversacionesQuery.isError && (
                <p role="alert" className="text-sm text-rose-200">
                  {t("conversations.error")}
                </p>
              )}
              {conversacionesQuery.isSuccess && conversacionesQuery.data.length === 0 && (
                <p className="text-sm text-slate-400">{t("conversations.empty")}</p>
              )}
              {conversacionesQuery.isSuccess && conversacionesQuery.data.length > 0 && (
                <ul className="space-y-2">
                  {conversacionesQuery.data.map((conversacion: ConversacionResumen) => {
                    const activa = conversacion.id === conversacionActivaId;
                    const confirmando = confirmandoConversacionId === conversacion.id;
                    const expandida = expandidaId === conversacion.id;
                    return (
                      <li
                        key={conversacion.id}
                        className={`rounded-2xl border p-3 ${
                          activa
                            ? "border-cyan-300/40 bg-cyan-300/[0.07]"
                            : "border-white/10 bg-white/[0.03]"
                        }`}
                      >
                        <button
                          type="button"
                          onClick={() => {
                            onSeleccionar(conversacion.id);
                            onCerrar();
                          }}
                          aria-current={activa ? "true" : undefined}
                          className="block w-full text-left focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300"
                        >
                          <span className="block text-sm font-medium text-slate-100">
                            {conversacion.titulo}
                          </span>
                          <span className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
                            <span>
                              {formatoFecha.format(new Date(conversacion.actualizada_en))}
                            </span>
                            {activa && (
                              <span className="rounded-full bg-cyan-300/15 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-cyan-200">
                                {t("conversations.active")}
                              </span>
                            )}
                          </span>
                        </button>
                        <div className="mt-2 flex flex-wrap items-center justify-end gap-2">
                          <button
                            type="button"
                            onClick={() => setExpandidaId(expandida ? null : conversacion.id)}
                            aria-expanded={expandida}
                            aria-controls={`turnos-${conversacion.id}`}
                            className={`${BOTON_SECUNDARIO_PEQUENO} mr-auto`}
                          >
                            {t(
                              expandida ? "conversations.hideTurns" : "conversations.viewTurns",
                            )}
                          </button>
                          {confirmando ? (
                            <>
                              <span className="mr-auto text-xs text-rose-200">
                                {t("conversations.confirmDelete")}
                              </span>
                              <button
                                type="button"
                                onClick={() => eliminarConversacion.mutate(conversacion.id)}
                                disabled={eliminarConversacion.isPending}
                                className={BOTON_PELIGRO}
                              >
                                {t("conversations.confirm")}
                              </button>
                              <button
                                type="button"
                                onClick={() => setConfirmandoConversacionId(null)}
                                className={BOTON_SECUNDARIO_PEQUENO}
                              >
                                {t("conversations.cancel")}
                              </button>
                            </>
                          ) : (
                            <button
                              type="button"
                              onClick={() => {
                                setConfirmandoConversacionId(conversacion.id);
                                eliminarConversacion.reset();
                              }}
                              aria-label={t("conversations.deleteLabel", {
                                titulo: conversacion.titulo,
                              })}
                              className="rounded-full border border-white/10 px-3 py-1 text-xs text-slate-400 transition-colors hover:border-rose-400/40 hover:text-rose-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300"
                            >
                              {t("conversations.delete")}
                            </button>
                          )}
                        </div>
                        {eliminarConversacion.isError && confirmando && (
                          <p role="alert" className="mt-2 text-xs text-rose-200">
                            {t("conversations.deleteError")}
                          </p>
                        )}
                        {expandida && (
                          <div
                            id={`turnos-${conversacion.id}`}
                            className="mt-3 border-t border-white/10 pt-3"
                          >
                            {detalleQuery.isLoading && (
                              <p role="status" className="text-xs text-slate-400">
                                {t("turns.loading")}
                              </p>
                            )}
                            {detalleQuery.isError && (
                              <p role="alert" className="text-xs text-rose-200">
                                {t("turns.error")}
                              </p>
                            )}
                            {detalleQuery.isSuccess && detalleQuery.data.turnos.length === 0 && (
                              <p className="text-xs text-slate-400">{t("turns.empty")}</p>
                            )}
                            {detalleQuery.isSuccess && detalleQuery.data.turnos.length > 0 && (
                              <ul
                                aria-label={t("turns.listLabel", {
                                  titulo: conversacion.titulo,
                                })}
                                className="space-y-2"
                              >
                                {detalleQuery.data.turnos.map((turno, indice) => (
                                  <TarjetaTurno
                                    key={turno.id}
                                    turno={turno}
                                    indice={indice}
                                  />
                                ))}
                              </ul>
                            )}
                          </div>
                        )}
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>
          ) : null}
        </div>
      </aside>
    </div>
  );
}
