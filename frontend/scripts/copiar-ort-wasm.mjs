/**
 * Copia los binarios WASM de ONNX Runtime Web a `public/ort/` para servirlos
 * localmente (Vite dev/build/preview y Nginx/Docker) sin depender de CDN.
 */
import { copyFileSync, existsSync, mkdirSync, statSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const RAIZ = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const ORIGEN = path.join(RAIZ, "node_modules", "onnxruntime-web", "dist");
const DESTINO = path.join(RAIZ, "public", "ort");
const ARCHIVOS = ["ort-wasm-simd-threaded.wasm", "ort-wasm-simd-threaded.mjs"];

mkdirSync(DESTINO, { recursive: true });
for (const archivo of ARCHIVOS) {
  const origen = path.join(ORIGEN, archivo);
  const destino = path.join(DESTINO, archivo);
  if (!existsSync(origen)) {
    throw new Error(`No se encontró ${origen}; ejecuta npm install`);
  }
  if (existsSync(destino) && statSync(destino).size === statSync(origen).size) {
    continue;
  }
  copyFileSync(origen, destino);
}
