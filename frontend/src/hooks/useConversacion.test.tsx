import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { AvisoEntrante } from "../lib/avisos";
import { FakeWebSocket } from "../test/fakeWebSocket";
import { defaultsCliente } from "../test/fixtures";
import { useConversacion } from "./useConversacion";

const PERFIL = "7c1c0e1e-2a55-4d0e-9e6a-0d1f2b3c4d5e";
const CONVERSACION_INICIAL = "11111111-1111-4111-8111-111111111111";

async function vaciarMicrotareas(): Promise<void> {
  await act(async () => {
    await Promise.resolve();
    await Promise.resolve();
    await Promise.resolve();
  });
}

function initEnviado(socket: FakeWebSocket | undefined): Record<string, unknown> {
  const mensaje = socket?.enviados.find((enviado) => typeof enviado === "string");
  return JSON.parse(String(mensaje ?? "{}")) as Record<string, unknown>;
}

describe("useConversacion: reconexión del WebSocket", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    FakeWebSocket.instancias = [];
    FakeWebSocket.fallarSiguienteConexion = false;
    vi.stubGlobal("WebSocket", FakeWebSocket);
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("reconecta con espera exponencial, reanuda la sesión y evita conexiones duplicadas", async () => {
    const avisos: AvisoEntrante[] = [];
    const { result, unmount } = renderHook(() =>
      useConversacion({
        perfilId: PERFIL,
        idioma: "en",
        defaults: defaultsCliente,
        config: null,
        activo: true,
        modo: "pulsar_para_hablar",
        silencioCierreMs: 900,
        conversacionIdInicial: CONVERSACION_INICIAL,
        alRecibirAviso: (aviso) => avisos.push(aviso),
      }),
    );

    await vaciarMicrotareas();
    expect(FakeWebSocket.instancias).toHaveLength(1);
    expect(result.current.conexion).toBe("lista");
    expect(initEnviado(FakeWebSocket.instancias[0])).toMatchObject({
      type: "session.init",
      perfil_id: PERFIL,
      idioma: "en",
      conversacion_id: CONVERSACION_INICIAL,
    });

    act(() => {
      FakeWebSocket.instancias[0]?.emitir({
        type: "turn.accepted",
        turno_id: "turno-1",
        conversacion_id: "22222222-2222-4222-8222-222222222222",
      });
    });

    act(() => {
      FakeWebSocket.instancias[0]?.simularCorte();
    });
    expect(result.current.conexion).toBe("reconectando");

    // Primer reintento: 1 s. Se fuerza un fallo para comprobar la espera de 2 s.
    FakeWebSocket.fallarSiguienteConexion = true;
    await act(async () => {
      await vi.advanceTimersByTimeAsync(999);
    });
    expect(FakeWebSocket.instancias).toHaveLength(1);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1);
    });
    expect(FakeWebSocket.instancias).toHaveLength(2);
    await vaciarMicrotareas();
    expect(FakeWebSocket.instancias).toHaveLength(2);
    expect(result.current.conexion).toBe("reconectando");

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1999);
    });
    expect(FakeWebSocket.instancias).toHaveLength(2);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1);
    });
    expect(FakeWebSocket.instancias).toHaveLength(3);
    await vaciarMicrotareas();

    expect(result.current.conexion).toBe("lista");
    expect(initEnviado(FakeWebSocket.instancias[2])).toMatchObject({
      type: "session.init",
      perfil_id: PERFIL,
      idioma: "en",
      conversacion_id: "22222222-2222-4222-8222-222222222222",
    });

    // Un aviso entregado tras reconectar se procesa una sola vez.
    const aviso = {
      type: "aviso.due",
      aviso_id: "aviso-reconexion",
      tipo: "recordatorio",
      texto: "Llamar al dentista",
      estado: "entregado",
    };
    act(() => {
      FakeWebSocket.instancias[2]?.emitir(aviso);
      FakeWebSocket.instancias[2]?.emitir(aviso);
    });
    expect(avisos).toHaveLength(1);
    expect(avisos[0]).toMatchObject({ id: "aviso-reconexion", texto: "Llamar al dentista" });

    // Al desmontar se limpian los temporizadores pendientes.
    act(() => {
      FakeWebSocket.instancias[2]?.simularCorte();
    });
    expect(result.current.conexion).toBe("reconectando");
    unmount();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(20_000);
    });
    expect(FakeWebSocket.instancias).toHaveLength(3);
  });
});
