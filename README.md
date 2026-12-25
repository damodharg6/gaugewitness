# GaugeWitness

**Hackers can fake the screen. They can't fake the needle.**

Developed by [Giddaluru Damodhar](https://github.com/damodharg6) · [MIT License](LICENSE)

A cheap camera watches the real gauge in a plant. GaugeWitness reads the needle, compares it with the number on the
control screen, and asks the other sensors who is right. If the screen lies, people know within seconds.

[Website](https://gaugewitness.vercel.app) · [Hack the screen yourself](https://gaugewitness.vercel.app/room.html) ·
[Paper (PDF)](docs/paper/gaugewitness.pdf) · [Film, one minute](https://gaugewitness.vercel.app/#film)

[![The control room during an attack: the screen stays calm, the camera reads another value on the needle, and the alarm is on](docs/images/control-room.png)](https://gaugewitness.vercel.app/room.html)

## Why

In 2026 the FBI and CISA [warned](https://www.ic3.gov/CSA/2026/260722.pdf) that hackers are inside the controllers of
water works and energy sites, and that they changed what operators see. Software that watches the network has a weak
point here: it judges the lie with numbers from the same network.

The recordings of a [real test plant](https://github.com/icsdataset/hai) show how good such a lie can be. In one attack
the screen stays calm for two and a half minutes while the pressure moves. The true pressure of these minutes is stored
nowhere. The controller and the turbine report the same false value. Only the needle knew.

## What happens every second

```mermaid
flowchart TB
    P((Pressure<br/>in the pipe))
    P --> G[Gauge on the pipe]
    P --> S[Sensor and controller]
    P --> O[Other sensors]
    G -- camera picture --> V["<b>Vision transformer</b><br/>marks centre, tip and scale"]
    V --> A["<b>Geometry</b><br/>angle becomes bar, with its doubt"]
    S -. a hacker can change this .-> N[Number on the screen]
    O --> T["<b>Time-series transformer</b><br/>what should the pressure be?"]
    A --> C{"Do needle and<br/>screen agree?"}
    N --> C
    C -- yes --> OK[Calm]
    C -- no, for some seconds --> W{"Whom do the other<br/>sensors support?"}
    T --> W
    W --> R["<b>Alarm with a report</b><br/>language model, official advice,<br/>every number checked by code"]
    R --> L[(Log that shows<br/>later changes)]
```

1. **Read.** A vision transformer marks seven points on the picture. It never says the pressure itself. Plain geometry
   turns the points into a reading, so a person can check it with a ruler. An unsure picture counts as *not readable*.
2. **Compare.** One wrong second means nothing. A difference that stays adds up until it is an alarm.
3. **Name.** A second transformer has learned how the sensors of the plant move together. After an alarm it says which
   side fits: the needle or the screen. If its value fits neither, it has no vote. It cannot raise an alarm alone.
4. **Explain.** The report quotes passages from the FBI and CISA advisory, NIST SP 800-82 and MITRE ATT&CK. A small local
   language model may phrase the steps. A program throws the text away if one number or one source is wrong.

## How well it works

<!-- measured:begin -->
| | |
|---|---|
| False screens found | **252 of 252** (42 attacks, each seen by 6 cameras from clean to dirty) |
| Time from the start of the lie to the alarm | **5 seconds**, median; 78 seconds in the slowest case |
| The screen named as the liar while the plant ran normally | 168 of 168 |
| The same with a real attack hidden behind the lie | 39 of 84; left open 31 times, camera wrongly blamed 14 times |
| False alarms | 0 in 12 hours of normal running, each camera installed once. When we installed them again at other moments, 12 of 72 installations led to a false alarm later, 11 of them with the camera “dark and dirty” |
| The complete system in containers, attacked from outside | 8 of 8 tricks named rightly, alarm after 6 to 34 seconds |
| The same attacks without the camera | 38 of 42 found, but as an alarm of its own, this model raises 37 false ones a day |
| Reading error on 143 photographs of real gauges | 1.3 % of the scale, median, if a person marked the scale once; 3.7 % if nobody did |
| Right advice among the first five | 60 % of 48 questions that were kept for the last test |
<!-- measured:end -->

`make results` writes this table from the files in [`ai/results`](ai/results). The [paper](docs/paper/gaugewitness.pdf) has
all numbers. It is written in the IEEE format and has not been reviewed or published.

**What is simulated:** the sensor values are recordings of a real plant with real attacks, but nobody filmed its gauge.
So the camera pictures are drawn from the recorded pressure, and the lie on the screen is ours. The control room on the
website plays an attack in which the liar can be named; the table counts all of them. The reader was also
tested on photographs of real gauges.

## What is different here

I searched papers and public code for a system that checks a control screen against its mechanical gauges by camera, and
did not find one.

| What exists | What it does not do |
|---|---|
| Tools that watch the network | A false number in a normal message looks normal to them |
| Models that look for odd sensor values | They learn from the numbers that the hacker can change |
| Cameras that read gauges | They replace a missing cable, and nobody compares the reading with the screen |
| [ViSTR-GP](https://arxiv.org/abs/2509.10948), the closest research | It watches robot arms, not gauges |

## Try it

**In the browser:** open the [control room](https://gaugewitness.vercel.app/room.html) and press the red button. Both
networks run on your own computer. You can also hold a real gauge in front of your webcam; the picture never leaves
your computer.

**The complete system,** with a simulated plant that you can attack. You need Docker, Python 3, Node and `make`:

```bash
git clone https://github.com/damodharg6/gaugewitness.git
cd gaugewitness
make up
```

Open <http://127.0.0.1:8030/live.html>. `make e2e` attacks the plant from outside and checks the alarm, the report and
the log. The first start writes a private `.env` with random passwords; Git ignores it.

| Command | |
|---|---|
| `make watch` | adds Prometheus with alerts at <http://127.0.0.1:8032> |
| `make install-camera` | marks the scale and measures the offset of a newly mounted camera, in five minutes |
| `make check test` | style, types and all tests (needs [uv](https://docs.astral.sh/uv/)) |
| `make data dials train export` | downloads the data and trains everything again |
| `make experiments results` | measures everything again, for this page, the website and the paper |
| `make down` | stops everything and keeps the data |

For reports written by a language model, start [Ollama](https://ollama.com) and set `WITNESS_LLM_URL` and
`WITNESS_LLM_MODEL` in `.env`. Without it, fixed rules write them.

## The folders

```text
gaugewitness/
├── frontend/      website and control room (React, TypeScript, both networks in the browser)
├── backend/       the four services (Python, NATS, PostgreSQL), their containers and the system test
├── simulator/     a small plant to attack: its control system, its gauge and the camera
├── ai/            data, training, experiments and results; the trained networks and the official advice
├── docs/          system design, threat model, decisions and the paper
├── compose.yaml   starts everything together
├── Makefile       one short command for every job
└── .env.example   the names of the settings; your own .env stays on your computer
```

## How it is built

```mermaid
flowchart LR
    subgraph c[Camera network]
        cam[Camera]
    end
    subgraph p[Control network]
        opc[OPC UA server]
    end
    subgraph w[Witness network, no way back to the plant]
        eye[eye<br/>reads the gauge]
        tap[tap<br/>can only read]
        bus[(NATS JetStream)]
        bench[bench<br/>judges]
        desk[desk<br/>log, reports, website]
        db[(PostgreSQL)]
    end
    cam --> eye --> bus
    opc --> tap --> bus
    bus <--> bench
    bus --> desk --> db
```

- **A witness must not become a new way in.** `tap` has no function that writes, the networks are separate, and the
  containers run without rights and with a read-only disk.
- **The core knows no network, no database and no neural network.** Geometry, judge, log and report rules live in
  [`domain`](backend/src/gaugewitness/domain). Everything outside is behind small interfaces in
  [`ports.py`](backend/src/gaugewitness/ports.py), so another camera or another protocol is one new adapter.
- **Messages may come twice or late.** Every message carries its second as a key, and the judge ignores what it has seen.
- **The log is a chain.** Each entry contains the fingerprint of the one before, so a later change breaks the chain.
- **The website runs the same rules in TypeScript.** Tests compare it with Python on the same values.

More: [system design](docs/system-design.md), [threat model](docs/threat-model.md),
[seven decisions and what they cost](docs/decisions).

## What it cannot do

- It has never run in a real plant.
- It protects only values that have a gauge on site.
- Glare, dirt and a steep angle cost accuracy. Without a readable picture for 30 seconds it reports that it is blind.
- A lie smaller than the camera can see stays unseen.
- During a real attack it often cannot say who is wrong, and sometimes it blames the camera. The alarm comes anyway.
- Somebody who stands at the gauge can put a false one in front of the camera.
- It warns people. It does not stop the attack.

## License and data

The code has the [MIT License](LICENSE). Sensor recordings: HAI 23.05, CC BY 4.0. All other sources and their terms are in
[docs/data-and-licences.md](docs/data-and-licences.md).

© 2026 The MITRE Corporation. This work is reproduced and distributed with the permission of The MITRE Corporation.

Developed by [Giddaluru Damodhar](https://github.com/damodharg6), final-year B.Tech student in Computer Science.
