import { readStorage, writeStorage } from "./storage";

export const CLAVE_PERFIL = "vox.perfil_id";

const PATRON_UUID =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

export function esPerfilIdValido(valor: string): boolean {
  return PATRON_UUID.test(valor);
}

export function normalizarPerfilId(valor: string): string | null {
  const limpio = valor.trim().toLowerCase();
  return esPerfilIdValido(limpio) ? limpio : null;
}

export function guardarPerfilId(id: string, storage: Storage = window.localStorage): void {
  writeStorage(CLAVE_PERFIL, id, storage);
}

export function obtenerOCrearPerfilId(
  storage: Storage = window.localStorage,
  generar: () => string = () => crypto.randomUUID(),
): string {
  const guardado = readStorage(CLAVE_PERFIL, storage);
  if (guardado !== null && esPerfilIdValido(guardado)) {
    return guardado;
  }
  const id = generar();
  writeStorage(CLAVE_PERFIL, id, storage);
  return id;
}
