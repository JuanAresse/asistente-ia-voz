import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import {
  borrarConversacion,
  listarConversaciones,
  type ConversacionResumen,
} from "../lib/conversaciones";

type Props = {
  perfilId: string | null;
  conversacionActivaId: string | null;
  revision: number;
  onSeleccionar: (id: string | null) => void;
  onCerrar: () => void;
};

export function PanelConversaciones({
  perfilId,
  conversacionActivaId,
  revision,
  onSeleccionar,
  onCerrar,
}: Props) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const [confirmandoId, setConfirmandoId] = useState<string | null>(null);

  const listaQuery = useQuery({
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

  const borrar = useMutation({
    mutationFn: (id: string) => {
      if (perfilId === null) {
        return Promise.reject(new Error("El Perfil aún no está inicializado"));
      }
      return borrarConversacion(perfilId, id);
    },
    onSuccess: (_datos, id) => {
      setConfirmandoId(null);
      if (id === conversacionActivaId) {
        onSeleccionar(null);
      }
      void queryClient.invalidateQueries({ queryKey: ["conversaciones", perfilId] });
      void queryClient.removeQueries({ queryKey: ["conversacion", perfilId, id] });
    },
  });

  const idioma = i18n.resolvedLanguage === "en" ? "en-US" : "es-ES";
  const formatoFecha = new Intl.DateTimeFormat(idioma, { dateStyle: "medium", timeStyle: "short" });

  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-slate-950/60 backdrop-blur-sm">
      <aside
        role="dialog"
        aria-modal="true"
        aria-labelledby="conversaciones-titulo"
        className="flex h-full w-full max-w-md flex-col border-l border-white/10 bg-[#0b1120] shadow-2xl"
      >
        <div className="flex items-center justify-between gap-4 border-b border-white/10 px-5 py-4">
          <h2 id="conversaciones-titulo" className="text-lg font-semibold tracking-tight">
            {t("conversations.title")}
          </h2>
          <button
            type="button"
            onClick={onCerrar}
            aria-label={t("common.close")}
            className="rounded-full border border-white/10 px-2.5 py-1 text-sm text-slate-400 transition-colors hover:bg-white/10 hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300"
          >
            ✕
          </button>
        </div>

        <div className="px-5 py-4">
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
        </div>

        <div className="flex-1 overflow-y-auto px-5 pb-6">
          {listaQuery.isLoading && (
            <p role="status" className="text-sm text-slate-400">
              {t("conversations.loading")}
            </p>
          )}
          {listaQuery.isError && (
            <p role="alert" className="text-sm text-rose-200">
              {t("conversations.error")}
            </p>
          )}
          {listaQuery.isSuccess && listaQuery.data.length === 0 && (
            <p className="text-sm text-slate-400">{t("conversations.empty")}</p>
          )}
          {listaQuery.isSuccess && listaQuery.data.length > 0 && (
            <ul className="space-y-2">
              {listaQuery.data.map((conversacion: ConversacionResumen) => {
                const activa = conversacion.id === conversacionActivaId;
                const confirmando = confirmandoId === conversacion.id;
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
                      <span className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
                        <span>{formatoFecha.format(new Date(conversacion.actualizada_en))}</span>
                        {activa && (
                          <span className="rounded-full bg-cyan-300/15 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-cyan-200">
                            {t("conversations.active")}
                          </span>
                        )}
                      </span>
                    </button>
                    <div className="mt-2 flex items-center justify-end gap-2">
                      {confirmando ? (
                        <>
                          <span className="mr-auto text-xs text-rose-200">
                            {t("conversations.confirmDelete")}
                          </span>
                          <button
                            type="button"
                            onClick={() => borrar.mutate(conversacion.id)}
                            disabled={borrar.isPending}
                            className="rounded-full bg-rose-400 px-3 py-1 text-xs font-semibold text-slate-950 transition hover:brightness-110 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-rose-300 disabled:opacity-50"
                          >
                            {t("conversations.confirm")}
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmandoId(null)}
                            className="rounded-full border border-white/10 px-3 py-1 text-xs text-slate-300 transition-colors hover:bg-white/10 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300"
                          >
                            {t("conversations.cancel")}
                          </button>
                        </>
                      ) : (
                        <button
                          type="button"
                          onClick={() => setConfirmandoId(conversacion.id)}
                          aria-label={t("conversations.deleteLabel", {
                            titulo: conversacion.titulo,
                          })}
                          className="rounded-full border border-white/10 px-3 py-1 text-xs text-slate-400 transition-colors hover:border-rose-400/40 hover:text-rose-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300"
                        >
                          {t("conversations.delete")}
                        </button>
                      )}
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </aside>
    </div>
  );
}
