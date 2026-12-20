import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { ApiError } from "../lib/api";
import {
  CODIGOS_ERROR_PROVEEDOR,
  construirConfig,
  validarProveedor,
  type CapacidadesProveedor,
  type CodigoErrorProveedor,
  type DeclaracionCapacidades,
  type ModelosProveedor,
  type PresetProveedor,
  type ProveedorConfig,
  type ProveedorDefaults,
  type VocesProveedor,
} from "../lib/proveedor";
import type { PersistenciaProveedor } from "../store/proveedor";
import { BOTON_PRIMARIO, BOTON_SECUNDARIO, CAMPO, ETIQUETA } from "./estilos";

type Props = {
  defaults: ProveedorDefaults;
  configInicial?: ProveedorConfig | null;
  persistenciaInicial?: PersistenciaProveedor;
  modo: "onboarding" | "ajustes";
  onGuardado: (
    config: ProveedorConfig,
    persistencia: PersistenciaProveedor,
    capacidades: CapacidadesProveedor,
  ) => void;
  onCancelar?: () => void;
};

type CodigoMostrado = CodigoErrorProveedor | "error_desconocido";

const DECLARACION_INICIAL: DeclaracionCapacidades = { stt: false, tts: false, embeddings: false };

function esCodigoConocido(code: string): code is CodigoErrorProveedor {
  return (CODIGOS_ERROR_PROVEEDOR as readonly string[]).includes(code);
}

