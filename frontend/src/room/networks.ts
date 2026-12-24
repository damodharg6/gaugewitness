// The two neural networks, run in the visitor's browser. Pictures and numbers never leave the computer.

import * as ort from "onnxruntime-web/wasm";
import loaderUrl from "onnxruntime-web/ort-wasm-simd-threaded.mjs?url";
import wasmUrl from "onnxruntime-web/ort-wasm-simd-threaded.wasm?url";
import type { Point } from "../core/geometry";

export const SIDE = 224;

export interface Seen {
  points: Point[];
  spread: number[];
  guess: number;
  clear: boolean; // false when the picture shows almost no contrast, as with a covered lens
  milliseconds: number;
}

export interface GaugeReader {
  see(picture: ImageData): Promise<Seen>;
}

export interface Expected {
  value: number;
  sigma: number;
}

export interface PlantModel {
  readonly window: number;
  expect(past: readonly Float32Array[]): Promise<Expected>;
}

export interface PlantCard {
  sensors: string[];
  target: number;
  window: number;
  step: number;
  mean: number[];
  std: number[];
}

/** Downloads a file and says how much of it has arrived. */
export async function download(url: string, arrived: (bytes: number) => void): Promise<ArrayBuffer> {
  const answer = await fetch(url);
  if (!answer.ok || !answer.body) throw new Error(`${url}: ${answer.status}`);
  const parts: Uint8Array[] = [];
  let size = 0;
  for (const reader = answer.body.getReader(); ; ) {
    const { done, value } = await reader.read();
    if (done) break;
    parts.push(value);
    size += value.length;
    arrived(value.length);
  }
  const whole = new Uint8Array(size);
  let at = 0;
  for (const part of parts) {
    whole.set(part, at);
    at += part.length;
  }
  return whole.buffer;
}

let ready = false;
async function open(model: ArrayBuffer): Promise<ort.InferenceSession> {
  if (!ready) {
    ort.env.wasm.wasmPaths = { mjs: loaderUrl, wasm: wasmUrl };
    // More threads need special headers that GitHub Pages cannot send
    ort.env.wasm.numThreads = globalThis.crossOriginIsolated ? Math.min(4, navigator.hardwareConcurrency) : 1;
    ready = true;
  }
  return ort.InferenceSession.create(model, { executionProviders: ["wasm"], graphOptimizationLevel: "all" });
}

/** Red, green and blue one after the other, 0 to 1, as the network was trained. */
export function toNumbers(picture: ImageData): Float32Array {
  const count = SIDE * SIDE;
  const out = new Float32Array(3 * count);
  for (let i = 0; i < count; i++)
    for (let c = 0; c < 3; c++) out[c * count + i] = picture.data[i * 4 + c]! / 255;
  return out;
}

export const LEAST_CONTRAST = 40; // of 255, as in `adapters/models.py`

/** How far the bright and the dark parts are apart. The network marks points even on a black picture. */
export function contrast({ data }: Pick<ImageData, "data">): number {
  const count = new Uint32Array(256);
  for (let i = 0; i < data.length; i += 4) count[Math.round(0.299 * data[i]! + 0.587 * data[i + 1]! + 0.114 * data[i + 2]!)]!++;
  const at = (share: number) => {
    let left = (share * data.length) / 4;
    return count.findIndex((n) => (left -= n) <= 0);
  };
  return at(0.95) - at(0.05);
}

export async function openReader(model: ArrayBuffer): Promise<GaugeReader> {
  const session = await open(model);
  return {
    async see(picture) {
      const start = performance.now();
      const input = new ort.Tensor("float32", toNumbers(picture), [1, 3, SIDE, SIDE]);
      const out = await session.run({ picture: input });
      const flat = out["points"]!.data as Float32Array;
      return {
        points: Array.from({ length: 7 }, (_, i): Point => [flat[i * 2]!, flat[i * 2 + 1]!]),
        spread: Array.from(out["spread"]!.data as Float32Array),
        guess: (out["guess"]!.data as Float32Array)[0]!,
        clear: contrast(picture) >= LEAST_CONTRAST,
        milliseconds: performance.now() - start,
      };
    },
  };
}

/** The last minute of all sensors in the form the plant model knows, one row per sensor. */
export function standardized(card: PlantCard, past: readonly Float32Array[]): Float32Array {
  const steps = card.window / card.step;
  const wide = card.sensors.length;
  const out = new Float32Array(wide * steps);
  for (let t = 0; t < steps; t++) {
    const row = past[past.length - card.window + (t + 1) * card.step - 1]!;
    for (let s = 0; s < wide; s++)
      out[s * steps + t] = Math.max(-12, Math.min(12, (row[s]! - card.mean[s]!) / card.std[s]!));
  }
  return out;
}

export async function openPlantModel(model: ArrayBuffer, card: PlantCard): Promise<PlantModel> {
  const session = await open(model);
  const scale = card.std[card.target]!;
  return {
    window: card.window,
    async expect(past) {
      const shape = [1, card.sensors.length, card.window / card.step];
      const out = await session.run({ past: new ort.Tensor("float32", standardized(card, past), shape) });
      const mean = (out["expected"]!.data as Float32Array)[0]!;
      return { value: mean * scale + card.mean[card.target]!, sigma: (out["spread"]!.data as Float32Array)[0]! * scale };
    },
  };
}
