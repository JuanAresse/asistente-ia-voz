import { useTranslation } from "react-i18next";

import type {
  CapacidadesProveedor,
  ProveedorConfig,
  ProveedorDefaults,
} from "../lib/proveedor";
import type { PersistenciaProveedor } from "../store/proveedor";
import { FONDO, HALO_FONDO } from "./estilos";
import { FormularioProveedor } from "./FormularioProveedor";
import { LanguageSwitch } from "./LanguageSwitch";
import { Marca } from "./Marca";

type Props = {
  defaults: ProveedorDefaults;
  onGuardado: (
    config: ProveedorConfig,
    persistencia: PersistenciaProveedor,
    capacidades: CapacidadesProveedor,
  ) => void;
};

export function OnboardingProveedor({ defaults, onGuardado }: Props) {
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
