// Everything the control room needs before it can start.

import type { Prepared, Serious } from "../core/report";
import { download, openPlantModel, openReader, type GaugeReader, type PlantCard, type PlantModel } from "./networks";
import { openStory, type Story } from "./plant";

export interface Equipment {
  story: Story;
  reader: GaugeReader;
  model: PlantModel;
  reports: Record<Serious, Prepared>;
}

export const MODEL_BYTES = Number(import.meta.env["VITE_MODEL_BYTES"] ?? 10_946_000);

const json = async <T>(url: string): Promise<T> => {
  const answer = await fetch(url);
  if (!answer.ok) throw new Error(`${url}: ${answer.status}`);
  return answer.json() as Promise<T>;
};

/** `progress` goes from 0 to 1. */
export async function load(progress: (share: number) => void): Promise<Equipment> {
  let bytes = 0;
  const arrived = (more: number) => progress(Math.min(1, (bytes += more) / MODEL_BYTES));
  const [card, numbers, readerFile, plantFile, plantCard, reports] = await Promise.all([
    json<Parameters<typeof openStory>[0]>("live/story.json"),
    download("live/story.bin", arrived),
    download("model/reader.onnx", arrived),
    download("model/plant.onnx", arrived),
    json<PlantCard>("model/plant.json"),
    json<Equipment["reports"]>("live/reports.json"),
  ]);
  // One after the other: the runtime can only be started once
  const reader = await openReader(readerFile);
  const model = await openPlantModel(plantFile, plantCard);
  return { story: openStory(card, numbers), reader, model, reports };
}
