# 7. The demo runs in the browser

**Decision.** On the public website both networks run in the visitor's browser with WebAssembly. The judge, the
geometry and the attacks are written a second time in TypeScript.

**Why.** Nothing has to be paid for or kept running, it cannot be flooded, and a visitor's webcam picture never leaves
the device.

**How the two versions stay equal.** The Python code writes inputs and results to `frontend/src/core/vectors.json`. A test
runs the TypeScript code on them and compares every second, every verdict and every number.

**Cost.** The rules exist twice. And the website cannot run a language model, so its report texts were written
beforehand and only the measured numbers are put in live. The page says so.
