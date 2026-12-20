import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { ApiError } from "../lib/api";
import {
  actualizarElemento,
  anadirElemento,
  borrarElemento,
  borrarLista,
  crearLista,
  listarListas,
  renombrarLista,
  type Lista,
} from "../lib/notasListas";
import { CAMPO, ETIQUETA } from "./estilos";

const BOTON_ACCION =
  "rounded-full bg-cyan-300 px-3 py-1 text-xs font-semibold text-slate-950 transition hover:brightness-110 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 disabled:opacity-50";

const BOTON_PELIGRO =
  "rounded-full bg-rose-400 px-3 py-1 text-xs font-semibold text-slate-950 transition hover:brightness-110 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-rose-300 disabled:opacity-50";

const BOTON_SECUNDARIO_PEQUENO =
  "rounded-full border border-white/10 px-3 py-1 text-xs text-slate-300 transition-colors hover:bg-white/10 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 disabled:opacity-50";

function esListaDuplicada(error: unknown): boolean {
  return error instanceof ApiError && error.code === "lista_duplicada";
}

type Props = {
  perfilId: string | null;
  revision: number;
};

function TarjetaLista({ lista, perfilId }: { lista: Lista; perfilId: string }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [renombrando, setRenombrando] = useState(false);
  const [nombreEditado, setNombreEditado] = useState(lista.nombre);
  const [confirmandoBorrarLista, setConfirmandoBorrarLista] = useState(false);
  const [nuevoElemento, setNuevoElemento] = useState("");
  const [editandoElementoId, setEditandoElementoId] = useState<string | null>(null);
  const [textoEditado, setTextoEditado] = useState("");

  const invalidar = () => {
    void queryClient.invalidateQueries({ queryKey: ["listas", perfilId] });
  };

  const renombrar = useMutation({
    mutationFn: (nombre: string) => renombrarLista(perfilId, lista.id, nombre),
    onSuccess: () => {
      setRenombrando(false);
      invalidar();
    },
  });

  const eliminarLista = useMutation({
    mutationFn: () => borrarLista(perfilId, lista.id),
    onSuccess: () => {
      setConfirmandoBorrarLista(false);
      invalidar();
    },
  });

  const anadir = useMutation({
    mutationFn: (texto: string) => anadirElemento(perfilId, lista.id, texto),
    onSuccess: () => {
      setNuevoElemento("");
      invalidar();
    },
  });

  const actualizar = useMutation({
    mutationFn: ({
      elementoId,
      cambios,
    }: {
      elementoId: string;
      cambios: { texto?: string; hecho?: boolean };
    }) => actualizarElemento(perfilId, lista.id, elementoId, cambios),
    onSuccess: () => {
      setEditandoElementoId(null);
      setTextoEditado("");
      invalidar();
    },
  });

  const eliminarElemento = useMutation({
    mutationFn: (elementoId: string) => borrarElemento(perfilId, lista.id, elementoId),
    onSuccess: () => {
      invalidar();
    },
  });

  return (
    <li
      data-testid={`lista-${lista.id}`}
      className="rounded-2xl border border-white/10 bg-white/[0.03] p-4"
    >
      {renombrando ? (
        <form
          onSubmit={(evento) => {
            evento.preventDefault();
            const limpio = nombreEditado.trim();
            if (limpio === "") {
              return;
            }
            renombrar.mutate(limpio);
          }}
          className="space-y-2"
        >
          <label htmlFor={`renombrar-lista-${lista.id}`} className="sr-only">
            {t("memory.lists.nameLabel")}
          </label>
          <input
            id={`renombrar-lista-${lista.id}`}
            type="text"
            value={nombreEditado}
            onChange={(evento) => setNombreEditado(evento.target.value)}
            className={CAMPO}
          />
          {renombrar.isError && (
            <p role="alert" className="text-xs text-rose-200">
              {esListaDuplicada(renombrar.error)
                ? t("memory.lists.duplicateError")
                : t("memory.lists.updateError")}
            </p>
          )}
          <div className="flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={() => {
                setRenombrando(false);
                setNombreEditado(lista.nombre);
              }}
              className={BOTON_SECUNDARIO_PEQUENO}
            >
              {t("memory.lists.cancel")}
            </button>
            <button
              type="submit"
              disabled={renombrar.isPending || nombreEditado.trim() === ""}
              className={BOTON_ACCION}
            >
              {renombrar.isPending ? t("memory.lists.saving") : t("memory.lists.save")}
            </button>
          </div>
        </form>
      ) : (
        <div className="flex flex-wrap items-start justify-between gap-2">
          <h3 className="text-sm font-semibold text-slate-100">{lista.nombre}</h3>
          <div className="flex flex-wrap items-center justify-end gap-2">
            {confirmandoBorrarLista ? (
              <>
                <span className="text-xs text-rose-200">
                  {t("memory.lists.confirmDelete")}
                </span>
                <button
                  type="button"
                  onClick={() => eliminarLista.mutate()}
                  disabled={eliminarLista.isPending}
                  className={BOTON_PELIGRO}
                >
                  {t("memory.lists.confirm")}
                </button>
                <button
                  type="button"
                  onClick={() => setConfirmandoBorrarLista(false)}
                  className={BOTON_SECUNDARIO_PEQUENO}
                >
                  {t("memory.lists.cancel")}
                </button>
              </>
            ) : (
              <>
                <button
                  type="button"
                  onClick={() => {
                    setRenombrando(true);
                    setNombreEditado(lista.nombre);
                    renombrar.reset();
                  }}
                  aria-label={t("memory.lists.renameLabel", { nombre: lista.nombre })}
                  className={BOTON_SECUNDARIO_PEQUENO}
                >
                  {t("memory.lists.rename")}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setConfirmandoBorrarLista(true);
                    eliminarLista.reset();
                  }}
                  aria-label={t("memory.lists.deleteLabel", { nombre: lista.nombre })}
                  className="rounded-full border border-white/10 px-3 py-1 text-xs text-slate-400 transition-colors hover:border-rose-400/40 hover:text-rose-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300"
                >
                  {t("memory.lists.delete")}
                </button>
              </>
            )}
          </div>
        </div>
      )}

      {!renombrando && eliminarLista.isError && confirmandoBorrarLista && (
        <p role="alert" className="mt-2 text-xs text-rose-200">
          {t("memory.lists.deleteError")}
        </p>
      )}

      <div className="mt-3">
        {lista.elementos.length === 0 ? (
          <p className="text-xs text-slate-400">{t("memory.lists.emptyItems")}</p>
        ) : (
          <ul
            aria-label={t("memory.lists.itemsLabel", { nombre: lista.nombre })}
            className="space-y-2"
          >
            {lista.elementos.map((elemento) => {
              const editando = editandoElementoId === elemento.id;
              return (
                <li
                  key={elemento.id}
                  data-testid={`elemento-${elemento.id}`}
                  className="rounded-xl border border-white/5 bg-slate-950/40 px-3 py-2"
                >
                  {editando ? (
                    <form
                      onSubmit={(evento) => {
                        evento.preventDefault();
                        const limpio = textoEditado.trim();
                        if (limpio === "") {
                          return;
                        }
                        actualizar.mutate({
                          elementoId: elemento.id,
                          cambios: { texto: limpio },
                        });
                      }}
                      className="space-y-2"
                    >
                      <label htmlFor={`editar-elemento-${elemento.id}`} className="sr-only">
                        {t("memory.lists.itemInputLabel")}
                      </label>
                      <input
                        id={`editar-elemento-${elemento.id}`}
                        type="text"
                        value={textoEditado}
                        onChange={(evento) => setTextoEditado(evento.target.value)}
                        className={CAMPO}
                      />
                      {actualizar.isError && (
                        <p role="alert" className="text-xs text-rose-200">
                          {t("memory.lists.updateItemError")}
                        </p>
                      )}
                      <div className="flex items-center justify-end gap-2">
                        <button
                          type="button"
                          onClick={() => {
                            setEditandoElementoId(null);
                            setTextoEditado("");
                          }}
                          className={BOTON_SECUNDARIO_PEQUENO}
                        >
                          {t("memory.lists.cancel")}
                        </button>
                        <button
                          type="submit"
                          disabled={actualizar.isPending || textoEditado.trim() === ""}
                          className={BOTON_ACCION}
                        >
                          {actualizar.isPending ? t("memory.lists.saving") : t("memory.lists.save")}
                        </button>
                      </div>
                    </form>
                  ) : (
                    <div className="flex flex-wrap items-center gap-2">
                      <input
                        type="checkbox"
                        checked={elemento.hecho}
                        disabled={actualizar.isPending}
                        onChange={(evento) =>
                          actualizar.mutate({
                            elementoId: elemento.id,
                            cambios: { hecho: evento.target.checked },
                          })
                        }
                        aria-label={t("memory.lists.toggleLabel", { texto: elemento.texto })}
                        className="h-4 w-4 accent-cyan-300"
                      />
                      <span
                        className={`flex-1 text-sm ${
                          elemento.hecho ? "text-slate-400 line-through" : "text-slate-100"
                        }`}
                      >
                        {elemento.texto}
                      </span>
                      <button
                        type="button"
                        onClick={() => {
                          setEditandoElementoId(elemento.id);
                          setTextoEditado(elemento.texto);
                          actualizar.reset();
                        }}
                        aria-label={t("memory.lists.editItemLabel", {
                          texto: elemento.texto,
                        })}
                        className={BOTON_SECUNDARIO_PEQUENO}
                      >
                        {t("memory.lists.edit")}
                      </button>
                      <button
                        type="button"
                        onClick={() => eliminarElemento.mutate(elemento.id)}
                        disabled={eliminarElemento.isPending}
                        aria-label={t("memory.lists.deleteItemLabel", {
                          texto: elemento.texto,
                        })}
                        className="rounded-full border border-white/10 px-3 py-1 text-xs text-slate-400 transition-colors hover:border-rose-400/40 hover:text-rose-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300"
                      >
                        {t("memory.lists.delete")}
                      </button>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        )}
        {eliminarElemento.isError && (
          <p role="alert" className="mt-2 text-xs text-rose-200">
            {t("memory.lists.deleteItemError")}
          </p>
        )}
        {!editandoElementoId && actualizar.isError && (
          <p role="alert" className="mt-2 text-xs text-rose-200">
            {t("memory.lists.updateItemError")}
          </p>
        )}

        <form
          onSubmit={(evento) => {
            evento.preventDefault();
            const limpio = nuevoElemento.trim();
            if (limpio === "") {
              return;
            }
            anadir.mutate(limpio);
          }}
          className="mt-3 flex gap-2"
        >
          <label htmlFor={`anadir-elemento-${lista.id}`} className="sr-only">
            {t("memory.lists.addItemLabel", { nombre: lista.nombre })}
          </label>
          <input
            id={`anadir-elemento-${lista.id}`}
            type="text"
            value={nuevoElemento}
            onChange={(evento) => setNuevoElemento(evento.target.value)}
            placeholder={t("memory.lists.itemPlaceholder")}
            className={`${CAMPO} min-w-0 flex-1`}
          />
          <button
            type="submit"
            disabled={anadir.isPending || nuevoElemento.trim() === ""}
            className={`${BOTON_ACCION} shrink-0`}
          >
            {anadir.isPending ? t("memory.lists.addingItem") : t("memory.lists.addItem")}
          </button>
        </form>
        {anadir.isError && (
          <p role="alert" className="mt-2 text-xs text-rose-200">
            {t("memory.lists.addItemError")}
          </p>
        )}
      </div>
    </li>
  );
}

export function PanelListas({ perfilId, revision }: Props) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [nuevaLista, setNuevaLista] = useState("");

  const listasQuery = useQuery({
    queryKey: ["listas", perfilId, revision],
    queryFn: ({ signal }) => {
      if (perfilId === null) {
        return Promise.reject(new Error("El Perfil aún no está inicializado"));
      }
      return listarListas(perfilId, signal);
    },
    enabled: perfilId !== null,
    retry: 1,
    refetchInterval: 2000,
  });

  const crear = useMutation({
    mutationFn: (nombre: string) => {
      if (perfilId === null) {
        return Promise.reject(new Error("El Perfil aún no está inicializado"));
      }
      return crearLista(perfilId, nombre);
    },
    onSuccess: () => {
      setNuevaLista("");
      void queryClient.invalidateQueries({ queryKey: ["listas", perfilId] });
    },
  });

  return (
    <div className="space-y-4">
      <form
        onSubmit={(evento) => {
          evento.preventDefault();
          const limpio = nuevaLista.trim();
          if (limpio === "") {
            return;
          }
          crear.mutate(limpio);
        }}
        className="space-y-2 rounded-2xl border border-white/10 bg-white/[0.03] p-3"
      >
        <label htmlFor="nueva-lista" className={ETIQUETA}>
          {t("memory.lists.newLabel")}
        </label>
        <div className="flex gap-2">
          <input
            id="nueva-lista"
            type="text"
            value={nuevaLista}
            onChange={(evento) => setNuevaLista(evento.target.value)}
            placeholder={t("memory.lists.placeholder")}
            className={`${CAMPO} min-w-0 flex-1`}
          />
          <button
            type="submit"
            disabled={crear.isPending || nuevaLista.trim() === ""}
            className={`${BOTON_ACCION} shrink-0`}
          >
            {crear.isPending ? t("memory.lists.adding") : t("memory.lists.add")}
          </button>
        </div>
        {crear.isError && (
          <p role="alert" className="text-xs text-rose-200">
            {esListaDuplicada(crear.error)
              ? t("memory.lists.duplicateError")
              : t("memory.lists.createError")}
          </p>
        )}
      </form>

      {listasQuery.isLoading && (
        <p role="status" className="text-sm text-slate-400">
          {t("memory.lists.loading")}
        </p>
      )}
      {listasQuery.isError && (
        <p role="alert" className="text-sm text-rose-200">
          {t("memory.lists.loadError")}
        </p>
      )}
      {listasQuery.isSuccess && listasQuery.data.length === 0 && (
        <p className="text-sm text-slate-400">{t("memory.lists.empty")}</p>
      )}
      {listasQuery.isSuccess && listasQuery.data.length > 0 && (
        <ul aria-label={t("memory.lists.listLabel")} className="space-y-3">
          {listasQuery.data.map((lista: Lista) => {
            if (perfilId === null) {
              return null;
            }
            return (
              <TarjetaLista key={lista.id} lista={lista} perfilId={perfilId} />
            );
          })}
        </ul>
      )}
    </div>
  );
}
