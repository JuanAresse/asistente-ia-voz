import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import "./i18n";
import { Cockpit } from "./components/Cockpit";
import { OnboardingProveedor } from "./components/OnboardingProveedor";
import { PantallaCargando, PantallaError } from "./components/PantallasEstado";
import { obtenerDefaultsProveedor } from "./lib/proveedor";
import { useProveedorStore } from "./store/proveedor";

function VoxApp() {
  const { t } = useTranslation();
  const hidratado = useProveedorStore((state) => state.hidratado);
  const config = useProveedorStore((state) => state.config);
  const cargar = useProveedorStore((state) => state.cargar);
  const guardar = useProveedorStore((state) => state.guardar);

  useEffect(() => {
    cargar();
  }, [cargar]);

  const defaultsQuery = useQuery({
    queryKey: ["proveedor", "defaults"],
    queryFn: ({ signal }) => obtenerDefaultsProveedor(signal),
    retry: 1,
  });

  if (defaultsQuery.isError) {
    return (
      <PantallaError
        mensaje={t("startup.error")}
        boton={t("startup.retry")}
        onReintentar={() => void defaultsQuery.refetch()}
      />
    );
  }
  if (!hidratado || defaultsQuery.data === undefined) {
    return <PantallaCargando etiqueta={t("common.loading")} />;
  }
  const defaults = defaultsQuery.data;
  if (defaults.clave_origen === "cliente" && config === null) {
    return <OnboardingProveedor defaults={defaults} onGuardado={guardar} />;
  }
  return <Cockpit defaults={defaults} />;
}

export function App() {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: { queries: { refetchOnWindowFocus: false } },
      }),
  );

  return (
    <QueryClientProvider client={queryClient}>
      <VoxApp />
    </QueryClientProvider>
  );
}
