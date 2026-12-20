export function readStorage(key: string, storage: Storage = window.localStorage): string | null {
  try {
    return storage.getItem(key);
  } catch {
    return null;
  }
}

export function writeStorage(
  key: string,
  value: string,
  storage: Storage = window.localStorage,
): void {
  try {
    storage.setItem(key, value);
  } catch {
    // Sin almacenamiento disponible: el valor vive solo en esta pestaña.
  }
}

export function removeStorage(key: string, storage: Storage = window.localStorage): void {
  try {
    storage.removeItem(key);
  } catch {
    // Sin almacenamiento disponible: no hay nada que borrar.
  }
}
