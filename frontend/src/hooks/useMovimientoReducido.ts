import { useEffect, useState } from "react";

const CONSULTA_MOVIMIENTO_REDUCIDO = "(prefers-reduced-motion: reduce)";

export function useMovimientoReducido(): boolean {
  const [reducido, setReducido] = useState(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
      return false;
    }
    return window.matchMedia(CONSULTA_MOVIMIENTO_REDUCIDO).matches;
  });

  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
      return;
    }
    const consulta = window.matchMedia(CONSULTA_MOVIMIENTO_REDUCIDO);
    const actualizar = () => setReducido(consulta.matches);
    actualizar();
    if (typeof consulta.addEventListener === "function") {
      consulta.addEventListener("change", actualizar);
      return () => consulta.removeEventListener("change", actualizar);
    }
    consulta.addListener?.(actualizar);
    return () => consulta.removeListener?.(actualizar);
  }, []);

  return reducido;
}
