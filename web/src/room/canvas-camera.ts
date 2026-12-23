import { cover, grain, paint, type Recipe, type View } from "./camera";
import { SIDE } from "./networks";
import type { Camera } from "./room";

async function bitmap(url: string): Promise<ImageBitmap> {
  const answer = await fetch(url);
  if (!answer.ok) throw new Error(`${url}: ${answer.status}`);
  return createImageBitmap(await answer.blob());
}

export async function openView(id: string): Promise<View> {
  const [recipe, dial, glass] = await Promise.all([
    fetch(`live/${id}.json`).then((r) => r.json() as Promise<Recipe>),
    bitmap(`live/${id}.webp`),
    bitmap(`live/${id}-glass.webp`),
  ]);
  return { ...recipe, dial, glass };
}

/** Paints the large picture for the visitor and gives the network the same picture in its own size. */
export class CanvasCamera implements Camera {
  readonly canvas = document.createElement("canvas");
  private readonly large: CanvasRenderingContext2D;
  private readonly small: CanvasRenderingContext2D;
  private readonly view: View;

  constructor(view: View) {
    this.view = view;
    this.canvas.width = this.canvas.height = view.size;
    const small = document.createElement("canvas");
    small.width = small.height = SIDE;
    this.large = this.canvas.getContext("2d", { willReadFrequently: true })!;
    this.small = small.getContext("2d", { willReadFrequently: true })!;
    this.small.imageSmoothingQuality = "high";
  }

  take(needle: number, { covered }: { second: number; covered: boolean }): ImageData {
    const tremble = () => (Math.random() - 0.5) * 0.8;
    paint(this.large, this.view, needle, [tremble(), tremble()]);
    if (covered) cover(this.large);
    const { width, height } = this.canvas;
    const picture = this.large.getImageData(0, 0, width, height);
    grain(picture, this.view.noise);
    this.large.putImageData(picture, 0, 0);
    this.small.drawImage(this.canvas, 0, 0, SIDE, SIDE);
    return this.small.getImageData(0, 0, SIDE, SIDE);
  }
}
