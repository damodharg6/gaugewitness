/*
 * Records the one-minute film from the real control room, picture by picture, so that it is always smooth.
 * Both neural networks run while it is recorded. Only the clock of the plant is moved by hand.
 *
 *   npm run dev                   in one window
 *   node film/record.mjs          in another one. Needs playwright-core, Chrome and ffmpeg.
 *
 * It writes public/film.mp4, film.jpg and film.vtt, and stops if the screen does not show what the caption says.
 */
import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { chromium } from "playwright-core";

const PAGE = process.env.PAGE ?? "http://localhost:5191/room.html";
const FPS = 30;
const TICK = 0.2; // seconds of film for one second in the plant
const WIDE = 1280;
const HIGH = 720;
const FRAMES = join(tmpdir(), "gaugewitness-film");
const OUT = new URL("../public/", import.meta.url).pathname;
const { attacks } = JSON.parse(readFileSync(new URL("../src/landing/measured.json", import.meta.url)));
rmSync(FRAMES, { recursive: true, force: true });
mkdirSync(FRAMES, { recursive: true });

const browser = await chromium.launch({ channel: "chrome", headless: true });
const page = await browser.newPage({ viewport: { width: WIDE, height: HIGH }, deviceScaleFactor: 1.5, reducedMotion: "reduce" });
await page.goto(PAGE);
await page.waitForFunction(() => window.room?.snapshot.moments.length > 3, null, { timeout: 180_000 });

await page.evaluate(() => {
  window.room.stop(); // from here on, the film moves the clock
  document.documentElement.style.overflow = "hidden";
  document.body.style.transformOrigin = "0 0";
  const layer = document.createElement("div");
  layer.style.pointerEvents = "none"; // clicks go to the page below
  layer.innerHTML = `
    <style>
      #caption { position: fixed; inset: auto 0 0 0; height: 84px; display: grid; place-items: center; padding: 0 40px 14px;
                 background: #0b2219; color: #fff; font: 700 27px/1.25 "B612"; text-align: center; z-index: 9 }
      #pace { position: fixed; inset: auto 0 9px 0; color: #bfe8cf; font: 400 15px "B612"; text-align: center; z-index: 10 }
      #cursor { position: fixed; left: 0; top: 0; width: 32px; z-index: 11; filter: drop-shadow(0 2px 2px #0006) }
      #card { position: fixed; inset: 0; background: #c5d8c9; color: #12372a; z-index: 12; display: grid;
              align-content: center; padding: 0 110px; font: 400 29px/1.45 "B612" }
      #card h1 { font: 700 72px/1.08 "B612"; margin: 0 0 30px; max-width: 1020px }
    </style>
    <div id="caption"></div><div id="pace">5 times faster</div>
    <svg id="cursor" viewBox="0 0 24 24"><path d="M4 2l15 12-7 1 4 7-3 1.500-4-7-5 5z" fill="#0b2219" stroke="#fff" stroke-width="1.500"/></svg>
    <div id="card"></div>`;
  document.documentElement.append(layer);
});

const frames = [];
const captions = [];
let time = 0;
let owed = 0; // film time since the last second in the plant
let running = true;
const state = { x: 700, y: 600, zoom: 1, left: 0, top: 0 };

async function hold(seconds) {
  await page.evaluate(({ x, y, zoom, left, top }) => {
    document.body.style.transform = `scale(${zoom}) translate(${-left}px, ${-top}px)`;
    document.getElementById("cursor").style.transform = `translate(${x - 5}px, ${y - 3}px)`;
  }, state);
  const file = join(FRAMES, `${String(frames.length).padStart(5, "0")}.jpg`);
  await page.screenshot({ path: file, type: "jpeg", quality: 94 });
  frames.push([file, seconds]);
  time += seconds;
  owed += running ? seconds : 0;
  while (owed >= TICK) {
    await page.evaluate(() => window.room.second());
    owed -= TICK;
  }
}

async function play(seconds) {
  for (let left = seconds; left > 1e-6; left -= TICK) await hold(Math.min(TICK, left));
}

const ease = (part) => (part < 0.5 ? 4 * part ** 3 : 1 - (-2 * part + 2) ** 3 / 2);

async function glide(to, seconds) {
  const from = { ...state };
  const count = Math.round(seconds * FPS);
  for (let i = 1; i <= count; i++) {
    for (const key of Object.keys(to)) state[key] = from[key] + (to[key] - from[key]) * ease(i / count);
    await hold(1 / FPS);
  }
}

async function click(target) {
  const box = await target.boundingBox();
  await glide({ x: box.x + box.width / 2, y: box.y + box.height / 2 }, 0.8);
  await page.mouse.move(state.x, state.y);
  await page.mouse.down();
  await hold(0.12);
  await page.mouse.up();
}

