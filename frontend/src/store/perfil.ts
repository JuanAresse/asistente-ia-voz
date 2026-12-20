import { create } from "zustand";

import {
  guardarPerfilId,
  normalizarPerfilId,
  obtenerOCrearPerfilId,
} from "../lib/profile";

type EstadoPerfil = {
  perfilId: string | null;
  iniciarPerfil: () => string;
  restaurarPerfil: (id: string) => boolean;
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
  restaurarPerfil: (id) => {
    const normalizado = normalizarPerfilId(id);
    if (normalizado === null) {
      return false;
    }
    guardarPerfilId(normalizado);
    set({ perfilId: normalizado });
    return true;
  },
}));
