import { MUESTRAS_POR_FRAME_VAD, TASA_MUESTREO_VAD, codificarWavPcm16, concatenarPcm } from "./pcm";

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

type AlRecibirFrame = (muestras: Float32Array, indiceFrame: number) => void;

function urlWorkletCaptura(): string {
  const base = import.meta.env.BASE_URL || "/";
  const normalizada = base.endsWith("/") ? base : `${base}/`;
  return new URL(`${normalizada}worklets/captura-pcm.worklet.js`, window.location.origin).href;
}

export class CapturaMicrofono {
  private stream: MediaStream | null = null;
  private contexto: AudioContext | null = null;
  private fuente: MediaStreamAudioSourceNode | null = null;
  private nodoCaptura: AudioWorkletNode | null = null;
  private silencio: GainNode | null = null;
  private analizador: AnalyserNode | null = null;
  private datosNivel: Uint8Array<ArrayBuffer> | null = null;
  private modoPtt = false;
  private modoContinuo = false;
  private trozosPtt: Float32Array[] = [];
  private alRecibirFrame: AlRecibirFrame | null = null;
  private indiceFrame = 0;

  get grabando(): boolean {
    return this.modoPtt || this.modoContinuo;
  }

  get escuchandoContinuo(): boolean {
    return this.modoContinuo;
  }

  async iniciarGrabacion(): Promise<void> {
    if (this.modoPtt) {
      return;
    }
    this.modoPtt = true;
    this.trozosPtt = [];
    this.indiceFrame = 0;
    try {
      await this.asegurarPipeline();
    } catch (error) {
      this.modoPtt = false;
      throw error;
    }
  }

  async detenerGrabacion(): Promise<Grabacion> {
    if (!this.modoPtt) {
      throw new Error("No hay grabación activa");
    }
    this.modoPtt = false;
    const muestras = concatenarPcm(this.trozosPtt);
    this.trozosPtt = [];
    if (!this.modoContinuo) {
      this.liberar();
    }
    return {
      blob: new Blob([codificarWavPcm16(muestras)], { type: "audio/wav" }),
      mime: "audio/wav",
    };
  }

  /** Manos libres: captura PCM 16 kHz continuo y entrega frames de 512 muestras. */
  async iniciarEscuchaContinua(alRecibirFrame?: AlRecibirFrame): Promise<void> {
    if (this.modoContinuo) {
      return;
    }
    this.modoContinuo = true;
    this.alRecibirFrame = alRecibirFrame ?? null;
    this.indiceFrame = 0;
    try {
      await this.asegurarPipeline();
    } catch (error) {
      this.modoContinuo = false;
      this.alRecibirFrame = null;
      throw error;
    }
  }

  async detenerEscuchaContinua(): Promise<void> {
    if (!this.modoContinuo) {
      if (!this.modoPtt) {
        this.liberar();
      }
      return;
    }
    this.modoContinuo = false;
    this.alRecibirFrame = null;
    if (!this.modoPtt) {
      this.liberar();
    }
  }

  async cancelarGrabacion(): Promise<void> {
    if (this.modoContinuo) {
      return;
    }
    this.modoPtt = false;
    this.trozosPtt = [];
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
    return this.stream;
  }

  private async asegurarPipeline(): Promise<void> {
    if (this.nodoCaptura !== null) {
      return;
    }
    const stream = await this.asegurarStream();
    const contexto = crearContextoAudio();
    if (contexto === null || contexto.audioWorklet === undefined) {
      this.liberar();
      throw new ErrorMicrofono("microfono_no_disponible");
    }
    this.contexto = contexto;
    try {
      if (contexto.state === "suspended") {
        await contexto.resume().catch(() => undefined);
      }
      await contexto.audioWorklet.addModule(urlWorkletCaptura());
      const fuente = contexto.createMediaStreamSource(stream);
      this.fuente = fuente;
      const analizador = contexto.createAnalyser();
      analizador.fftSize = 512;
      fuente.connect(analizador);
      this.analizador = analizador;
      this.datosNivel = new Uint8Array(new ArrayBuffer(analizador.fftSize));
      const nodo = new AudioWorkletNode(contexto, "captura-pcm", {
        numberOfInputs: 1,
        numberOfOutputs: 1,
        outputChannelCount: [1],
        processorOptions: {
          tasaSalida: TASA_MUESTREO_VAD,
          muestrasPorBloque: MUESTRAS_POR_FRAME_VAD,
        },
      });
      const silencio = contexto.createGain();
      silencio.gain.value = 0;
      analizador.connect(silencio);
      nodo.connect(silencio);
      silencio.connect(contexto.destination);
      nodo.port.onmessage = (evento: MessageEvent<Float32Array>) => {
        if (!(evento.data instanceof Float32Array)) {
          return;
        }
        this.recibirFrame(evento.data);
      };
      fuente.connect(nodo);
      this.nodoCaptura = nodo;
      this.silencio = silencio;
    } catch (error) {
      this.liberar();
      if (error instanceof ErrorMicrofono) {
        throw error;
      }
      throw new ErrorMicrofono("microfono_no_disponible");
    }
  }

  private recibirFrame(muestras: Float32Array): void {
    if (this.modoPtt) {
      this.trozosPtt.push(muestras);
    }
    if (this.modoContinuo) {
      const indice = this.indiceFrame;
      this.indiceFrame += 1;
      this.alRecibirFrame?.(muestras, indice);
    }
  }

  private liberar(): void {
    const nodo = this.nodoCaptura;
    this.nodoCaptura = null;
    if (nodo !== null) {
      nodo.port.onmessage = null;
      try {
        nodo.disconnect();
      } catch {
        // El nodo ya estaba desconectado.
      }
    }
    if (this.fuente !== null) {
      try {
        this.fuente.disconnect();
      } catch {
        // La fuente ya estaba desconectada.
      }
      this.fuente = null;
    }
    if (this.analizador !== null) {
      try {
        this.analizador.disconnect();
      } catch {
        // El analizador ya estaba desconectado.
      }
      this.analizador = null;
    }
    if (this.silencio !== null) {
      try {
        this.silencio.disconnect();
      } catch {
        // La ganancia ya estaba desconectada.
      }
      this.silencio = null;
    }
    this.datosNivel = null;
    for (const pista of this.stream?.getTracks() ?? []) {
      pista.stop();
    }
    this.stream = null;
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