function CampoTexto({
  id,
  etiqueta,
  valor,
  onCambio,
  deshabilitado,
}: {
  id: string;
  etiqueta: string;
  valor: string;
  onCambio: (valor: string) => void;
  deshabilitado: boolean;
}) {
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-xs text-slate-400">
        {etiqueta}
      </label>
      <input
        id={id}
        type="text"
        value={valor}
        onChange={(event) => onCambio(event.target.value)}
        className={CAMPO}
        disabled={deshabilitado}
        spellCheck={false}
      />
    </div>
  );
}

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
  const [clave, setClave] = useState(configInicial?.clave ?? "");
  const [modelos, setModelos] = useState<ModelosProveedor>(configInicial?.modelos ?? defaults.modelos);
  const [voces, setVoces] = useState<VocesProveedor>(configInicial?.voces ?? defaults.voces);
  const [busquedaNativa, setBusquedaNativa] = useState(
    configInicial?.usar_busqueda_web_nativa ?? defaults.usar_busqueda_web_nativa,
  );
  const [capacidadesDeclaradas, setCapacidadesDeclaradas] = useState<DeclaracionCapacidades>(
    configInicial?.capacidades_declaradas ?? DECLARACION_INICIAL,
  );
  const [persistencia, setPersistencia] = useState<PersistenciaProveedor>(persistenciaInicial);
  const [error, setError] = useState<{
    codigo: CodigoMostrado;
    retryAfter: number | null;
  } | null>(null);
  const [enviando, setEnviando] = useState(false);

  const cambiarModelo = (campo: keyof ModelosProveedor, valor: string) => {
    setModelos((actuales) => ({ ...actuales, [campo]: valor }));
  };

  const cambiarVoz = (campo: keyof VocesProveedor, valor: string) => {
    setVoces((actuales) => ({ ...actuales, [campo]: valor }));
  };

  const cambiarDeclarada = (campo: keyof DeclaracionCapacidades, valor: boolean) => {
    setCapacidadesDeclaradas((actuales) => ({ ...actuales, [campo]: valor }));
  };

  const enviar = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    setEnviando(true);
    const config = construirConfig({
      preset,
      baseUrlCustom,
      clave,
      modelos,
      voces,
      busquedaNativa,
      capacidadesDeclaradas,
    });
    try {
      const resultado = await validarProveedor(config);
      onGuardado(config, persistencia, resultado.capacidades);
    } catch (fallo) {
      const codigoMostrado: CodigoMostrado =
        fallo instanceof ApiError && esCodigoConocido(fallo.code)
          ? fallo.code
          : "error_desconocido";
      setError({
        codigo: codigoMostrado,
        retryAfter: fallo instanceof ApiError ? fallo.retryAfter : null,
      });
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

      {preset === "custom" && (
        <fieldset className="space-y-2">
          <legend className={ETIQUETA}>{t("provider.declaredCapabilities")}</legend>
          <div className="grid gap-2 sm:grid-cols-3">
            {(
              [
                ["stt", "provider.declaredStt"],
                ["tts", "provider.declaredTts"],
                ["embeddings", "provider.declaredEmbeddings"],
              ] as const
            ).map(([campo, etiqueta]) => (
              <label key={campo} className="flex items-center gap-2 text-sm text-slate-300">
                <input
                  type="checkbox"
                  checked={capacidadesDeclaradas[campo]}
                  onChange={(event) => cambiarDeclarada(campo, event.target.checked)}
                  className="h-4 w-4 accent-cyan-300"
                  disabled={enviando}
                />
                {t(etiqueta)}
              </label>
            ))}
          </div>
        </fieldset>
      )}

      <div>
        <label htmlFor="provider-clave" className={ETIQUETA}>
          {t("provider.clave")}
        </label>
        <input
          id="provider-clave"
          type="password"
          autoComplete="off"
          spellCheck={false}
          value={clave}
          onChange={(event) => setClave(event.target.value)}
          placeholder={t("provider.clavePlaceholder")}
          className={CAMPO}
          disabled={enviando}
        />
        <p className="mt-1.5 text-xs text-slate-400">{t("provider.claveHint")}</p>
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
            <CampoTexto
              key={campo}
              id={`provider-model-${campo}`}
              etiqueta={t(etiqueta)}
              valor={modelos[campo]}
              onCambio={(valor) => cambiarModelo(campo, valor)}
              deshabilitado={enviando}
            />
          ))}
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          {(
            [
              ["es", "provider.voiceEs"],
              ["en", "provider.voiceEn"],
            ] as const
          ).map(([idioma, etiqueta]) => (
            <CampoTexto
              key={idioma}
              id={`provider-voice-${idioma}`}
              etiqueta={t(etiqueta)}
              valor={voces[idioma]}
              onCambio={(valor) => cambiarVoz(idioma, valor)}
              deshabilitado={enviando}
            />
          ))}
        </div>
        {preset === "openai" ? (
          <div>
            <label
              htmlFor="provider-native-search"
              className="flex items-start gap-2 text-sm text-slate-300"
            >
              <input
                id="provider-native-search"
                type="checkbox"
                checked={busquedaNativa}
                onChange={(event) => setBusquedaNativa(event.target.checked)}
                aria-describedby="provider-native-search-hint"
                className="mt-0.5 h-4 w-4 accent-cyan-300"
                disabled={enviando}
              />
              <span>{t("provider.nativeSearch")}</span>
            </label>
            <p id="provider-native-search-hint" className="mt-1 pl-6 text-xs text-slate-400">
              {t("provider.nativeSearchHint")}
            </p>
          </div>
        ) : (
          <p className="text-xs text-slate-400">{t("provider.nativeSearchCustomNote")}</p>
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

      {error !== null && (
        <p
          role="alert"
          className="rounded-xl border border-rose-400/30 bg-rose-400/10 px-3 py-2 text-sm text-rose-200"
        >
          {t(
            error.codigo === "error_desconocido"
              ? "provider.errors.error_desconocido"
              : `provider.errors.${error.codigo}`,
            { segundos: error.retryAfter ?? 5 },
          )}
        </p>
      )}

      <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
        {modo === "ajustes" && onCancelar !== undefined && (
          <button type="button" onClick={onCancelar} disabled={enviando} className={BOTON_SECUNDARIO}>
            {t("provider.cancel")}
          </button>
        )}
        <button type="submit" disabled={enviando || clave.trim() === ""} className={BOTON_PRIMARIO}>
          {enviando
            ? t(modo === "onboarding" ? "provider.submitting" : "provider.saving")
            : t(modo === "onboarding" ? "provider.submit" : "provider.save")}
        </button>
      </div>
    </form>
  );
}
