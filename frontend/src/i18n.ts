import i18n from "i18next";
import { initReactI18next } from "react-i18next";

import { idiomaInicialInterfaz, persistirIdiomaInterfaz, type Idioma } from "./lib/idioma";
import en from "./locales/en.json";
import es from "./locales/es.json";

export { CLAVE_IDIOMA, type Idioma } from "./lib/idioma";

export function persistirIdioma(idioma: Idioma): void {
  persistirIdiomaInterfaz(idioma);
}

function aplicarIdiomaAlDocumento(idioma: string): void {
  if (typeof document === "undefined") {
    return;
  }
  document.documentElement.lang = idioma;
  const titulo = i18n.t("app.documentTitle");
  if (typeof titulo === "string" && titulo !== "" && titulo !== "app.documentTitle") {
    document.title = titulo;
  }
}

const inicial = idiomaInicialInterfaz();
if (typeof document !== "undefined") {
  document.documentElement.lang = inicial;
}

void i18n
  .use(initReactI18next)
  .init({
    resources: { es: { translation: es }, en: { translation: en } },
    lng: inicial,
    fallbackLng: "es",
    interpolation: { escapeValue: false },
  })
  .then(() => aplicarIdiomaAlDocumento(i18n.resolvedLanguage ?? inicial));

i18n.on("languageChanged", aplicarIdiomaAlDocumento);

export default i18n;
