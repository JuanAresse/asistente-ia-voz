import type {
  CapacidadesProveedor,
  ProveedorConfig,
  ProveedorDefaults,
  ValidacionProveedor,
} from "../lib/proveedor";

export const perfil = {
  id: "7c1c0e1e-2a55-4d0e-9e6a-0d1f2b3c4d5e",
  idioma_preferido: "es",
  creado_en: "2026-12-19T00:00:00Z",
};

export const defaultsCliente: ProveedorDefaults = {
  clave_origen: "cliente",
  preset: "openai",
  base_url: "https://api.openai.com/v1",
  modelos: {
    chat: "gpt-4o-mini",
    stt: "gpt-4o-mini-transcribe",
    tts: "gpt-4o-mini-tts",
    embeddings: "text-embedding-3-small",
  },
  voces: { es: "nova", en: "alloy" },
  usar_busqueda_web_nativa: true,
};

export const configGuardada: ProveedorConfig = {
  preset: "openai",
  base_url: null,
  clave: "sk-guardada-123",
  modelos: { ...defaultsCliente.modelos },
  voces: { ...defaultsCliente.voces },
  usar_busqueda_web_nativa: true,
  capacidades_declaradas: { stt: false, tts: false, embeddings: false },
};

export const capacidadesCompletas: CapacidadesProveedor = {
  chat: true,
  stt: true,
  tts: true,
  embeddings: true,
  busqueda_web_nativa: true,
};

export const validacionOk: ValidacionProveedor = {
  valida: true,
  capacidades: capacidadesCompletas,
};

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}
