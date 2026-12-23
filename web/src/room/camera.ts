// Paints what the camera sees: the dial and the glass come as pictures, the needle is drawn at the right angle.

type Pair = [number, number];
type Colour = [number, number, number];

export interface Recipe {
  id: string;
  name: string;
  noise: number;
  size: number;
  matrix: number[][]; // drawing plane -> picture
  centre: Pair;
  first: number;
  length: number;
  colour: Colour;
  outline: Pair[];
  limit: { outline: Pair[]; angle: number; colour: Colour } | null;
  shadow: { x: number; y: number; dark: number; blur: number } | null;
  caps: { radius: number; colour: Colour }[];
}

export interface View extends Recipe {
  dial: ImageBitmap;
  glass: ImageBitmap;
}

const css = ([r, g, b]: Colour, alpha = 1) => `rgb(${r} ${g} ${b} / ${alpha})`;

/** From the flat drawing to the camera's picture. */
function project(m: number[][], [x, y]: Pair): Pair {
  const [a, b, c] = m.map((row) => row[0]! * x + row[1]! * y + row[2]!) as [number, number, number];
  return [a / c, b / c];
}

function turned(outline: Pair[], centre: Pair, angle: number): Pair[] {
  const cos = Math.cos(angle);
  const sin = Math.sin(angle);
  return outline.map(([along, across]) => [
    centre[0] + along * cos - across * sin,
    centre[1] + along * sin + across * cos,
  ]);
}

function shape(ctx: CanvasRenderingContext2D, corners: Pair[]): void {
  ctx.beginPath();
  corners.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
  ctx.closePath();
  ctx.fill();
}

function disc(view: Recipe, radius: number): Pair[] {
  const corners = Array.from({ length: 40 }, (_, i): Pair => {
    const a = (i / 40) * 2 * Math.PI;
    return [view.centre[0] + radius * Math.cos(a), view.centre[1] + radius * Math.sin(a)];
  });
  return corners.map((c) => project(view.matrix, c));
}

/** `fraction`: where the needle points, 0 to 1 of the scale. */
export function paint(ctx: CanvasRenderingContext2D, view: View, fraction: number, tremble: Pair = [0, 0]): void {
  const size = ctx.canvas.width;
  const zoom = size / view.size;
  ctx.setTransform(zoom, 0, 0, zoom, tremble[0], tremble[1]);
  ctx.drawImage(view.dial, 0, 0);
  if (view.limit) {
    ctx.fillStyle = css(view.limit.colour);
    shape(ctx, turned(view.limit.outline, view.centre, view.limit.angle).map((c) => project(view.matrix, c)));
  }
  const needle = turned(view.outline, view.centre, view.first + view.length * fraction);
  if (view.shadow) {
    const { x, y, dark, blur } = view.shadow;
    ctx.save();
    ctx.filter = `blur(${blur * 2 * zoom}px)`;
    ctx.fillStyle = css([0, 0, 0], dark / 255);
    shape(ctx, needle.map(([a, b]) => project(view.matrix, [a + x, b + y])));
    ctx.restore();
  }
  ctx.fillStyle = css(view.colour);
  shape(ctx, needle.map((c) => project(view.matrix, c)));
  for (const cap of view.caps) {
    ctx.fillStyle = css(cap.colour);
    shape(ctx, disc(view, cap.radius));
  }
  ctx.drawImage(view.glass, 0, 0);
  ctx.setTransform(1, 0, 0, 1, 0, 0);
}

/** A cloth in front of the lens: some light comes through, but no shape. Drawing it tiny and large again also works in
 * browsers without canvas filters. */
export function cover(ctx: CanvasRenderingContext2D): void {
  const { width, height } = ctx.canvas;
  const tiny = document.createElement("canvas");
  tiny.width = tiny.height = 3;
  const cloth = tiny.getContext("2d")!;
  cloth.imageSmoothingQuality = "high";
  cloth.drawImage(ctx.canvas, 0, 0, 3, 3);
  ctx.save();
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(tiny, 0, 0, width, height);
  ctx.fillStyle = "rgb(16 18 17 / 88%)";
  ctx.fillRect(0, 0, width, height);
  ctx.restore();
}

/** Every picture of a real camera has other noise. A picture that is exactly the same twice is a recording. */
export function grain(image: ImageData, noise: number, random: () => number = Math.random): void {
  const { data } = image;
  for (let i = 0; i < data.length; i += 4) {
    const n = (random() + random() + random() - 1.5) * 2 * noise;
    data[i] = data[i]! + n;
    data[i + 1] = data[i + 1]! + n;
    data[i + 2] = data[i + 2]! + n;
  }
}
