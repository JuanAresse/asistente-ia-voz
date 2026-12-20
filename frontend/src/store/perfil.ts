import { create } from "zustand";

import { obtenerOCrearPerfilId } from "../lib/profile";

type EstadoPerfil = {
  perfilId: string | null;
  iniciarPerfil: () => string;
};

export const usePerfilStore = create<EstadoPerfil>((set, get) => ({
  perfilId: null,
  iniciarPerfil: () => {
    const actual = get().perfilId;
    if (actual !== null) {
      return actual;
    }
    const id = obtenerOCrearPerfilId();
    set({ perfilId: id });
    return id;
  },
}));
