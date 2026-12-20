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
  if (
    nombre === "NotAllowedError" ||
    nombre === "SecurityError" ||
    nombre === "PermissionDeniedError"
  ) {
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

function mimePreferido(): string {
  const preferido = "audio/webm;codecs=opus";
  if (typeof MediaRecorder.isTypeSupported === "function" && MediaRecorder.isTypeSupported(preferido)) {
    return preferido;
  }
  return "";
}

type TrozoEnBuffer = { blob: Blob; tiempo: number };

const MAX_TROZOS_BUFFER = 100;
const INTERVALO_TROZO_MS = 100;

export class CapturaMicrofono {
  private stream: MediaStream | null = null;
  private grabador: MediaRecorder | null = null;
  private trozos: Blob[] = [];
  private analizador: AnalyserNode | null = null;
  private contexto: AudioContext | null = null;
  private datosNivel: Uint8Array<ArrayBuffer> | null = null;
  private modoContinuo = false;
  private bufferContinuo: TrozoEnBuffer[] = [];
  private mimeContinuo = "audio/webm";

  get grabando(): boolean {
    return this.grabador !== null;
  }

  get escuchandoContinuo(): boolean {
    return this.modoContinuo;
  }

  async iniciarGrabacion(): Promise<void> {
    if (this.grabador !== null) {
      return;
    }
    const stream = await this.asegurarStream();
    const grabador = this.crearGrabador(stream);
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

  /** Manos libres: mantiene el micrófono abierto y acumula trozos con marca de tiempo. */
  async iniciarEscuchaContinua(): Promise<void> {
    if (this.modoContinuo) {
      return;
    }
    const stream = await this.asegurarStream();
    const grabador = this.crearGrabador(stream);
    this.mimeContinuo = (grabador.mimeType || "audio/webm").split(";")[0] ?? "audio/webm";
    this.bufferContinuo = [];
    grabador.ondataavailable = (evento) => {
      if (evento.data.size > 0) {
        this.bufferContinuo.push({ blob: evento.data, tiempo: Date.now() });
        if (this.bufferContinuo.length > MAX_TROZOS_BUFFER) {
          this.bufferContinuo.splice(0, this.bufferContinuo.length - MAX_TROZOS_BUFFER);
        }
      }
    };
    this.grabador = grabador;
    this.modoContinuo = true;
    grabador.start(INTERVALO_TROZO_MS);
  }

  /** Devuelve el audio acumulado desde `desdeMs` menos el pre-roll configurado. */
  tomarGrabacion(desdeMs: number, prerollMs: number): Grabacion | null {
    if (!this.modoContinuo) {
      return null;
    }
    const limite = desdeMs - prerollMs;
    const trozos = this.bufferContinuo
      .filter((trozo) => trozo.tiempo >= limite)
      .map((trozo) => trozo.blob);
    if (trozos.length === 0) {
      return null;
    }
    return { blob: new Blob(trozos, { type: this.mimeContinuo }), mime: this.mimeContinuo };
  }

  async detenerEscuchaContinua(): Promise<void> {
    if (!this.modoContinuo) {
      this.liberar();
      return;
    }
    this.modoContinuo = false;
    const grabador = this.grabador;
    this.grabador = null;
    this.bufferContinuo = [];
    if (grabador !== null && grabador.state !== "inactive") {
      await new Promise<void>((resolve) => {
        grabador.onstop = () => resolve();
        grabador.stop();
      });
    }
    this.liberar();
  }

  async cancelarGrabacion(): Promise<void> {
    if (this.modoContinuo) {
      return;
    }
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

  private async asegurarStream(): Promise<MediaStream> {
    if (this.stream !== null) {
      return this.stream;
    }
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
    } catch (error) {
      throw new ErrorMicrofono(codigoErrorMicrofono(error));
    }
    this.prepararAnalizador(this.stream);
    return this.stream;
  }

  private crearGrabador(stream: MediaStream): MediaRecorder {
    const mime = mimePreferido();
    return mime !== "" ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream);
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

export type ResultadoAudioAviso = "audio" | "tono" | "sin_audio";

/** Reproduce el audio de un Aviso o, si no hay audio o falla, un tono de aviso. */
export class ReproductorAvisos {
  private contexto: AudioContext | null = null;
  private fuente: AudioBufferSourceNode | null = null;
  private osciladores: OscillatorNode[] = [];

  private obtenerContexto(): AudioContext | null {
    if (this.contexto !== null) {
      return this.contexto;
    }
    try {
      this.contexto = crearContextoAudio();
    } catch {
      this.contexto = null;
    }
    return this.contexto;
  }

  async reproducir(datos: ArrayBuffer | null): Promise<ResultadoAudioAviso> {
    const contexto = this.obtenerContexto();
    if (contexto === null) {
      return "sin_audio";
    }
    if (contexto.state === "suspended" && typeof contexto.resume === "function") {
      try {
        await contexto.resume();
      } catch {
        // Se intenta reproducir igualmente.
      }
    }
    if (datos !== null && datos.byteLength > 0) {
      try {
        const buffer = await contexto.decodeAudioData(datos.slice(0));
        this.detener();
        const fuente = contexto.createBufferSource();
        fuente.buffer = buffer;
        fuente.connect(contexto.destination);
        fuente.start();
        this.fuente = fuente;
        return "audio";
      } catch {
        // Si el audio no se puede decodificar, se usa el tono de respaldo.
      }
    }
    try {
      this.detener();
      this.reproducirTono(contexto);
      return "tono";
    } catch {
      return "sin_audio";
    }
  }

  private reproducirTono(contexto: AudioContext): void {
    const ahora = contexto.currentTime;
    const tonos = [880, 1174.66];
    tonos.forEach((frecuencia, indice) => {
      const oscilador = contexto.createOscillator();
      const ganancia = contexto.createGain();
      oscilador.type = "sine";
      oscilador.frequency.value = frecuencia;
      const inicio = ahora + indice * 0.22;
      const fin = inicio + 0.16;
      ganancia.gain.setValueAtTime(0.0001, inicio);
      ganancia.gain.exponentialRampToValueAtTime(0.2, inicio + 0.02);
      ganancia.gain.exponentialRampToValueAtTime(0.0001, fin);
      oscilador.connect(ganancia);
      ganancia.connect(contexto.destination);
      oscilador.start(inicio);
      oscilador.stop(fin + 0.02);
      this.osciladores.push(oscilador);
    });
  }

  detener(): void {
    if (this.fuente !== null) {
      try {
        this.fuente.stop();
      } catch {
        // La fuente ya había terminado.
      }
      this.fuente = null;
    }
    for (const oscilador of this.osciladores) {
      try {
        oscilador.stop();
      } catch {
        // El oscilador ya había terminado.
      }
    }
    this.osciladores = [];
  }

  cerrar(): void {
    this.detener();
    if (this.contexto !== null) {
      void this.contexto.close().catch(() => undefined);
      this.contexto = null;
    }
  }
}
