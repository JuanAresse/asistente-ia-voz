import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import "./i18n";
import { IDIOMA_STORAGE_KEY, persistLanguage, type Idioma } from "./i18n";
import { fetchPerfil } from "./lib/api";
import { useSessionStore } from "./store/session";

type ConnectionState = "connecting" | "connected" | "error";

const IDIOMAS: readonly Idioma[] = ["es", "en"];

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

function LanguageSwitch() {
  const { t, i18n } = useTranslation();
  const active: Idioma = i18n.resolvedLanguage === "en" ? "en" : "es";

  const change = (language: Idioma) => {
    void i18n.changeLanguage(language);
    persistLanguage(language);
    try {
      window.localStorage.setItem(IDIOMA_STORAGE_KEY, language);
    } catch {
      // Sin persistencia: el idioma vive solo en esta pestaña.
    }
  };

  return (
    <div
      role="group"
      aria-label={t("language.label")}
      className="inline-flex items-center rounded-full border border-white/10 bg-white/[0.04] p-0.5"
    >
      {IDIOMAS.map((language) => (
        <button
          key={language}
          type="button"
          aria-label={t(`language.${language}`)}
          aria-pressed={active === language}
          onClick={() => change(language)}
          className={`rounded-full px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wider transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 ${
            active === language
              ? "bg-cyan-300/90 text-slate-950"
              : "text-slate-400 hover:text-slate-100"
          }`}
        >
          {language}
        </button>
      ))}
    </div>
  );
}

function Cockpit() {
  const { t } = useTranslation();
  const perfilId = useSessionStore((state) => state.perfilId);
  const iniciarPerfil = useSessionStore((state) => state.iniciarPerfil);

  useEffect(() => {
    iniciarPerfil();
  }, [iniciarPerfil]);

  const perfilQuery = useQuery({
    queryKey: ["perfil", perfilId],
    queryFn: ({ signal }) => fetchPerfil(perfilId ?? "", signal),
    enabled: perfilId !== null,
    retry: 1,
  });

  const connection: ConnectionState = perfilQuery.isSuccess
    ? "connected"
    : perfilQuery.isError
      ? "error"
      : "connecting";

  return (
    <div className="relative flex min-h-screen flex-col overflow-hidden bg-[#070b14] text-slate-100">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-[radial-gradient(60%_50%_at_50%_35%,rgba(34,211,238,0.12),transparent_70%),radial-gradient(40%_40%_at_85%_90%,rgba(79,70,229,0.18),transparent_70%)]"
      />

      <header className="relative z-10 flex items-center justify-between gap-4 px-5 py-5 sm:px-8">
        <div className="flex items-center gap-3">
          <span
            aria-hidden="true"
            className="h-8 w-8 rounded-full bg-[radial-gradient(circle_at_30%_30%,#a5f3fc,#22d3ee_40%,#4f46e5_85%)] shadow-[0_0_24px_-4px_rgba(34,211,238,0.8)] ring-1 ring-white/20"
          />
          <div>
            <h1 className="text-lg font-semibold leading-none tracking-tight">{t("app.title")}</h1>
            <p className="mt-1 text-[10px] uppercase tracking-[0.28em] text-slate-500">
              {t("app.tagline")}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-4">
          <ConnectionBadge state={connection} />
          <LanguageSwitch />
        </div>
      </header>

      <main className="relative z-10 flex flex-1 flex-col items-center justify-center gap-8 px-6 pb-10 text-center">
        <div className="relative h-52 w-52 sm:h-64 sm:w-64">
          <div
            aria-hidden="true"
            className="vox-halo absolute inset-0 rounded-full bg-cyan-400/25 blur-3xl"
          />
          <div
            role="img"
            aria-label={t("cockpit.orbLabel")}
            className="vox-orb relative h-full w-full rounded-full bg-[radial-gradient(circle_at_30%_28%,#cffafe_0%,#22d3ee_30%,#6366f1_68%,#1e1b4b_100%)] shadow-[0_0_90px_-12px_rgba(34,211,238,0.65),inset_0_0_40px_rgba(255,255,255,0.18)] ring-1 ring-white/20"
          />
        </div>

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

      <footer className="relative z-10 flex items-center justify-center gap-2 px-6 pb-6 text-[11px] text-slate-600">
        <span>{t("profile.label")}</span>
        {perfilId !== null && (
          <span className="font-mono text-slate-500" title={perfilId}>
            {perfilId.slice(0, 8)}
          </span>
        )}
      </footer>
    </div>
  );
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
      <Cockpit />
    </QueryClientProvider>
  );
}
