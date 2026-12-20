export const RECONEXION_BASE_MS = 1000;
export const RECONEXION_MAX_MS = 15000;

/** Espera exponencial (1 s, 2 s, 4 s, 8 s, 15 s como tope) para reintentos de WebSocket. */
export function retrasoReconexion(intento: number): number {
  const indice = Math.max(0, Math.floor(intento));
  return Math.min(RECONEXION_MAX_MS, RECONEXION_BASE_MS * 2 ** Math.min(indice, 10));
}
