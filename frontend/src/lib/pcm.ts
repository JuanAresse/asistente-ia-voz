export const TASA_MUESTREO_VAD = 16_000;
export const MUESTRAS_POR_FRAME_VAD = 512;
export const MS_POR_FRAME_VAD = (MUESTRAS_POR_FRAME_VAD / TASA_MUESTREO_VAD) * 1000;

type BloquePcm = { inicio: number; muestras: Float32Array };

/** Buffer circular de PCM mono 16 kHz en coordenadas absolutas de muestra. */
export class BufferPcm {
  private bloques: BloquePcm[] = [];
  private totalMuestras = 0;
  private readonly maxMuestras: number;

  constructor(maxDuracionMs = 60_000) {
    this.maxMuestras = Math.max(
      MUESTRAS_POR_FRAME_VAD,
      Math.round((maxDuracionMs / 1000) * TASA_MUESTREO_VAD),
    );
  }

  get total(): number {
    return this.totalMuestras;
  }

  get disponibleDesde(): number {
    const primero = this.bloques[0];
    return primero === undefined ? this.totalMuestras : primero.inicio;
  }

  agregar(muestras: Float32Array): void {
    if (muestras.length === 0) {
      return;
    }
    const copia = muestras.slice();
    this.bloques.push({ inicio: this.totalMuestras, muestras: copia });
    this.totalMuestras += copia.length;
    this.recortar();
  }

  extraer(desde: number, hasta: number): Float32Array {
    const inicio = Math.max(this.disponibleDesde, Math.min(this.totalMuestras, Math.floor(desde)));
    const fin = Math.max(inicio, Math.min(this.totalMuestras, Math.ceil(hasta)));
    const resultado = new Float32Array(fin - inicio);
    if (resultado.length === 0) {
      return resultado;
    }
    for (const bloque of this.bloques) {
      const bloqueInicio = bloque.inicio;
      const bloqueFin = bloque.inicio + bloque.muestras.length;
      if (bloqueFin <= inicio) {
        continue;
      }
      if (bloqueInicio >= fin) {
        break;
      }
      const recorteInicio = Math.max(inicio, bloqueInicio);
      const recorteFin = Math.min(fin, bloqueFin);
      const origenInicio = recorteInicio - bloqueInicio;
      const origenFin = recorteFin - bloqueInicio;
      resultado.set(
        bloque.muestras.subarray(origenInicio, origenFin),
        recorteInicio - inicio,
      );
    }
    return resultado;
  }

  /** Extrae desde `inicioMs - prerollMs` hasta el final del buffer (o `hastaMs`). */
  extraerConPreroll(inicioMs: number, prerollMs: number, hastaMs?: number): Float32Array {
    const inicioMuestra = Math.round(((inicioMs - prerollMs) / 1000) * TASA_MUESTREO_VAD);
    const hastaMuestra =
      hastaMs === undefined
        ? this.totalMuestras
        : Math.round((hastaMs / 1000) * TASA_MUESTREO_VAD);
    return this.extraer(inicioMuestra, hastaMuestra);
  }

  private recortar(): void {
    const limite = this.totalMuestras - this.maxMuestras;
    if (limite <= 0) {
      return;
    }
    while (this.bloques.length > 0) {
      const primero = this.bloques[0];
      if (primero === undefined) {
        break;
      }
      const fin = primero.inicio + primero.muestras.length;
      if (fin <= limite) {
        this.bloques.shift();
        continue;
      }
      if (primero.inicio < limite) {
        const recorte = limite - primero.inicio;
        this.bloques[0] = {
          inicio: limite,
          muestras: primero.muestras.slice(recorte),
        };
      }
      break;
    }
  }
}

export function concatenarPcm(trozos: Float32Array[]): Float32Array {
  const total = trozos.reduce((suma, trozo) => suma + trozo.length, 0);
  const resultado = new Float32Array(total);
  let posicion = 0;
  for (const trozo of trozos) {
    resultado.set(trozo, posicion);
    posicion += trozo.length;
  }
  return resultado;
}

export function codificarWavPcm16(
  muestras: Float32Array,
  tasa: number = TASA_MUESTREO_VAD,
): Uint8Array<ArrayBuffer> {
  const bytesDatos = muestras.length * 2;
  const buffer = new ArrayBuffer(44 + bytesDatos);
  const vista = new DataView(buffer);
  const escribirTexto = (desplazamiento: number, texto: string) => {
    for (let indice = 0; indice < texto.length; indice += 1) {
      vista.setUint8(desplazamiento + indice, texto.charCodeAt(indice));
    }
  };
  escribirTexto(0, "RIFF");
  vista.setUint32(4, 36 + bytesDatos, true);
  escribirTexto(8, "WAVE");
  escribirTexto(12, "fmt ");
  vista.setUint32(16, 16, true);
  vista.setUint16(20, 1, true);
  vista.setUint16(22, 1, true);
  vista.setUint32(24, tasa, true);
  vista.setUint32(28, tasa * 2, true);
  vista.setUint16(32, 2, true);
  vista.setUint16(34, 16, true);
  escribirTexto(36, "data");
  vista.setUint32(40, bytesDatos, true);
  for (let indice = 0; indice < muestras.length; indice += 1) {
    const muestra = muestras[indice] ?? 0;
    const limitada = muestra < -1 ? -1 : muestra > 1 ? 1 : muestra;
    const entero = limitada < 0 ? Math.round(limitada * 32768) : Math.round(limitada * 32767);
    vista.setInt16(44 + indice * 2, entero, true);
  }
  return new Uint8Array(buffer);
}

export function calcularNivel(muestras: Float32Array): number {
  if (muestras.length === 0) {
    return 0;
  }
  let suma = 0;
  for (const muestra of muestras) {
    suma += muestra * muestra;
  }
  return Math.min(1, Math.sqrt(suma / muestras.length) * 3.5);
}
