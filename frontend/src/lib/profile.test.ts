import { describe, expect, it } from "vitest";

import { getOrCreateProfileId, isValidProfileId } from "./profile";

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

describe("getOrCreateProfileId", () => {
  it("generates and persists a UUID on first use", () => {
    const storage = memoryStorage();

    const id = getOrCreateProfileId(storage);

    expect(isValidProfileId(id)).toBe(true);
    expect(storage.getItem("vox.perfil_id")).toBe(id);
  });

  it("reuses the stored id on later visits", () => {
    const storage = memoryStorage();

    const first = getOrCreateProfileId(storage);

    expect(getOrCreateProfileId(storage)).toBe(first);
  });

  it("replaces a corrupted stored value with a fresh id", () => {
    const storage = memoryStorage();
    storage.setItem("vox.perfil_id", "no-es-un-uuid");

    const id = getOrCreateProfileId(storage);

    expect(isValidProfileId(id)).toBe(true);
    expect(storage.getItem("vox.perfil_id")).toBe(id);
  });
});
