import { useRef } from "react";
import { useTranslation } from "react-i18next";

import { useDialogoAccesible } from "../hooks/useDialogoAccesible";
import {
  capacidadesDeServidor,
  type CapacidadesProveedor,
  type ProveedorDefaults,
} from "../lib/proveedor";
import { useProveedorStore } from "../store/proveedor";
import { FormularioProveedor } from "./FormularioProveedor";

const CAPACIDADES: readonly { clave: keyof CapacidadesProveedor; etiqueta: string }[] = [
  { clave: "chat", etiqueta: "provider.capChat" },
  { clave: "stt", etiqueta: "provider.capStt" },
  { clave: "tts", etiqueta: "provider.capTts" },
  { clave: "embeddings", etiqueta: "provider.capEmbeddings" },
  { clave: "busqueda_web_nativa", etiqueta: "provider.capNativeSearch" },
];

function ListaCapacidades({ capacidades }: { capacidades: CapacidadesProveedor }) {
  const { t } = useTranslation();
  return (
    <section
      aria-labelledby="capacidades-titulo"
      className="mt-6 rounded-2xl border border-white/10 bg-white/[0.03] p-4"
    >
      <h3
        id="capacidades-titulo"
        className="text-xs font-medium uppercase tracking-wider text-slate-400"
      >
        {t("provider.capabilitiesTitle")}
      </h3>
      <ul className="mt-3 grid gap-2 sm:grid-cols-2">
        {CAPACIDADES.map(({ clave, etiqueta }) => {
          const disponible = capacidades[clave];
          return (
            <li key={clave} className="flex items-center gap-2 text-sm">
              <span aria-hidden="true" className={disponible ? "text-emerald-300" : "text-slate-400"}>
                {disponible ? "✓" : "✕"}
              </span>
              <span className={disponible ? "text-slate-100" : "text-slate-400"}>
                {t(etiqueta)}
              </span>
              <span className="sr-only">
                {disponible ? t("provider.capAvailable") : t("provider.capUnavailable")}
              </span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function AjustesServidor({ defaults }: { defaults: ProveedorDefaults }) {
  const { t } = useTranslation();
  return (
    <div className="space-y-4 text-sm text-slate-300">
      <p className="rounded-xl border border-cyan-300/20 bg-cyan-300/5 px-3 py-2 text-cyan-100">
        {t("provider.serverKeyNotice")}
      </p>
      <dl className="grid gap-3 sm:grid-cols-2">
        <div>
          <dt className="text-xs uppercase tracking-wider text-slate-400">
            {t("provider.serverKeyBaseUrl")}
          </dt>
          <dd className="mt-1 break-all font-mono text-xs text-slate-300">{defaults.base_url}</dd>
        </div>
        <div>
          <dt className="text-xs uppercase tracking-wider text-slate-400">
            {t("provider.serverKeyChatModel")}
          </dt>
          <dd className="mt-1 break-all font-mono text-xs text-slate-300">{defaults.modelos.chat}</dd>
        </div>
      </dl>
    </div>
  );
}

export function AjustesDialog({
  defaults,
  onCerrar,
}: {
  defaults: ProveedorDefaults;
  onCerrar: () => void;
}) {
  const { t } = useTranslation();
  const config = useProveedorStore((state) => state.config);
  const persistencia = useProveedorStore((state) => state.persistencia);
  const capacidades = useProveedorStore((state) => state.capacidades);
  const guardar = useProveedorStore((state) => state.guardar);
  const limpiar = useProveedorStore((state) => state.limpiar);

  const esServidor = defaults.clave_origen === "servidor";
  const capacidadesVisibles = esServidor ? capacidadesDeServidor(defaults) : capacidades;
  const dialogoRef = useRef<HTMLDivElement>(null);
  useDialogoAccesible(dialogoRef, onCerrar);

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-slate-950/70 p-3 backdrop-blur-sm sm:items-center sm:p-4">
      <div
        ref={dialogoRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="ajustes-titulo"
        tabIndex={-1}
        className="my-4 w-full max-w-2xl rounded-3xl border border-white/10 bg-[#0b1120] p-5 shadow-2xl sm:my-6 sm:p-8"
      >
        <div className="mb-5 flex items-center justify-between gap-4">
          <h2 id="ajustes-titulo" className="text-lg font-semibold tracking-tight">
            {t("settings.title")}
          </h2>
          <button
            type="button"
            onClick={onCerrar}
            aria-label={t("common.close")}
            className="rounded-full border border-white/10 px-2.5 py-1 text-sm text-slate-300 transition-colors hover:bg-white/10 hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300"
          >
            <span aria-hidden="true">✕</span>
          </button>
        </div>

        {esServidor ? (
          <AjustesServidor defaults={defaults} />
        ) : config !== null ? (
          <>
            <FormularioProveedor
              defaults={defaults}
              configInicial={config}
              persistenciaInicial={persistencia}
              modo="ajustes"
              onGuardado={(nuevaConfig, nuevaPersistencia, nuevasCapacidades) => {
                guardar(nuevaConfig, nuevaPersistencia, nuevasCapacidades);
                onCerrar();
              }}
              onCancelar={onCerrar}
            />
            <button
              type="button"
              onClick={() => {
                limpiar();
                onCerrar();
              }}
              className="mt-5 text-xs text-rose-300 underline underline-offset-4 transition-colors hover:text-rose-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-rose-300"
            >
              {t("provider.removeKey")}
            </button>
          </>
        ) : null}

        {capacidadesVisibles !== null && <ListaCapacidades capacidades={capacidadesVisibles} />}
      </div>
    </div>
  );
}
