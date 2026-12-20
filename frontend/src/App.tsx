import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import "./i18n";
import { FormularioProveedor } from "./components/FormularioProveedor";
import { LanguageSwitch } from "./components/LanguageSwitch";
import { obtenerPerfil } from "./lib/api";
import {
  obtenerDefaultsProveedor,
  type ProveedorConfig,
  type ProveedorDefaults,
} from "./lib/proveedor";
import { usePerfilStore } from "./store/perfil";
import {
  useProveedorStore,
  type PersistenciaProveedor,
} from "./store/proveedor";

type ConnectionState = "connecting" | "connected" | "error";

const FONDO =
  "relative flex min-h-screen flex-col overflow-hidden bg-[#070b14] text-slate-100";
const HALO_FONDO =
  "pointer-events-none absolute inset-0 bg-[radial-gradient(60%_50%_at_50%_30%,rgba(34,211,238,0.12),transparent_70%),radial-gradient(40%_40%_at_85%_90%,rgba(79,70,229,0.18),transparent_70%)]";
const ORBE_GRADIENTE =
  "bg-[radial-gradient(circle_at_30%_28%,#cffafe_0%,#22d3ee_30%,#6366f1_68%,#1e1b4b_100%)] shadow-[0_0_90px_-12px_rgba(34,211,238,0.65),inset_0_0_40px_rgba(255,255,255,0.18)] ring-1 ring-white/20";

function Marca({ conEncabezado = false }: { conEncabezado?: boolean }) {
  const { t } = useTranslation();
  return (
    <div className="flex items-center gap-3">
      <span
        aria-hidden="true"
        className="h-8 w-8 rounded-full bg-[radial-gradient(circle_at_30%_30%,#a5f3fc,#22d3ee_40%,#4f46e5_85%)] shadow-[0_0_24px_-4px_rgba(34,211,238,0.8)] ring-1 ring-white/20"
      />
      <div>
        {conEncabezado ? (
          <h1 className="text-lg font-semibold leading-none tracking-tight">{t("app.title")}</h1>
        ) : (
          <p className="text-lg font-semibold leading-none tracking-tight">{t("app.title")}</p>
        )}
        <p className="mt-1 text-[10px] uppercase tracking-[0.28em] text-slate-500">
          {t("app.tagline")}
        </p>
      </div>
    </div>
  );
}

function Orbe({ etiqueta, className }: { etiqueta: string; className: string }) {
  return (
    <div className={`relative ${className}`}>
      <div
        aria-hidden="true"
        className="vox-halo absolute inset-0 rounded-full bg-cyan-400/25 blur-3xl"
      />
      <div role="img" aria-label={etiqueta} className={`vox-orb relative h-full w-full rounded-full ${ORBE_GRADIENTE}`} />
    </div>
  );
}

function ConnectionBadge({ state }: { state: ConnectionState }) {
  const { t } = useTranslation();
  const tone =
    state === "connected"
      ? "bg-emerald-400 shadow-[0_0_12px_rgba(52,211,153,0.8)]"
      : state === "error"
        ? "bg-rose-400 shadow-[0_0_12px_rgba(251,113,133,0.8)]"
        : "bg-amber-300 shadow-[0_0_12px_rgba(252,211,77,0.8)] motion-safe:animate-pulse";
  return (
    <span
      data-testid="connection-status"
      role="status"
      aria-live="polite"
      className="inline-flex items-center gap-2 text-xs text-slate-400"
    >
      <span aria-hidden="true" className={`h-1.5 w-1.5 rounded-full ${tone}`} />
      {t(`connection.${state}`)}
    </span>
  );
}

function PantallaCargando({ etiqueta }: { etiqueta: string }) {
  const { t } = useTranslation();
  return (
    <div className="relative flex min-h-screen flex-col items-center justify-center gap-5 bg-[#070b14] text-slate-300">
      <Orbe etiqueta={t("cockpit.orbLabel")} className="h-24 w-24" />
      <p role="status" className="text-sm text-slate-400">
        {etiqueta}
      </p>
    </div>
  );
}

function PantallaError({
  mensaje,
  boton,
  onReintentar,
}: {
  mensaje: string;
  boton: string;
  onReintentar: () => void;
}) {
  return (
    <div className="relative flex min-h-screen flex-col items-center justify-center gap-5 bg-[#070b14] px-6 text-center text-slate-300">
      <p role="alert" className="max-w-md text-balance text-base text-rose-200">
        {mensaje}
      </p>
      <button
        type="button"
        onClick={onReintentar}
        className="rounded-xl bg-gradient-to-r from-cyan-300 to-indigo-400 px-5 py-2.5 text-sm font-semibold text-slate-950 shadow-[0_0_30px_-8px_rgba(34,211,238,0.8)] transition hover:brightness-110 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300"
      >
        {boton}
      </button>
    </div>
  );
}

