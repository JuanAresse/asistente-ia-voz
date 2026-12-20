import { useTranslation } from "react-i18next";

import { useMovimientoReducido } from "../hooks/useMovimientoReducido";
import { ORBE_GRADIENTE } from "./estilos";

export function Marca({ conEncabezado = false }: { conEncabezado?: boolean }) {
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
        <p className="mt-1 text-[10px] uppercase tracking-[0.28em] text-slate-400">
          {t("app.tagline")}
        </p>
      </div>
    </div>
  );
}

export function Orbe({
  etiqueta,
  className,
  nivel = 0,
}: {
  etiqueta: string;
  className: string;
  nivel?: number;
}) {
  const movimientoReducido = useMovimientoReducido();
  const escala = !movimientoReducido && nivel > 0 ? 1 + nivel * 0.16 : undefined;
  return (
    <div className={`relative ${className}`}>
      <div
        aria-hidden="true"
        className="vox-halo absolute inset-0 rounded-full bg-cyan-400/25 blur-3xl"
      />
      <div
        className="relative h-full w-full transition-transform duration-75 ease-out motion-reduce:transition-none"
        style={escala !== undefined ? { transform: `scale(${escala})` } : undefined}
      >
        <div
          role="img"
          aria-label={etiqueta}
          className={`vox-orb h-full w-full rounded-full ${ORBE_GRADIENTE}`}
        />
      </div>
    </div>
  );
}
