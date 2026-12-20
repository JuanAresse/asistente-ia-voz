import { useTranslation } from "react-i18next";

import { BOTON_PRIMARIO } from "./estilos";
import { Orbe } from "./Marca";

export function PantallaCargando({ etiqueta }: { etiqueta: string }) {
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

export function PantallaError({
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
      <button type="button" onClick={onReintentar} className={BOTON_PRIMARIO}>
        {boton}
      </button>
    </div>
  );
}
