import { create } from "zustand";

import { getOrCreateProfileId } from "../lib/profile";

type SessionState = {
  perfilId: string | null;
  iniciarPerfil: () => string;
};

export const useSessionStore = create<SessionState>((set, get) => ({
  perfilId: null,
  iniciarPerfil: () => {
    const current = get().perfilId;
    if (current !== null) {
      return current;
    }
    const id = getOrCreateProfileId();
    set({ perfilId: id });
    return id;
  },
}));
