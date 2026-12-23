import { useEffect, useRef, useState } from "react";
import { trusted } from "../core/geometry";
import { SIDE, type GaugeReader, type Seen } from "./networks";
import { Marks } from "./panels";

const SHOWN = 560;

/** The middle square of a picture or a video. */
function square(source: CanvasImageSource, wide: number, high: number, ctx: CanvasRenderingContext2D): void {
  const side = Math.min(wide, high);
  const to = ctx.canvas.width;
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(source, (wide - side) / 2, (high - side) / 2, side, side, 0, 0, to, to);
}

/** The visitor's own gauge: a photo or the webcam. Nothing is uploaded. */
export function OwnGauge({ reader }: { reader: GaugeReader }) {
  const shown = useRef<HTMLCanvasElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const [live, setLive] = useState(false);
  const [seen, setSeen] = useState<Seen | null>(null);
  const [message, setMessage] = useState("");
  const [low, setLow] = useState("0");
  const [high, setHigh] = useState("10");

  async function look(source: CanvasImageSource, wide: number, tall: number) {
    const large = shown.current!.getContext("2d")!;
    square(source, wide, tall, large);
    const small = document.createElement("canvas");
    small.width = small.height = SIDE;
    const ctx = small.getContext("2d")!;
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(large.canvas, 0, 0, SIDE, SIDE);
    setSeen(await reader.see(ctx.getImageData(0, 0, SIDE, SIDE)));
  }

  async function photo(file: File | undefined) {
    if (!file) return;
    setLive(false);
    try {
      const picture = await createImageBitmap(file);
      setMessage("");
      await look(picture, picture.width, picture.height);
    } catch {
      setMessage("This file is not a picture the browser can open. Use a JPG or PNG.");
    }
  }

  const newest = useRef(look);
  newest.current = look;
  useEffect(() => {
    if (!live) return;
    let on = true;
    let stream: MediaStream | null = null;
    void (async () => {
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
        const v = video.current;
        if (!on || !v) return stream.getTracks().forEach((t) => t.stop());
        v.srcObject = stream;
        await v.play();
        setMessage("");
        while (on) {
          await newest.current(v, v.videoWidth, v.videoHeight);
          await new Promise((r) => setTimeout(r, 250));
        }
      } catch {
        if (on) {
          setMessage("The camera is not available. Allow it in your browser, or choose a photo.");
          setLive(false);
        }
      }
    })();
    return () => {
      on = false;
      stream?.getTracks().forEach((t) => t.stop());
    };
  }, [live]);

  const read = seen && trusted(seen.points, seen.spread, seen.guess);
  const [from, to] = [Number(low), Number(high)];
  const value = read && Number.isFinite(from) && Number.isFinite(to) ? from + read.fraction * (to - from) : null;
  return (
    <section className="panel" aria-labelledby="own-title">
      <h2 id="own-title" className="text-lg">Try your own gauge</h2>
      <p className="mt-1 max-w-prose text-moss">
        Any round gauge with one needle: a pressure cooker, a tyre pump, a boiler. Fill the square with it. The picture stays on your device.
      </p>
      <div className="mt-3 grid gap-5 sm:grid-cols-2">
        <div className="relative overflow-hidden rounded-md bg-foam">
          <canvas ref={shown} width={SHOWN} height={SHOWN} className="block w-full" role="img" aria-label="Your gauge" />
          <video ref={video} className="hidden" playsInline muted />
          {read && <Marks seen={seen} />}
        </div>
        <div className="flex flex-col gap-4">
          <div className="flex flex-wrap gap-2">
            <label className="button cursor-pointer has-focus-visible:outline-3 has-focus-visible:outline-screen">
              Choose a photo
              <input type="file" accept="image/*" className="sr-only" onChange={(e) => void photo(e.target.files?.[0])} />
            </label>
            <button type="button" className="button-quiet" onClick={() => setLive(!live)}>{live ? "Stop the webcam" : "Use the webcam"}</button>
          </div>
          <div className="flex gap-3">
            {([["Scale starts at", low, setLow], ["Scale ends at", high, setHigh]] as const).map(([name, now, set]) => (
              <label key={name} className="min-w-0 flex-1 text-sm">
                {name}
                <input className="field mt-1 w-full text-base" inputMode="decimal" value={now} onChange={(e) => set(e.target.value)} />
              </label>
            ))}
          </div>
          <div aria-live="polite">
            {message && <p>{message}</p>}
            {seen && !message && (
              value === null ? (
                <p><strong className="block text-xl">Not readable.</strong> The network is not sure enough, so it gives no number. Come closer, avoid glare, or look at it from the front.</p>
              ) : (
                <p><strong className="block text-3xl tabular-nums text-gauge">{value.toFixed(2)}</strong> {(read!.fraction * 100).toFixed(0)} % of the scale, read in {seen.milliseconds.toFixed(0)} ms</p>
              )
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
