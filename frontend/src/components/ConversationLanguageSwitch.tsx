import { useTranslation } from "react-i18next";

import type { Idioma } from "../lib/idioma";

const IDIOMAS: readonly Idioma[] = ["es", "en"];

export function ConversationLanguageSwitch({
  idioma,
  onCambiar,
}: {
  idioma: Idioma;
  onCambiar: (idioma: Idioma) => void;
}) {
  const { t } = useTranslation();

  return (
    <div className="inline-flex items-center rounded-full border border-white/10 bg-white/[0.04] p-0.5">
      <span
        aria-hidden="true"
        className="px-2 text-[10px] font-semibold uppercase tracking-wider text-slate-400"
      >
        {t("conversationLanguage.short")}
      </span>
      <div role="group" aria-label={t("conversationLanguage.label")} className="inline-flex items-center">
        {IDIOMAS.map((opcion) => (
          <button
            key={opcion}
            type="button"
            aria-label={t(`conversationLanguage.${opcion}`)}
            aria-pressed={idioma === opcion}
            onClick={() => onCambiar(opcion)}
            className={`rounded-full px-2.5 py-1.5 text-[11px] font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 ${
              idioma === opcion
                ? "bg-cyan-300/90 text-slate-950"
                : "text-slate-300 hover:text-white"
            }`}
          >
            {t(opcion === "es" ? "language.nameEs" : "language.nameEn")}
          </button>
        ))}
      </div>
    </div>
  );
}
