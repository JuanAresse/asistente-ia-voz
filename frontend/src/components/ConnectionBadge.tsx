import { useTranslation } from "react-i18next";

export type ConnectionState = "connecting" | "connected" | "reconnecting" | "error";

export function ConnectionBadge({ state }: { state: ConnectionState }) {
  const { t } = useTranslation();
  const tone =
    state === "connected"
      ? "bg-emerald-400 shadow-[0_0_12px_rgba(52,211,153,0.8)]"
      : state === "error"
        ? "bg-rose-400 shadow-[0_0_12px_rgba(251,113,133,0.8)]"
        : "bg-amber-300 shadow-[0_0_12px_rgba(252,211,77,0.8)] motion-safe:animate-pulse";
  return (
    <span
      data-testid="connection-status"
      role="status"
      aria-live="polite"
      className="inline-flex items-center gap-2 text-xs text-slate-400"
    >
      <span aria-hidden="true" className={`h-1.5 w-1.5 rounded-full ${tone}`} />
      {t(`connection.${state}`)}
    </span>
  );
}
