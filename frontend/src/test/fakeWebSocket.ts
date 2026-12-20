type DatosEnviados = string | ArrayBuffer | ArrayBufferView;

export class FakeWebSocket {
  static readonly CONNECTING = 0;
  static readonly OPEN = 1;
  static readonly CLOSING = 2;
  static readonly CLOSED = 3;
  static instancias: FakeWebSocket[] = [];

  readyState = FakeWebSocket.CONNECTING;
  binaryType = "blob";
  url: string;
  enviados: DatosEnviados[] = [];
  onopen: ((evento: Event) => void) | null = null;
  onmessage: ((evento: MessageEvent) => void) | null = null;
  onerror: ((evento: Event) => void) | null = null;
  onclose: ((evento: CloseEvent) => void) | null = null;

  constructor(url: string) {
    this.url = url;
    FakeWebSocket.instancias.push(this);
    queueMicrotask(() => {
      if (this.readyState !== FakeWebSocket.CONNECTING) {
        return;
      }
      this.readyState = FakeWebSocket.OPEN;
      this.onopen?.(new Event("open"));
    });
  }

  send(datos: DatosEnviados): void {
    this.enviados.push(datos);
    if (typeof datos !== "string") {
      return;
    }
    const mensaje = JSON.parse(datos) as { type?: string };
    if (mensaje.type === "session.init") {
      queueMicrotask(() => {
        this.emitir({
          type: "session.ready",
          capacidades: {
            chat: true,
            stt: true,
            tts: true,
            embeddings: true,
            busqueda_web_nativa: true,
          },
          clave_origen: "servidor",
        });
      });
    }
  }

  emitir(mensaje: unknown): void {
    this.onmessage?.(new MessageEvent("message", { data: JSON.stringify(mensaje) }));
  }

  close(): void {
    if (this.readyState === FakeWebSocket.CLOSED) {
      return;
    }
    this.readyState = FakeWebSocket.CLOSED;
    this.onclose?.(new CloseEvent("close"));
  }
}
