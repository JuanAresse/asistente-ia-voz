import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { ApiError } from "../lib/api";
import {
  validarProveedor,
  type ModelosProveedor,
  type PresetProveedor,
  type ProveedorConfig,
  type ProveedorDefaults,
  type VocesProveedor,
} from "../lib/proveedor";
import type { PersistenciaProveedor } from "../store/proveedor";

type Props = {
  defaults: ProveedorDefaults;
  configInicial?: ProveedorConfig | null;
  persistenciaInicial?: PersistenciaProveedor;
  modo: "onboarding" | "ajustes";
  onGuardado: (config: ProveedorConfig, persistencia: PersistenciaProveedor) => void;
  onCancelar?: () => void;
};

const CODIGOS_CONOCIDOS: readonly string[] = [
  "clave_invalida",
  "sin_saldo",
  "limite_velocidad",
  "proveedor_no_disponible",
  "tiempo_agotado",
  "peticion_invalida",
];

const CAMPO =
  "w-full rounded-xl border border-white/10 bg-slate-950/60 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-600 focus:border-cyan-300 focus:outline-none disabled:opacity-60";
const ETIQUETA = "mb-1.5 block text-xs font-medium uppercase tracking-wider text-slate-400";
const BOTON_SECUNDARIO =
  "rounded-xl border border-white/10 px-4 py-2.5 text-sm text-slate-300 transition-colors hover:bg-white/5 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 disabled:opacity-60";

