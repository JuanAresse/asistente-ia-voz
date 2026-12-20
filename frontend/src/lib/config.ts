const API_URL = ((import.meta.env.VITE_API_URL as string | undefined) ?? "").replace(/\/+$/, "");
const WS_URL = ((import.meta.env.VITE_WS_URL as string | undefined) ?? "").replace(/\/+$/, "");

/** URL absoluta o relativa para la API REST (en local se usa el proxy de Vite/Nginx). */
export function urlApi(ruta: string): string {
  return `${API_URL}${ruta}`;
}

/** URL del WebSocket de conversación (mismo origen en local; explícita en producción). */
export function urlWebSocket(ruta: string): string {
  if (WS_URL !== "") {
    return `${WS_URL}${ruta}`;
  }
  const esquema = window.location.protocol === "https:" ? "wss" : "ws";
  return `${esquema}://${window.location.host}${ruta}`;
}