function OnboardingProveedor({
  defaults,
  onGuardado,
}: {
  defaults: ProveedorDefaults;
  onGuardado: (config: ProveedorConfig, persistencia: PersistenciaProveedor) => void;
}) {
  const { t } = useTranslation();
  return (
    <div className={FONDO}>
      <div aria-hidden="true" className={HALO_FONDO} />
      <header className="relative z-10 flex items-center justify-between px-5 py-5 sm:px-8">
        <Marca />
        <LanguageSwitch />
      </header>
      <main className="relative z-10 flex flex-1 items-start justify-center px-4 pb-12 pt-2 sm:items-center sm:px-6">
        <section className="w-full max-w-2xl rounded-3xl border border-white/10 bg-white/[0.04] p-6 shadow-2xl backdrop-blur sm:p-8">
          <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">
            {t("provider.onboardingTitle")}
          </h1>
          <p className="mt-2 text-sm text-slate-400 sm:text-base">
            {t("provider.onboardingIntro")}
          </p>
          <div className="mt-6">
            <FormularioProveedor defaults={defaults} modo="onboarding" onGuardado={onGuardado} />
          </div>
        </section>
      </main>
    </div>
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
          <dt className="text-xs uppercase tracking-wider text-slate-500">
            {t("provider.serverKeyBaseUrl")}
          </dt>
          <dd className="mt-1 break-all font-mono text-xs text-slate-300">{defaults.base_url}</dd>
        </div>
        <div>
          <dt className="text-xs uppercase tracking-wider text-slate-500">
            {t("provider.serverKeyChatModel")}
          </dt>
          <dd className="mt-1 font-mono text-xs text-slate-300">{defaults.modelos.chat}</dd>
        </div>
      </dl>
    </div>
  );
}

function Cockpit({ defaults }: { defaults: ProveedorDefaults }) {
  const { t } = useTranslation();
  const perfilId = usePerfilStore((state) => state.perfilId);
  const iniciarPerfil = usePerfilStore((state) => state.iniciarPerfil);
  const config = useProveedorStore((state) => state.config);
  const persistencia = useProveedorStore((state) => state.persistencia);
  const guardar = useProveedorStore((state) => state.guardar);
  const limpiar = useProveedorStore((state) => state.limpiar);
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

  const connection: ConnectionState = perfilQuery.isSuccess
    ? "connected"
    : perfilQuery.isError
      ? "error"
      : "connecting";

  const esServidor = defaults.clave_origen === "servidor";
  const presetActivo = esServidor ? defaults.preset : (config?.preset ?? defaults.preset);
  const modeloChat = esServidor ? defaults.modelos.chat : (config?.modelos.chat ?? defaults.modelos.chat);
  const resumenProveedor = `${t(presetActivo === "openai" ? "provider.presetOpenai" : "provider.presetCustom")} · ${modeloChat}`;
  const origenClave = t(esServidor ? "provider.summaryServerKey" : "provider.summaryClientKey");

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

      <main className="relative z-10 flex flex-1 flex-col items-center justify-center gap-8 px-6 pb-10 text-center">
        <Orbe etiqueta={t("cockpit.orbLabel")} className="h-52 w-52 sm:h-64 sm:w-64" />

        <div
          role="status"
          aria-live="polite"
          className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.05] px-4 py-1.5 text-sm text-cyan-100 backdrop-blur"
        >
          <span
            aria-hidden="true"
            className="h-1.5 w-1.5 rounded-full bg-cyan-300 motion-safe:animate-pulse"
          />
          {t("states.idle")}
        </div>

        <p className="max-w-md text-balance text-base text-slate-400 sm:text-lg">
          {t("cockpit.hint")}
        </p>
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
        <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-slate-950/70 p-4 backdrop-blur-sm sm:items-center">
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="ajustes-titulo"
            className="my-6 w-full max-w-2xl rounded-3xl border border-white/10 bg-[#0b1120] p-6 shadow-2xl sm:p-8"
          >
            <div className="mb-5 flex items-center justify-between gap-4">
              <h2 id="ajustes-titulo" className="text-lg font-semibold tracking-tight">
                {t("settings.title")}
              </h2>
              <button
                type="button"
                onClick={() => setAjustesAbiertos(false)}
                aria-label={t("common.close")}
                className="rounded-full border border-white/10 px-2.5 py-1 text-sm text-slate-400 transition-colors hover:bg-white/10 hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300"
              >
                ✕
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
                  onGuardado={(nuevaConfig, nuevaPersistencia) => {
                    guardar(nuevaConfig, nuevaPersistencia);
                    setAjustesAbiertos(false);
                  }}
                  onCancelar={() => setAjustesAbiertos(false)}
                />
                <button
                  type="button"
                  onClick={() => {
                    limpiar();
                    setAjustesAbiertos(false);
                  }}
                  className="mt-5 text-xs text-rose-300 underline underline-offset-4 transition-colors hover:text-rose-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-rose-300"
                >
                  {t("provider.removeKey")}
                </button>
              </>
            ) : null}
          </div>
        </div>
      )}
    </div>
  );
}

function VoxApp() {
  const { t } = useTranslation();
  const hidratado = useProveedorStore((state) => state.hidratado);
  const config = useProveedorStore((state) => state.config);
  const cargar = useProveedorStore((state) => state.cargar);
  const guardar = useProveedorStore((state) => state.guardar);

  useEffect(() => {
    cargar();
  }, [cargar]);

  const defaultsQuery = useQuery({
    queryKey: ["proveedor", "defaults"],
    queryFn: ({ signal }) => obtenerDefaultsProveedor(signal),
    retry: 1,
  });

  if (defaultsQuery.isError) {
    return (
      <PantallaError
        mensaje={t("startup.error")}
        boton={t("startup.retry")}
        onReintentar={() => void defaultsQuery.refetch()}
      />
    );
  }
  if (!hidratado || defaultsQuery.data === undefined) {
    return <PantallaCargando etiqueta={t("common.loading")} />;
  }
  const defaults = defaultsQuery.data;
  if (defaults.clave_origen === "cliente" && config === null) {
    return <OnboardingProveedor defaults={defaults} onGuardado={guardar} />;
  }
  return <Cockpit defaults={defaults} />;
}

export function App() {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: { queries: { refetchOnWindowFocus: false } },
      }),
  );

  return (
    <QueryClientProvider client={queryClient}>
      <VoxApp />
    </QueryClientProvider>
  );
}
