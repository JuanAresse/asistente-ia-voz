import { useEffect, useRef, type RefObject } from "react";

const SELECTOR_ENFOCABLES = [
  "a[href]",
  "button:not([disabled])",
  "input:not([disabled])",
  "select:not([disabled])",
  "textarea:not([disabled])",
  "[tabindex]:not([tabindex='-1'])",
].join(",");

/** Mantiene el foco dentro de un diálogo modal, lo enfoca al abrir y lo devuelve al cerrar. */
export function useDialogoAccesible(
  ref: RefObject<HTMLElement | null>,
  onCerrar: () => void,
): void {
  const onCerrarRef = useRef(onCerrar);

  useEffect(() => {
    onCerrarRef.current = onCerrar;
  }, [onCerrar]);

  useEffect(() => {
    const elemento = ref.current;
    const anterior = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const enfocables = (): HTMLElement[] =>
      Array.from(elemento?.querySelectorAll<HTMLElement>(SELECTOR_ENFOCABLES) ?? []);

    const primero = enfocables()[0];
    (primero ?? elemento)?.focus({ preventScroll: true });

    const alPulsar = (evento: KeyboardEvent) => {
      if (evento.key === "Escape") {
        evento.preventDefault();
        onCerrarRef.current();
        return;
      }
      if (evento.key !== "Tab" || elemento === null) {
        return;
      }
      const lista = enfocables();
      if (lista.length === 0) {
        evento.preventDefault();
        elemento.focus({ preventScroll: true });
        return;
      }
      const primerEnfocable = lista[0];
      const ultimoEnfocable = lista[lista.length - 1];
      const activo = document.activeElement;
      const fueraDelDialogo = activo === null || !elemento.contains(activo);
      if (evento.shiftKey && (activo === primerEnfocable || fueraDelDialogo)) {
        evento.preventDefault();
        ultimoEnfocable?.focus({ preventScroll: true });
      } else if (!evento.shiftKey && (activo === ultimoEnfocable || fueraDelDialogo)) {
        evento.preventDefault();
        primerEnfocable?.focus({ preventScroll: true });
      }
    };

    document.addEventListener("keydown", alPulsar);
    return () => {
      document.removeEventListener("keydown", alPulsar);
      anterior?.focus({ preventScroll: true });
    };
  }, [ref]);
}