export function FormularioProveedor({
  defaults,
  configInicial = null,
  persistenciaInicial = "pestana",
  modo,
  onGuardado,
  onCancelar,
}: Props) {
  const { t } = useTranslation();
  const [preset, setPreset] = useState<PresetProveedor>(configInicial?.preset ?? defaults.preset);
  const [baseUrlCustom, setBaseUrlCustom] = useState(
    configInicial?.preset === "custom" ? (configInicial.base_url ?? "") : "",
  );
  const [apiKey, setApiKey] = useState(configInicial?.api_key ?? "");
  const [modelos, setModelos] = useState<ModelosProveedor>(configInicial?.modelos ?? defaults.modelos);
  const [voces, setVoces] = useState<VocesProveedor>(configInicial?.voces ?? defaults.voces);
  const [busquedaNativa, setBusquedaNativa] = useState(
    configInicial?.usar_busqueda_web_nativa ?? defaults.usar_busqueda_web_nativa,
  );
  const [persistencia, setPersistencia] = useState<PersistenciaProveedor>(persistenciaInicial);
  const [errorCodigo, setErrorCodigo] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  const cambiarModelo = (campo: keyof ModelosProveedor, valor: string) => {
    setModelos((actuales) => ({ ...actuales, [campo]: valor }));
  };

  const cambiarVoz = (campo: keyof VocesProveedor, valor: string) => {
    setVoces((actuales) => ({ ...actuales, [campo]: valor }));
  };

  const mensajeDeError = (code: string): string =>
    CODIGOS_CONOCIDOS.includes(code)
      ? t(`provider.errors.${code}`)
      : t("provider.errors.error_desconocido");

  const enviar = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setErrorCodigo(null);
    setEnviando(true);
    const config: ProveedorConfig = {
      preset,
      base_url: preset === "custom" ? baseUrlCustom.trim() : null,
      api_key: apiKey.trim(),
      modelos: {
        chat: modelos.chat.trim(),
        stt: modelos.stt.trim(),
        tts: modelos.tts.trim(),
        embeddings: modelos.embeddings.trim(),
      },
      voces: { es: voces.es.trim(), en: voces.en.trim() },
      usar_busqueda_web_nativa: preset === "openai" ? busquedaNativa : false,
    };
    try {
      await validarProveedor(config);
      onGuardado(config, persistencia);
    } catch (error) {
      setErrorCodigo(error instanceof ApiError ? error.code : "error_desconocido");
    } finally {
      setEnviando(false);
    }
  };

  return (
    <form onSubmit={(event) => void enviar(event)} className="space-y-6" noValidate>
      <fieldset className="space-y-3">
        <legend className={ETIQUETA}>{t("provider.providerLabel")}</legend>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          {(["openai", "custom"] as const).map((opcion) => (
            <button
              key={opcion}
              type="button"
              aria-pressed={preset === opcion}
              onClick={() => setPreset(opcion)}
              disabled={enviando}
              className={`rounded-xl border px-3 py-2 text-sm transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 ${
                preset === opcion
                  ? "border-cyan-300/60 bg-cyan-300/10 text-cyan-100"
                  : "border-white/10 bg-white/[0.02] text-slate-300 hover:bg-white/5"
              }`}
            >
              {t(opcion === "openai" ? "provider.presetOpenai" : "provider.presetCustom")}
            </button>
          ))}
        </div>
        {preset === "openai" ? (
          <div>
            <p className={ETIQUETA}>{t("provider.baseUrlOpenai")}</p>
            <p className="break-all rounded-xl border border-white/5 bg-white/[0.03] px-3 py-2 font-mono text-xs text-slate-400">
              {defaults.base_url}
            </p>
          </div>
        ) : (
          <div>
            <label htmlFor="provider-base-url" className={ETIQUETA}>
              {t("provider.baseUrlCustom")}
            </label>
            <input
              id="provider-base-url"
              type="url"
              value={baseUrlCustom}
              onChange={(event) => setBaseUrlCustom(event.target.value)}
              placeholder={t("provider.baseUrlPlaceholder")}
              className={CAMPO}
              disabled={enviando}
              spellCheck={false}
            />
          </div>
        )}
      </fieldset>

      <div>
        <label htmlFor="provider-api-key" className={ETIQUETA}>
          {t("provider.apiKey")}
        </label>
        <input
          id="provider-api-key"
          type="password"
          autoComplete="off"
          spellCheck={false}
          value={apiKey}
          onChange={(event) => setApiKey(event.target.value)}
          placeholder={t("provider.apiKeyPlaceholder")}
          className={CAMPO}
          disabled={enviando}
        />
        <p className="mt-1.5 text-xs text-slate-500">{t("provider.apiKeyHint")}</p>
      </div>

      <fieldset className="space-y-3">
        <legend className={ETIQUETA}>{t("provider.models")}</legend>
        <div className="grid gap-3 sm:grid-cols-2">
          {(
            [
              ["chat", "provider.modelChat"],
              ["stt", "provider.modelStt"],
              ["tts", "provider.modelTts"],
              ["embeddings", "provider.modelEmbeddings"],
            ] as const
          ).map(([campo, etiqueta]) => (
            <div key={campo}>
              <label htmlFor={`provider-model-${campo}`} className="mb-1 block text-xs text-slate-400">
                {t(etiqueta)}
              </label>
              <input
                id={`provider-model-${campo}`}
                type="text"
                value={modelos[campo]}
                onChange={(event) => cambiarModelo(campo, event.target.value)}
                className={CAMPO}
                disabled={enviando}
                spellCheck={false}
              />
            </div>
          ))}
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          {(
            [
              ["es", "provider.voiceEs"],
              ["en", "provider.voiceEn"],
            ] as const
          ).map(([idioma, etiqueta]) => (
            <div key={idioma}>
              <label
                htmlFor={`provider-voice-${idioma}`}
                className="mb-1 block text-xs text-slate-400"
              >
                {t(etiqueta)}
              </label>
              <input
                id={`provider-voice-${idioma}`}
                type="text"
                value={voces[idioma]}
                onChange={(event) => cambiarVoz(idioma, event.target.value)}
                className={CAMPO}
                disabled={enviando}
                spellCheck={false}
              />
            </div>
          ))}
        </div>
        {preset === "openai" && (
          <label className="flex items-start gap-2 text-sm text-slate-300">
            <input
              type="checkbox"
              checked={busquedaNativa}
              onChange={(event) => setBusquedaNativa(event.target.checked)}
              className="mt-0.5 h-4 w-4 accent-cyan-300"
              disabled={enviando}
            />
            {t("provider.nativeSearch")}
          </label>
        )}
      </fieldset>

      <fieldset>
        <legend className={ETIQUETA}>{t("provider.persistence")}</legend>
        <div className="flex flex-col gap-2 sm:flex-row sm:gap-6">
          {(
            [
              ["pestana", "provider.persistenceTab"],
              ["navegador", "provider.persistenceBrowser"],
            ] as const
          ).map(([opcion, etiqueta]) => (
            <label key={opcion} className="flex items-center gap-2 text-sm text-slate-300">
              <input
                type="radio"
                name="provider-persistence"
                value={opcion}
                checked={persistencia === opcion}
                onChange={() => setPersistencia(opcion)}
                className="h-4 w-4 accent-cyan-300"
                disabled={enviando}
              />
              {t(etiqueta)}
            </label>
          ))}
        </div>
      </fieldset>

      {errorCodigo !== null && (
        <p
          role="alert"
          className="rounded-xl border border-rose-400/30 bg-rose-400/10 px-3 py-2 text-sm text-rose-200"
        >
          {mensajeDeError(errorCodigo)}
        </p>
      )}

      <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
        {modo === "ajustes" && onCancelar !== undefined && (
          <button type="button" onClick={onCancelar} disabled={enviando} className={BOTON_SECUNDARIO}>
            {t("provider.cancel")}
          </button>
        )}
        <button
          type="submit"
          disabled={enviando || apiKey.trim() === ""}
          className="rounded-xl bg-gradient-to-r from-cyan-300 to-indigo-400 px-5 py-2.5 text-sm font-semibold text-slate-950 shadow-[0_0_30px_-8px_rgba(34,211,238,0.8)] transition hover:brightness-110 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {enviando
            ? t(modo === "onboarding" ? "provider.submitting" : "provider.saving")
            : t(modo === "onboarding" ? "provider.submit" : "provider.save")}
        </button>
      </div>
    </form>
  );
}
