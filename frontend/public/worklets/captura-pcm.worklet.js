/**
 * AudioWorklet de captura de Vox.
 *
 * Mezcla la entrada a mono, la remuestrea a 16 kHz (interpolación lineal) y
 * entrega bloques de 512 muestras (32 ms), el frame exacto que consume Silero
 * VAD. También sirve como audio PCM de 16 kHz para el WAV de los Turnos.
 */
class CapturaPcmProcessor extends AudioWorkletProcessor {
  constructor(options) {
    super();
    const opciones = (options && options.processorOptions) || {};
    this.tasaSalida = opciones.tasaSalida || 16000;
    this.muestrasPorBloque = opciones.muestrasPorBloque || 512;
    const tasaEntrada = typeof sampleRate === "number" ? sampleRate : 48000;
    this.ratio = tasaEntrada / this.tasaSalida;
    this.base = 0;
    this.pendientes = [];
    this.siguienteSalida = 0;
    this.bloque = new Float32Array(this.muestrasPorBloque);
    this.llenado = 0;
  }

  process(inputs) {
    const entrada = inputs[0];
    if (!entrada || entrada.length === 0) {
      return true;
    }
    const canales = entrada.length;
    const longitud = entrada[0] ? entrada[0].length : 0;
    if (longitud === 0) {
      return true;
    }
    for (let indice = 0; indice < longitud; indice += 1) {
      let suma = 0;
      for (let canal = 0; canal < canales; canal += 1) {
        suma += entrada[canal][indice] || 0;
      }
      this.pendientes.push(suma / canales);
    }

    while (true) {
      const tiempo = this.siguienteSalida * this.ratio;
      const indiceEntrada = Math.floor(tiempo);
      const fraccion = tiempo - indiceEntrada;
      const posicion = indiceEntrada - this.base;
      if (posicion < 0) {
        this.siguienteSalida += 1;
        continue;
      }
      if (posicion + 1 >= this.pendientes.length) {
        break;
      }
      const anterior = this.pendientes[posicion];
      const siguiente = this.pendientes[posicion + 1];
      const valor = fraccion === 0 ? anterior : anterior + (siguiente - anterior) * fraccion;
      this.bloque[this.llenado] = valor;
      this.llenado += 1;
      if (this.llenado >= this.muestrasPorBloque) {
        const salida = this.bloque;
        this.port.postMessage(salida, [salida.buffer]);
        this.bloque = new Float32Array(this.muestrasPorBloque);
        this.llenado = 0;
      }
      this.siguienteSalida += 1;
    }

    const siguienteTiempo = this.siguienteSalida * this.ratio;
    const conservarDesde = Math.max(0, Math.floor(siguienteTiempo) - 1);
    const descartar = conservarDesde - this.base;
    if (descartar > 0) {
      this.pendientes.splice(0, descartar);
      this.base += descartar;
    }
    return true;
  }
}

registerProcessor("captura-pcm", CapturaPcmProcessor);
