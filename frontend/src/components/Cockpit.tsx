import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { obtenerPerfil } from "../lib/api";
import { proveedorEfectivo, type ProveedorDefaults } from "../lib/proveedor";
import { usePerfilStore } from "../store/perfil";
import { useProveedorStore } from "../store/proveedor";
import { AjustesDialog } from "./AjustesDialog";
import { ConnectionBadge, type ConnectionState } from "./ConnectionBadge";
import { FONDO, HALO_FONDO } from "./estilos";
import { LanguageSwitch } from "./LanguageSwitch";
import { Marca, Orbe } from "./Marca";

export function Cockpit({ defaults }: { defaults: ProveedorDefaults }) {
  const { t } = useTranslation();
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
        <AjustesDialog defaults={defaults} onCerrar={() => setAjustesAbiertos(false)} />
      )}
    </div>
  );
}
