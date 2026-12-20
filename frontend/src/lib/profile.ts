export const PERFIL_STORAGE_KEY = "vox.perfil_id";

const UUID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

export function isValidProfileId(value: string): boolean {
  return UUID_PATTERN.test(value);
}

export function getOrCreateProfileId(
  storage: Storage = window.localStorage,
  generate: () => string = () => crypto.randomUUID(),
): string {
  let stored: string | null = null;
  try {
    stored = storage.getItem(PERFIL_STORAGE_KEY);
  } catch {
    stored = null;
  }
  if (stored !== null && isValidProfileId(stored)) {
    return stored;
  }
  const id = generate();
  try {
    storage.setItem(PERFIL_STORAGE_KEY, id);
  } catch {
    // Sin almacenamiento disponible: el Perfil vive solo en esta pestaña.
  }
  return id;
}
