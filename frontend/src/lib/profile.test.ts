import { describe, expect, it } from "vitest";

import { CLAVE_PERFIL, esPerfilIdValido, obtenerOCrearPerfilId } from "./profile";

function memoryStorage(): Storage {
  const data = new Map<string, string>();
  return {
    get length() {
      return data.size;
    },
    clear: () => data.clear(),
    getItem: (key) => data.get(key) ?? null,
    key: (index) => Array.from(data.keys())[index] ?? null,
    removeItem: (key) => {
      data.delete(key);
    },
    setItem: (key, value) => {
      data.set(key, value);
    },
  };
}

describe("obtenerOCrearPerfilId", () => {
  it("generates and persists a UUID on first use", () => {
    const storage = memoryStorage();

    const id = obtenerOCrearPerfilId(storage);

    expect(esPerfilIdValido(id)).toBe(true);
    expect(storage.getItem(CLAVE_PERFIL)).toBe(id);
  });

  it("reuses the stored id on later visits", () => {
    const storage = memoryStorage();

    const first = obtenerOCrearPerfilId(storage);

    expect(obtenerOCrearPerfilId(storage)).toBe(first);
  });

  it("replaces a corrupted stored value with a fresh id", () => {
    const storage = memoryStorage();
    storage.setItem(CLAVE_PERFIL, "no-es-un-uuid");

    const id = obtenerOCrearPerfilId(storage);

    expect(esPerfilIdValido(id)).toBe(true);
    expect(storage.getItem(CLAVE_PERFIL)).toBe(id);
  });
});
