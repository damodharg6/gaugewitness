// The website uses the same networks, advice and paper as the rest of the project. They live once in the repository, outside `frontend`.
import { cpSync, mkdirSync } from "node:fs";

const root = new URL("../../", import.meta.url);
const here = new URL("../public/", import.meta.url);
mkdirSync(new URL("model/", here), { recursive: true });
for (const [from, to] of [
  ["ai/models/reader-web.onnx", "model/reader.onnx"],
  ["ai/models/plant.onnx", "model/plant.onnx"],
  ["ai/models/plant.json", "model/plant.json"],
  ["ai/advice/passages.json", "live/passages.json"],
  ["docs/paper/gaugewitness.pdf", "gaugewitness-paper.pdf"],
])
  cpSync(new URL(from, root), new URL(to, here));
