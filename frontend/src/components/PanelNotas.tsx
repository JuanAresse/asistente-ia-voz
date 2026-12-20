import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import {
  actualizarNota,
  borrarNota,
  crearNota,
  listarNotas,
  type Nota,
} from "../lib/notasListas";
import { CAMPO, ETIQUETA } from "./estilos";

const BOTON_ACCION =
  "rounded-full bg-cyan-300 px-3 py-1 text-xs font-semibold text-slate-950 transition hover:brightness-110 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 disabled:opacity-50";

const BOTON_PELIGRO =
  "rounded-full bg-rose-400 px-3 py-1 text-xs font-semibold text-slate-950 transition hover:brightness-110 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-rose-300 disabled:opacity-50";

const BOTON_SECUNDARIO_PEQUENO =
  "rounded-full border border-white/10 px-3 py-1 text-xs text-slate-300 transition-colors hover:bg-white/10 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 disabled:opacity-50";

type Props = {
  perfilId: string | null;
  revision: number;
};

export function PanelNotas({ perfilId, revision }: Props) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const [nuevaNota, setNuevaNota] = useState("");
  const [editandoId, setEditandoId] = useState<string | null>(null);
  const [contenidoEditado, setContenidoEditado] = useState("");
  const [confirmandoId, setConfirmandoId] = useState<string | null>(null);

  const notasQuery = useQuery({
    queryKey: ["notas", perfilId, revision],
    queryFn: ({ signal }) => {
      if (perfilId === null) {
        return Promise.reject(new Error("El Perfil aún no está inicializado"));
      }
      return listarNotas(perfilId, signal);
    },
    enabled: perfilId !== null,
    retry: 1,
    refetchInterval: 2000,
  });

  const anadirNota = useMutation({
    mutationFn: (contenido: string) => {
      if (perfilId === null) {
        return Promise.reject(new Error("El Perfil aún no está inicializado"));
      }
      return crearNota(perfilId, contenido);
    },
    onSuccess: () => {
      setNuevaNota("");
      void queryClient.invalidateQueries({ queryKey: ["notas", perfilId] });
    },
  });

  const editarNota = useMutation({
    mutationFn: ({ id, contenido }: { id: string; contenido: string }) => {
      if (perfilId === null) {
        return Promise.reject(new Error("El Perfil aún no está inicializado"));
      }
      return actualizarNota(perfilId, id, contenido);
    },
    onSuccess: () => {
      setEditandoId(null);
      setContenidoEditado("");
      void queryClient.invalidateQueries({ queryKey: ["notas", perfilId] });
    },
  });

  const eliminarNota = useMutation({
    mutationFn: (id: string) => {
      if (perfilId === null) {
        return Promise.reject(new Error("El Perfil aún no está inicializado"));
      }
      return borrarNota(perfilId, id);
    },
    onSuccess: () => {
      setConfirmandoId(null);
      void queryClient.invalidateQueries({ queryKey: ["notas", perfilId] });
    },
  });

  const idioma = i18n.resolvedLanguage === "en" ? "en-US" : "es-ES";
  const formatoFecha = new Intl.DateTimeFormat(idioma, { dateStyle: "medium", timeStyle: "short" });

  return (
    <div className="space-y-4">
      <form
        onSubmit={(evento) => {
          evento.preventDefault();
          const limpio = nuevaNota.trim();
          if (limpio === "") {
            return;
          }
          anadirNota.mutate(limpio);
        }}
        className="space-y-2 rounded-2xl border border-white/10 bg-white/[0.03] p-3"
      >
        <label htmlFor="nueva-nota" className={ETIQUETA}>
          {t("memory.notes.newLabel")}
        </label>
        <textarea
          id="nueva-nota"
          value={nuevaNota}
          onChange={(evento) => setNuevaNota(evento.target.value)}
          rows={2}
          placeholder={t("memory.notes.placeholder")}
          className={CAMPO}
        />
        {anadirNota.isError && (
          <p role="alert" className="text-xs text-rose-200">
            {t("memory.notes.createError")}
          </p>
        )}
        <div className="flex justify-end">
          <button
            type="submit"
            disabled={anadirNota.isPending || nuevaNota.trim() === ""}
            className={BOTON_ACCION}
          >
            {anadirNota.isPending ? t("memory.notes.adding") : t("memory.notes.add")}
          </button>
        </div>
      </form>

      {notasQuery.isLoading && (
        <p role="status" className="text-sm text-slate-400">
          {t("memory.notes.loading")}
        </p>
      )}
      {notasQuery.isError && (
        <p role="alert" className="text-sm text-rose-200">
          {t("memory.notes.loadError")}
        </p>
      )}
      {notasQuery.isSuccess && notasQuery.data.length === 0 && (
        <p className="text-sm text-slate-400">{t("memory.notes.empty")}</p>
      )}
      {notasQuery.isSuccess && notasQuery.data.length > 0 && (
        <ul aria-label={t("memory.notes.listLabel")} className="space-y-3">
          {notasQuery.data.map((nota: Nota) => {
            const editando = editandoId === nota.id;
            const confirmando = confirmandoId === nota.id;
            return (
              <li
                key={nota.id}
                data-testid={`nota-${nota.id}`}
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
                      editarNota.mutate({ id: nota.id, contenido: limpio });
                    }}
                    className="space-y-2"
                  >
                    <label htmlFor={`editar-nota-${nota.id}`} className="sr-only">
                      {t("memory.notes.editInputLabel")}
                    </label>
                    <textarea
                      id={`editar-nota-${nota.id}`}
                      value={contenidoEditado}
                      onChange={(evento) => setContenidoEditado(evento.target.value)}
                      rows={2}
                      className={CAMPO}
                    />
                    {editarNota.isError && (
                      <p role="alert" className="text-xs text-rose-200">
                        {t("memory.notes.updateError")}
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
                        {t("memory.notes.cancel")}
                      </button>
                      <button
                        type="submit"
                        disabled={editarNota.isPending || contenidoEditado.trim() === ""}
                        className={BOTON_ACCION}
                      >
                        {editarNota.isPending
                          ? t("memory.notes.saving")
                          : t("memory.notes.save")}
                      </button>
                    </div>
                  </form>
                ) : (
                  <>
                    <p className="text-sm text-slate-100">{nota.contenido}</p>
                    <p className="mt-1 text-[11px] text-slate-500">
                      <time dateTime={nota.actualizado_en}>
                        {formatoFecha.format(new Date(nota.actualizado_en))}
                      </time>
                    </p>
                    <div className="mt-2 flex flex-wrap items-center justify-end gap-2">
                      {confirmando ? (
                        <>
                          <span className="mr-auto text-xs text-rose-200">
                            {t("memory.notes.confirmDelete")}
                          </span>
                          <button
                            type="button"
                            onClick={() => eliminarNota.mutate(nota.id)}
                            disabled={eliminarNota.isPending}
                            className={BOTON_PELIGRO}
                          >
                            {t("memory.notes.confirm")}
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmandoId(null)}
                            className={BOTON_SECUNDARIO_PEQUENO}
                          >
                            {t("memory.notes.cancel")}
                          </button>
                        </>
                      ) : (
                        <>
                          <button
                            type="button"
                            onClick={() => {
                              setEditandoId(nota.id);
                              setContenidoEditado(nota.contenido);
                              editarNota.reset();
                            }}
                            aria-label={t("memory.notes.editLabel", {
                              contenido: nota.contenido,
                            })}
                            className={BOTON_SECUNDARIO_PEQUENO}
                          >
                            {t("memory.notes.edit")}
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setConfirmandoId(nota.id);
                              eliminarNota.reset();
                            }}
                            aria-label={t("memory.notes.deleteLabel", {
                              contenido: nota.contenido,
                            })}
                            className="rounded-full border border-white/10 px-3 py-1 text-xs text-slate-400 transition-colors hover:border-rose-400/40 hover:text-rose-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300"
                          >
                            {t("memory.notes.delete")}
                          </button>
                        </>
                      )}
                    </div>
                  </>
                )}
                {!editando && eliminarNota.isError && confirmando && (
                  <p role="alert" className="mt-2 text-xs text-rose-200">
                    {t("memory.notes.deleteError")}
                  </p>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
