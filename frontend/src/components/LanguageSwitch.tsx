import { useTranslation } from "react-i18next";

import { persistirIdioma, type Idioma } from "../i18n";

const IDIOMAS: readonly Idioma[] = ["es", "en"];

export function LanguageSwitch() {
  const { t, i18n } = useTranslation();
  const active: Idioma = i18n.resolvedLanguage === "en" ? "en" : "es";

  const change = (language: Idioma) => {
    void i18n.changeLanguage(language);
    persistirIdioma(language);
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
