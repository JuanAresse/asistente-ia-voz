export type Grabacion = { blob: Blob; mime: string };

export type CodigoErrorMicrofono = "permiso_microfono_denegado" | "microfono_no_disponible";

export class ErrorMicrofono extends Error {
  readonly codigo: CodigoErrorMicrofono;

  constructor(codigo: CodigoErrorMicrofono) {
    super(codigo);
    this.name = "ErrorMicrofono";
    this.codigo = codigo;
  }
}

export function codigoErrorMicrofono(error: unknown): CodigoErrorMicrofono {
  const nombre = error instanceof Error ? error.name : "";
  if (nombre === "NotAllowedError" || nombre === "SecurityError" || nombre === "PermissionDeniedError") {
    return "permiso_microfono_denegado";
  }
  return "microfono_no_disponible";
}

function crearContextoAudio(): AudioContext | null {
  const ctor =
    window.AudioContext ??
    (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (ctor === undefined) {
    return null;
  }
  return new ctor();
}

export class CapturaMicrofono {
  private stream: MediaStream | null = null;
  private grabador: MediaRecorder | null = null;
  private trozos: Blob[] = [];
  private analizador: AnalyserNode | null = null;
  private contexto: AudioContext | null = null;
  private datosNivel: Uint8Array<ArrayBuffer> | null = null;

  get grabando(): boolean {
    return this.grabador !== null;
  }

  async iniciarGrabacion(): Promise<void> {
    if (this.grabador !== null) {
      return;
    }
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
    } catch (error) {
      throw new ErrorMicrofono(codigoErrorMicrofono(error));
    }
    this.stream = stream;
    this.prepararAnalizador(stream);
    const preferido = "audio/webm;codecs=opus";
    const soportado =
      typeof MediaRecorder.isTypeSupported === "function" &&
      MediaRecorder.isTypeSupported(preferido);
    const grabador = soportado
      ? new MediaRecorder(stream, { mimeType: preferido })
      : new MediaRecorder(stream);
    this.trozos = [];
    grabador.ondataavailable = (evento) => {
      if (evento.data.size > 0) {
        this.trozos.push(evento.data);
      }
    };
    this.grabador = grabador;
    grabador.start();
  }

  async detenerGrabacion(): Promise<Grabacion> {
    const grabador = this.grabador;
    if (grabador === null) {
      throw new Error("No hay grabación activa");
    }
    const blob = await new Promise<Blob>((resolve) => {
      grabador.onstop = () => {
        resolve(new Blob(this.trozos, { type: grabador.mimeType || "audio/webm" }));
      };
      grabador.stop();
    });
    this.grabador = null;
    this.trozos = [];
    this.liberar();
    const mime = (blob.type || "audio/webm").split(";")[0] ?? "audio/webm";
    return { blob, mime };
  }

  async cancelarGrabacion(): Promise<void> {
    const grabador = this.grabador;
    this.grabador = null;
    this.trozos = [];
    if (grabador !== null && grabador.state !== "inactive") {
      await new Promise<void>((resolve) => {
        grabador.onstop = () => resolve();
        grabador.stop();
      });
    }
    this.liberar();
  }

  nivel(): number {
    if (this.analizador === null || this.datosNivel === null) {
      return 0;
    }
    this.analizador.getByteTimeDomainData(this.datosNivel);
    let suma = 0;
    for (const valor of this.datosNivel) {
      const normalizado = (valor - 128) / 128;
      suma += normalizado * normalizado;
    }
    return Math.min(1, Math.sqrt(suma / this.datosNivel.length) * 3.5);
  }

  private prepararAnalizador(stream: MediaStream): void {
    this.contexto = crearContextoAudio();
    if (this.contexto === null) {
      return;
    }
    const fuente = this.contexto.createMediaStreamSource(stream);
    const analizador = this.contexto.createAnalyser();
    analizador.fftSize = 512;
    fuente.connect(analizador);
    this.analizador = analizador;
    this.datosNivel = new Uint8Array(new ArrayBuffer(analizador.fftSize));
  }

  private liberar(): void {
    for (const pista of this.stream?.getTracks() ?? []) {
      pista.stop();
    }
    this.stream = null;
    this.analizador = null;
    this.datosNivel = null;
    if (this.contexto !== null) {
      void this.contexto.close().catch(() => undefined);
      this.contexto = null;
    }
  }
}

type ElementoAudio = { seq: number; buffer: AudioBuffer };

export class ReproductorAudio {
  private contexto: AudioContext | null = null;
  private cola: ElementoAudio[] = [];
  private sonando: AudioBufferSourceNode | null = null;
  private enReproduccion = false;
  private alReproducir: ((seq: number) => void) | null = null;

  configurar(alReproducir: (seq: number) => void): void {
    this.alReproducir = alReproducir;
  }

  private obtenerContexto(): AudioContext {
    if (this.contexto === null) {
      const contexto = crearContextoAudio();
      if (contexto === null) {
        throw new Error("Web Audio no está disponible");
      }
      this.contexto = contexto;
    }
    return this.contexto;
  }

  async encolar(seq: number, datos: ArrayBuffer): Promise<void> {
    const contexto = this.obtenerContexto();
    const buffer = await contexto.decodeAudioData(datos.slice(0));
    this.cola.push({ seq, buffer });
    this.cola.sort((a, b) => a.seq - b.seq);
    if (!this.enReproduccion) {
      this.reproducirSiguiente();
    }
  }

  detener(): void {
    this.cola = [];
    if (this.sonando !== null) {
      this.sonando.onended = null;
      try {
        this.sonando.stop();
      } catch {
        // La fuente ya había terminado.
      }
      this.sonando = null;
    }
    this.enReproduccion = false;
  }

  private reproducirSiguiente(): void {
    const siguiente = this.cola.shift();
    if (siguiente === undefined) {
      this.enReproduccion = false;
      return;
    }
    const contexto = this.obtenerContexto();
    if (contexto.state === "suspended") {
      void contexto.resume();
    }
    const fuente = contexto.createBufferSource();
    fuente.buffer = siguiente.buffer;
    fuente.connect(contexto.destination);
    fuente.onended = () => {
      this.sonando = null;
      this.alReproducir?.(siguiente.seq);
      this.reproducirSiguiente();
    };
    this.enReproduccion = true;
    this.sonando = fuente;
    fuente.start();
  }
}
