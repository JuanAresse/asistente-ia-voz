import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { ApiError } from "../lib/api";
import {
  cancelarAviso,
  crearAviso,
  listarAvisos,
  type Aviso,
  type TipoAviso,
} from "../lib/avisos";
import { CAMPO, ETIQUETA } from "./estilos";

const BOTON_ACCION =
  "rounded-full bg-cyan-300 px-3 py-1 text-xs font-semibold text-slate-950 transition hover:brightness-110 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 disabled:opacity-50";

const BOTON_SECUNDARIO_PEQUENO =
  "rounded-full border border-white/10 px-3 py-1 text-xs text-slate-300 transition-colors hover:bg-white/10 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 disabled:opacity-50";

type Props = {
  perfilId: string | null;
  revision: number;
};

function esFechaPasada(error: unknown): boolean {
  return error instanceof ApiError && error.code === "fecha_pasada";
}

export function PanelAvisos({ perfilId, revision }: Props) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const [tipo, setTipo] = useState<TipoAviso>("recordatorio");
  const [texto, setTexto] = useState("");
  const [fechaLocal, setFechaLocal] = useState("");

  const avisosQuery = useQuery({
    queryKey: ["avisos", perfilId, revision],
    queryFn: ({ signal }) => {
      if (perfilId === null) {
        return Promise.reject(new Error("El Perfil aún no está inicializado"));
      }
      return listarAvisos(perfilId, signal);
    },
    enabled: perfilId !== null,
    retry: 1,
    refetchInterval: 2000,
  });

  const crear = useMutation({
    mutationFn: (datos: { tipo: TipoAviso; texto: string; dueAt: string }) => {
      if (perfilId === null) {
        return Promise.reject(new Error("El Perfil aún no está inicializado"));
      }
      return crearAviso(perfilId, datos);
    },
    onSuccess: () => {
      setTexto("");
      setFechaLocal("");
      void queryClient.invalidateQueries({ queryKey: ["avisos", perfilId] });
    },
  });

  const cancelar = useMutation({
    mutationFn: (avisoId: string) => {
      if (perfilId === null) {
        return Promise.reject(new Error("El Perfil aún no está inicializado"));
      }
      return cancelarAviso(perfilId, avisoId);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["avisos", perfilId] });
    },
  });

  const idioma = i18n.resolvedLanguage === "en" ? "en-US" : "es-ES";
  const formatoFecha = new Intl.DateTimeFormat(idioma, { dateStyle: "medium", timeStyle: "short" });
  const nombreTipo = (valor: TipoAviso): string =>
    t(valor === "recordatorio" ? "notices.types.recordatorio" : "notices.types.temporizador");
  const avisos = avisosQuery.data ?? [];
  const pendientes = avisos.filter((aviso) => aviso.estado === "pendiente");
  const entregados = avisos.filter((aviso) => aviso.estado === "entregado");

  const enviar = (evento: FormEvent<HTMLFormElement>) => {
    evento.preventDefault();
    const limpio = texto.trim();
    if (limpio === "" || fechaLocal === "") {
      return;
    }
    const fecha = new Date(fechaLocal);
    if (Number.isNaN(fecha.getTime())) {
      return;
    }
    crear.mutate({ tipo, texto: limpio, dueAt: fecha.toISOString() });
  };

  const tarjeta = (aviso: Aviso, entregado: boolean) => (
    <li
      key={aviso.id}
      data-testid={`aviso-${aviso.id}`}
      className="rounded-2xl border border-white/10 bg-white/[0.03] p-3"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <span className="rounded-full bg-amber-300/15 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-amber-200">
            {nombreTipo(aviso.tipo)}
          </span>
          <p className="mt-1.5 text-sm text-slate-100">{aviso.texto}</p>
        </div>
        <span
          className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${
            entregado
              ? "bg-emerald-300/15 text-emerald-200"
              : "bg-cyan-300/15 text-cyan-200"
          }`}
        >
          {t(entregado ? "memory.avises.statusDelivered" : "memory.avises.statusPending")}
        </span>
      </div>
      {entregado ? (
        aviso.entregado_en !== null && (
          <p className="mt-1 text-[11px] text-slate-500">
            <time dateTime={aviso.entregado_en}>
              {t("memory.avises.deliveredLabel", {
                fecha: formatoFecha.format(new Date(aviso.entregado_en)),
              })}
            </time>
          </p>
        )
      ) : (
        <>
          <p className="mt-1 text-[11px] text-slate-500">
            <time dateTime={aviso.due_at}>
              {t("memory.avises.dueLabelItem", {
                fecha: formatoFecha.format(new Date(aviso.due_at)),
              })}
            </time>
          </p>
          <div className="mt-2 flex justify-end">
            <button
              type="button"
              onClick={() => cancelar.mutate(aviso.id)}
              disabled={cancelar.isPending}
              aria-label={t("memory.avises.cancelLabel", {
                tipo: nombreTipo(aviso.tipo),
                texto: aviso.texto,
              })}
              className={BOTON_SECUNDARIO_PEQUENO}
            >
              {t("memory.avises.cancel")}
            </button>
          </div>
        </>
      )}
    </li>
  );

  return (
    <div className="space-y-4">
      <form
        onSubmit={enviar}
        className="space-y-3 rounded-2xl border border-white/10 bg-white/[0.03] p-3"
      >
        <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
          {t("memory.avises.formTitle")}
        </p>
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label htmlFor="nuevo-aviso-tipo" className={ETIQUETA}>
              {t("memory.avises.tipoLabel")}
            </label>
            <select
              id="nuevo-aviso-tipo"
              value={tipo}
              onChange={(evento) => setTipo(evento.target.value as TipoAviso)}
              className={CAMPO}
            >
              <option value="recordatorio">{t("notices.types.recordatorio")}</option>
              <option value="temporizador">{t("notices.types.temporizador")}</option>
            </select>
          </div>
          <div>
            <label htmlFor="nuevo-aviso-fecha" className={ETIQUETA}>
              {t("memory.avises.dueLabel")}
            </label>
            <input
              id="nuevo-aviso-fecha"
              type="datetime-local"
              value={fechaLocal}
              onChange={(evento) => setFechaLocal(evento.target.value)}
              className={CAMPO}
            />
          </div>
        </div>
        <div>
          <label htmlFor="nuevo-aviso-texto" className={ETIQUETA}>
            {t("memory.avises.textoLabel")}
          </label>
          <input
            id="nuevo-aviso-texto"
            type="text"
            value={texto}
            onChange={(evento) => setTexto(evento.target.value)}
            placeholder={t("memory.avises.textoPlaceholder")}
            maxLength={500}
            className={CAMPO}
          />
        </div>
        {crear.isError && (
          <p role="alert" className="text-xs text-rose-200">
            {esFechaPasada(crear.error)
              ? t("memory.avises.pastError")
              : t("memory.avises.createError")}
          </p>
        )}
        <div className="flex justify-end">
          <button
            type="submit"
            disabled={crear.isPending || texto.trim() === "" || fechaLocal === ""}
            className={BOTON_ACCION}
          >
            {crear.isPending ? t("memory.avises.creating") : t("memory.avises.create")}
          </button>
        </div>
      </form>

      {cancelar.isError && (
        <p role="alert" className="text-xs text-rose-200">
          {t("memory.avises.cancelError")}
        </p>
      )}

      {avisosQuery.isLoading && (
        <p role="status" className="text-sm text-slate-400">
          {t("memory.avises.loading")}
        </p>
      )}
      {avisosQuery.isError && (
        <p role="alert" className="text-sm text-rose-200">
          {t("memory.avises.loadError")}
        </p>
      )}
      {avisosQuery.isSuccess && (
        <div className="space-y-4">
          <section aria-labelledby="avisos-pendientes-titulo">
            <h4
              id="avisos-pendientes-titulo"
              className="text-xs font-semibold uppercase tracking-wider text-cyan-200/80"
            >
              {t("memory.avises.pendingTitle")}
            </h4>
            {pendientes.length === 0 ? (
              <p className="mt-1 text-sm text-slate-400">{t("memory.avises.emptyPending")}</p>
            ) : (
              <ul
                aria-label={t("memory.avises.pendingListLabel")}
                className="mt-2 space-y-3"
              >
                {pendientes.map((aviso) => tarjeta(aviso, false))}
              </ul>
            )}
          </section>
          <section aria-labelledby="avisos-entregados-titulo">
            <h4
              id="avisos-entregados-titulo"
              className="text-xs font-semibold uppercase tracking-wider text-emerald-200/80"
            >
              {t("memory.avises.deliveredTitle")}
            </h4>
            {entregados.length === 0 ? (
              <p className="mt-1 text-sm text-slate-400">{t("memory.avises.emptyDelivered")}</p>
            ) : (
              <ul
                aria-label={t("memory.avises.deliveredListLabel")}
                className="mt-2 space-y-3"
              >
                {entregados.map((aviso) => tarjeta(aviso, true))}
              </ul>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
