import { describe, expect, it } from "vitest";

import {
  RECONEXION_BASE_MS,
  RECONEXION_MAX_MS,
  retrasoReconexion,
} from "./reconexion";

describe("retrasoReconexion", () => {
  it("crece exponencialmente y se corta en el máximo", () => {
    expect(RECONEXION_BASE_MS).toBe(1000);
    expect(retrasoReconexion(0)).toBe(1000);
    expect(retrasoReconexion(1)).toBe(2000);
    expect(retrasoReconexion(2)).toBe(4000);
    expect(retrasoReconexion(3)).toBe(8000);
    expect(retrasoReconexion(4)).toBe(RECONEXION_MAX_MS);
    expect(retrasoReconexion(99)).toBe(RECONEXION_MAX_MS);
    expect(retrasoReconexion(-3)).toBe(1000);
  });
});