/** Moves the camera so that the target fills the picture above the caption. */
async function show(target, seconds = 1, most = 2) {
  const box = await target.evaluate((element) => {
    const { x, y, width, height } = element.getBoundingClientRect();
    const zoom = Number(document.body.style.transform.match(/scale\(([\d.]+)\)/)?.[1] ?? 1);
    const page = document.body.getBoundingClientRect();
    return { x: (x - page.x) / zoom, y: (y - page.y) / zoom, width: width / zoom, height: height / zoom };
  });
  const high = HIGH - 84;
  const zoom = Math.max(1, Math.min(most, (WIDE * 0.92) / box.width, (high * 0.92) / box.height));
  const spare = high / zoom - box.height;
  const left = box.x + box.width / 2 - WIDE / 2 / zoom;
  await glide({ zoom, left: Math.max(0, Math.min(left, WIDE - WIDE / zoom)), top: Math.max(0, box.y - (spare > 0 ? spare / 2 : 16)) }, seconds);
}

/** Lets the plant run, or stops it while we read. */
async function clockwork(on) {
  running = on;
  await page.evaluate((words) => (document.getElementById("pace").textContent = words), on ? "5 times faster" : "");
}

async function say(text) {
  if (captions.length) captions.at(-1).to ??= time;
  if (text) captions.push({ from: time, text });
  await page.evaluate((words) => (document.getElementById("caption").textContent = words), text);
}

async function card(html, seconds = 0) {
  await page.evaluate((content) => {
    const element = document.getElementById("card");
    element.innerHTML = content;
    element.style.display = content ? "" : "none";
  }, html);
  if (seconds) await hold(seconds);
}

async function until(verdict, longest) {
  for (let i = 0; i < longest / TICK; i++) {
    if ((await page.evaluate(() => window.room.snapshot.moments.at(-1).verdict)) === verdict) return;
    await hold(TICK);
  }
  throw new Error(`the room never said ${verdict}`);
}

const wall = page.locator(".wall");
await clockwork(false);
await card("<h1>Hackers can fake the screen. They can’t fake the needle.</h1><div>GaugeWitness, in one minute</div>", 4);
await card("");
await clockwork(true);

await say("A plant’s control room. The gauge, the screen and the other sensors agree.");
await play(4.6);
await say("Now we are the hacker. We freeze the number on the screen.");
await play(1.6);
await click(page.locator(".mushroom button"));
await play(1.4);
await say("The real pressure falls. The screen shows nothing.");
await show(wall, 1);
await until("screen_false", 25);
await say("But a camera reads the needle, and the alarm goes off.");
await glide({ zoom: 1, left: 0, top: 0 }, 0.8);
await play(3.4);
await say("The vision transformer marks the needle and the scale. Anybody can check it.");
await show(page.locator(".wall .station").first(), 1, 1.75);
await play(3.4);
await say("The other sensors fit the needle, not the screen. So the screen is the liar.");
await show(page.locator(".wall > *").nth(2), 1.1, 1.75);
await play(4.2);
await clockwork(false);
await say("A report says what to do now, and names the official source of each step.");
await show(page.locator("#report"), 1.3, 1.25);
await hold(5.4);
await say("The alarm is in the log. What if somebody changes it later?");
await show(page.locator(".logbook"), 1, 1.6);
await hold(1.8);
await click(page.getByRole("button", { name: "Falsify the log" }));
await page.getByText("was changed afterwards").waitFor({ timeout: 5000 });
await say("The chain breaks at that entry, and everybody can see it.");
await hold(3.4);
await say("");
await card(
  `<h1>Hack it yourself</h1><div>Open the control room on this page. In our tests with a real plant’s recordings,
   ${attacks.found === attacks.runs ? "all" : `${attacks.found} of`} ${attacks.runs} lies were found, half of them within ${attacks.middle} seconds.</div>`,
  5,
);
await browser.close();

const list = frames.map(([file, seconds]) => `file '${file}'\nduration ${seconds.toFixed(5)}`).join("\n");
writeFileSync(join(FRAMES, "list.txt"), `${list}\nfile '${frames.at(-1)[0]}'\n`); // ffmpeg needs the last one twice
const quiet = ["-loglevel", "error", "-y"];
const input = ["-f", "concat", "-safe", "0", "-i", join(FRAMES, "list.txt")];
const video = ["-vf", `fps=${FPS},scale=1920:1080:out_range=tv,format=yuv420p`, "-c:v", "libx264", "-preset", "slow", "-crf", "21"];
execFileSync("ffmpeg", [...quiet, ...input, ...video, "-t", time.toFixed(2), "-movflags", "+faststart", join(OUT, "film.mp4")]);
execFileSync("ffmpeg", [...quiet, "-i", frames[0][0], "-vf", "scale=1280:720", "-q:v", "3", join(OUT, "film.jpg")]);

const clock = (s) => new Date(s * 1000).toISOString().slice(11, 23);
const cues = captions.map(({ from, to = time, text }) => `${clock(from)} --> ${clock(to)}\n${text}\n`);
writeFileSync(join(OUT, "film.vtt"), `WEBVTT\n\n${cues.join("\n")}`);
console.log(`${time.toFixed(1)} seconds, ${frames.length} pictures`);
